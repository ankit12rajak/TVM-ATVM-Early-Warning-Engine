"""NLP layer: log template mining + component classification + semantic search.

Tier 1  Drain3 turns free text into templates ("Hopper <NUM> dispense retry cnt=<NUM> ...").
        A template that has been seen with an error code inherits that code's component.
Tier 2  For templates never seen with a code (new firmware text, vendor free text) a
        classifier on sentence-transformer embeddings predicts the component.
        If the transformer can't be loaded, a character TF-IDF model is used instead.
"""
from __future__ import annotations

import json
import logging
import pickle
import re
import threading
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from drain3 import TemplateMiner
from drain3.masking import MaskingInstruction
from drain3.template_miner_config import TemplateMinerConfig
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedKFold, cross_val_predict

log = logging.getLogger(__name__)

_NUM = re.compile(r"\d+(?:\.\d+)?")


def _miner_config() -> TemplateMinerConfig:
    cfg = TemplateMinerConfig()
    cfg.masking_instructions = [
        MaskingInstruction(r"\b[0-9a-fA-F]{8,}\b", "HEX"),
        MaskingInstruction(r"\d+(?:\.\d+)?", "NUM"),
    ]
    cfg.mask_prefix = "<"
    cfg.mask_suffix = ">"
    cfg.drain_sim_th = 0.5
    cfg.drain_depth = 4
    cfg.drain_max_children = 100
    cfg.parametrize_numeric_tokens = True
    cfg.profiling_enabled = False
    return cfg


def clean_template(text: str) -> str:
    """Readable text for embedding: drop placeholders."""
    t = re.sub(r"<[A-Z*]+>", " ", text)
    t = re.sub(r"[_=()\[\],:]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


class Embedder:
    def __init__(self, model_name: str | None, use_transformer: bool):
        self.kind = "tfidf"
        self._st = None
        self._tfidf: TfidfVectorizer | None = None
        self._cache: dict[str, np.ndarray] = {}
        if use_transformer and model_name:
            try:
                from sentence_transformers import SentenceTransformer
                self._st = SentenceTransformer(model_name, device="cpu")
                self.kind = f"transformer:{model_name.split('/')[-1]}"
            except Exception as e:  # offline / not installed
                log.warning("sentence-transformer unavailable (%s); using TF-IDF", e)

    def fit(self, texts: list[str]) -> None:
        if self._st is None:
            self._tfidf = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=1, sublinear_tf=True)
            self._tfidf.fit(texts)

    def encode(self, texts: list[str]) -> np.ndarray:
        missing = [t for t in dict.fromkeys(texts) if t not in self._cache]
        if missing:
            if self._st is not None:
                vecs = self._st.encode(missing, batch_size=64, normalize_embeddings=True, show_progress_bar=False)
            else:
                vecs = self._tfidf.transform(missing).toarray()
            for t, v in zip(missing, vecs):
                self._cache[t] = np.asarray(v, dtype=np.float32)
        return np.vstack([self._cache[t] for t in texts]) if texts else np.zeros((0, 1))

    def __getstate__(self):
        return {"kind": self.kind, "_tfidf": self._tfidf}

    def __setstate__(self, state):
        self.__dict__.update(state)
        self._st, self._cache = None, {}


class LogNLP:
    """Holds the template miner, template->component map and the classifier."""

    def __init__(self, model_dir: Path, model_name: str | None = None, use_transformer: bool = True):
        self.model_dir = Path(model_dir)
        self.model_dir.mkdir(parents=True, exist_ok=True)
        self.model_name = model_name
        self.use_transformer = use_transformer
        self.miner = TemplateMiner(config=_miner_config())
        self.embedder = Embedder(model_name, use_transformer)
        self.clf: LogisticRegression | None = None
        self.template_component: dict[str, str] = {}
        self.template_text: dict[str, str] = {}
        self.template_count: Counter = Counter()
        self.metrics: dict = {}
        self._lock = threading.Lock()

    # ---------------------------------------------------------- templating
    def template_of(self, message: str) -> tuple[str, str]:
        with self._lock:
            r = self.miner.add_log_message(message)
        tid = f"T{r['cluster_id']}"
        self.template_text[tid] = r["template_mined"]
        self.template_count[tid] += 1
        return tid, r["template_mined"]

    def current_template(self, tid: str) -> str:
        c = self.miner.drain.id_to_cluster.get(int(tid[1:]))
        return c.get_template() if c else self.template_text.get(tid, "")

    # ------------------------------------------------------------ training
    def fit(self, rows: list[dict]) -> dict:
        """rows: dicts with template_id and (optional) code-derived component."""
        votes: dict[str, Counter] = defaultdict(Counter)
        for r in rows:
            if r.get("code_component"):
                votes[r["template_id"]][r["code_component"]] += 1
        self.template_component = {t: c.most_common(1)[0][0] for t, c in votes.items()}
        purity = np.mean([c.most_common(1)[0][1] / sum(c.values()) for c in votes.values()]) if votes else 0

        tids = sorted(self.template_component)
        texts = [clean_template(self.current_template(t)) for t in tids]
        y = np.array([self.template_component[t] for t in tids])
        self.embedder.fit(texts + [clean_template(self.current_template(t)) for t in self.template_text])
        X = self.embedder.encode(texts)
        self.clf = LogisticRegression(max_iter=2000, C=4.0, class_weight="balanced")
        # accuracy on templates the classifier has NOT seen (cross-validated)
        n_splits = int(min(5, Counter(y).most_common()[-1][1]))
        cv_acc = None
        if n_splits >= 2:
            pred = cross_val_predict(self.clf, X, y, cv=StratifiedKFold(n_splits, shuffle=True, random_state=0))
            cv_acc = float((pred == y).mean())
        self.clf.fit(X, y)
        self.metrics = {
            "templates_total": len(self.template_text),
            "templates_with_code": len(tids),
            "template_code_purity": round(float(purity), 4),
            "unseen_template_accuracy": None if cv_acc is None else round(cv_acc, 4),
            "embedder": self.embedder.kind,
        }
        return self.metrics

    # ----------------------------------------------------------- inference
    def classify_texts(self, texts: list[str]) -> list[tuple[str, float]]:
        if self.clf is None or not texts:
            return [(None, 0.0)] * len(texts)
        X = self.embedder.encode([clean_template(t) for t in texts])
        proba = self.clf.predict_proba(X)
        idx = proba.argmax(1)
        return [(str(self.clf.classes_[i]), float(proba[k, i])) for k, i in enumerate(idx)]

    def enrich(self, docs: list[dict]) -> None:
        """Add template + component (if missing) to parsed log docs, in place."""
        need: dict[str, list[dict]] = defaultdict(list)
        for d in docs:
            tid, tmpl = self.template_of(d["message"])
            d["template_id"], d["template"] = tid, tmpl
            if d.get("component"):
                continue
            comp = self.template_component.get(tid)
            if comp:
                d["component"], d["component_source"], d["component_conf"] = comp, "template", 1.0
            else:
                need[tid].append(d)
        if need:
            tids = list(need)
            for tid, (comp, conf) in zip(tids, self.classify_texts([self.current_template(t) for t in tids])):
                for d in need[tid]:
                    d["component"], d["component_source"], d["component_conf"] = comp, "nlp", round(conf, 3)

    def search(self, query: str, k: int = 8) -> list[tuple[str, str, float]]:
        """Semantic search: templates closest in meaning to a free-text query."""
        tids = list(self.template_text)
        if not tids:
            return []
        X = self.embedder.encode([clean_template(self.current_template(t)) for t in tids])
        q = self.embedder.encode([clean_template(query)])[0]
        Xn = X / (np.linalg.norm(X, axis=1, keepdims=True) + 1e-9)
        sims = Xn @ (q / (np.linalg.norm(q) + 1e-9))
        order = np.argsort(-sims)[:k]
        return [(tids[i], self.current_template(tids[i]), float(sims[i])) for i in order]

    # --------------------------------------------------------- persistence
    def save(self) -> None:
        with open(self.model_dir / "nlp.pkl", "wb") as f:
            pickle.dump({
                "miner_drain": self.miner.drain,
                "clf": self.clf,
                "embedder": self.embedder,
                "template_component": self.template_component,
                "template_text": self.template_text,
                "template_count": self.template_count,
                "metrics": self.metrics,
                "model_name": self.model_name,
                "use_transformer": self.use_transformer,
            }, f)
        (self.model_dir / "nlp_metrics.json").write_text(json.dumps(self.metrics, indent=2))

    @classmethod
    def load(cls, model_dir: Path) -> "LogNLP | None":
        p = Path(model_dir) / "nlp.pkl"
        if not p.exists():
            return None
        with open(p, "rb") as f:
            s = pickle.load(f)
        obj = cls(model_dir, s["model_name"], use_transformer=False)
        obj.use_transformer = s["use_transformer"]
        obj.miner.drain = s["miner_drain"]
        obj.clf = s["clf"]
        obj.template_component = s["template_component"]
        obj.template_text = s["template_text"]
        obj.template_count = s["template_count"]
        obj.metrics = s["metrics"]
        emb: Embedder = s["embedder"]
        if s["use_transformer"] and emb.kind.startswith("transformer"):
            fresh = Embedder(s["model_name"], True)
            if fresh._st is not None:
                emb._st = fresh._st
            else:
                log.warning("saved NLP model used a transformer that can't be loaded now")
        obj.embedder = emb
        return obj
