"""Prediction models.

FailureModel   LightGBM: P(component fails within 7 days | features) + per-feature reasons
AnomalyModel   Isolation Forest on machine-level vectors (no labels needed)
DeepLogModel   LSTM next-event model on template sequences (no labels needed)
LifeModel      Weibull time-between-failures per component (remaining useful life)
"""
from __future__ import annotations

import logging
import math

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.metrics import average_precision_score, precision_score, recall_score, roc_auc_score

from . import catalog
from .features import FEATURES, MACHINE_FEATURES

log = logging.getLogger(__name__)


# ------------------------------------------------------------------ failure
class FailureModel:
    def __init__(self):
        self.booster: lgb.Booster | None = None
        self.threshold = 0.5
        self.metrics: dict = {}

    PARAMS = dict(objective="binary", learning_rate=0.05, num_leaves=15, min_data_in_leaf=30,
                  feature_fraction=0.8, bagging_fraction=0.8, bagging_freq=1, lambda_l2=1.0, verbose=-1, seed=0)

    def _ds(self, df: pd.DataFrame) -> lgb.Dataset:
        return lgb.Dataset(df[FEATURES], label=df["label"], categorical_feature=["comp_id"], free_raw_data=False)

    def evaluate(self, df: pd.DataFrame, test_days: int = 21) -> dict:
        """Time-based split: train on older snapshots, test on the most recent labelled ones."""
        d = df[df["label"].notna() & ~df["down"]].copy()
        kmin = d["k"].min()
        test = d[d["k"] < kmin + test_days]
        # leave a 7-day gap so training labels don't overlap the test period
        train = d[d["k"] >= kmin + test_days + 7]
        # threshold is chosen on a validation slice (the newest 14 days of the training period)
        kv = train["k"].min()
        valid = train[train["k"] < kv + 14]
        fit_part = train[train["k"] >= kv + 14 + 7]
        b0 = lgb.train(self.PARAMS, self._ds(fit_part), num_boost_round=300)
        pv, yv = b0.predict(valid[FEATURES]), valid["label"].to_numpy()
        best_t, best_f1 = 0.5, -1
        for t in np.arange(0.1, 0.91, 0.05):
            pr, rc = precision_score(yv, pv >= t, zero_division=0), recall_score(yv, pv >= t, zero_division=0)
            f1 = 2 * pr * rc / (pr + rc) if pr + rc else 0
            if f1 > best_f1:
                best_t, best_f1 = float(t), f1
        booster = lgb.train(self.PARAMS, self._ds(train), num_boost_round=300)
        p = booster.predict(test[FEATURES])
        y = test["label"].to_numpy()
        self.threshold = round(best_t, 2)
        yhat = p >= self.threshold
        # early-warning lead time: for each failure in the test period, how many
        # days before it did the model first cross the threshold?
        t2 = test.assign(p=p)
        leads, caught, total = [], 0, 0
        ev = t2[t2["days_to_failure"].notna() & (t2["days_to_failure"] <= 7)]
        for (mid, comp), g in ev.groupby(["machine_id", "component"]):
            # group snapshots belonging to the same failure by their failure time
            fail_t = (g["t"] + g["days_to_failure"] * 24).round(1)
            for _, gg in g.groupby(fail_t):
                total += 1
                hit = gg[gg["p"] >= self.threshold]
                if len(hit):
                    caught += 1
                    leads.append(float(hit["days_to_failure"].max()))
        self.metrics = {
            "train_rows": int(len(train)), "test_rows": int(len(test)),
            "test_positive_rate": round(float(y.mean()), 4),
            "roc_auc": round(float(roc_auc_score(y, p)), 4),
            "pr_auc": round(float(average_precision_score(y, p)), 4),
            "threshold": self.threshold,
            "precision": round(float(precision_score(y, yhat, zero_division=0)), 4),
            "recall": round(float(recall_score(y, yhat, zero_division=0)), 4),
            "failures_in_test": total,
            "failures_warned": caught,
            "failure_catch_rate": round(caught / total, 4) if total else None,
            "median_lead_days": round(float(np.median(leads)), 2) if leads else None,
        }
        return self.metrics

    def fit(self, df: pd.DataFrame) -> None:
        d = df[df["label"].notna() & ~df["down"]]
        self.booster = lgb.train(self.PARAMS, self._ds(d), num_boost_round=300)

    def predict(self, df: pd.DataFrame) -> np.ndarray:
        return self.booster.predict(df[FEATURES])

    def contributions(self, df: pd.DataFrame) -> np.ndarray:
        """SHAP values from LightGBM (last column is the bias)."""
        return self.booster.predict(df[FEATURES], pred_contrib=True)

    def importance(self) -> dict:
        imp = self.booster.feature_importance("gain")
        return {f: round(float(v), 1) for f, v in sorted(zip(FEATURES, imp), key=lambda x: -x[1])}


REASON_TEXT = {
    "trend_1d": lambda r, c: f"{c} events in the last 24 h are {r['trend_1d']:.1f}x the machine's 30-day normal",
    "trend_3d": lambda r, c: f"{c} events over 3 days are {r['trend_3d']:.1f}x the 30-day normal",
    "trend_7d": lambda r, c: f"{c} events over 7 days are {r['trend_7d']:.1f}x the 30-day normal",
    "cnt_1d": lambda r, c: f"{int(r['cnt_1d'])} {c} events in the last 24 h",
    "cnt_3d": lambda r, c: f"{int(r['cnt_3d'])} {c} events in the last 3 days",
    "cnt_7d": lambda r, c: f"{int(r['cnt_7d'])} {c} events in the last 7 days",
    "err_1d": lambda r, c: f"{int(r['err_1d'])} {c} ERROR-level events in 24 h",
    "err_3d": lambda r, c: f"{int(r['err_3d'])} {c} ERROR-level events in 3 days",
    "warn_3d": lambda r, c: f"{int(r['warn_3d'])} {c} warnings in 3 days",
    "new_templates_3d": lambda r, c: f"{int(r['new_templates_3d'])} new {c} message type(s) never seen on this machine in 30 days",
    "txn_fail_rate_1d": lambda r, c: f"Transaction failure rate {r['txn_fail_rate_1d'] * 100:.1f}% in 24 h",
    "txn_fail_trend": lambda r, c: f"Failed transactions {r['txn_fail_trend']:.1f}x the 30-day normal",
    "latency_trend": lambda r, c: f"Ticket issue time {r['latency_trend']:.2f}x the 30-day normal",
    "latency_1d": lambda r, c: f"Average ticket issue time {r['latency_1d']:.0f} ms",
    "days_since_repair": lambda r, c: f"{c} last repaired {r['days_since_repair']:.0f}+ days ago",
    "age_years": lambda r, c: f"Machine is {r['age_years']:.1f} years old",
    "machine_trend_3d": lambda r, c: f"All machine events {r['machine_trend_3d']:.1f}x the 30-day normal",
}


def reasons(row: pd.Series, contrib: np.ndarray, top: int = 3) -> list[dict]:
    label = catalog.COMPONENT_LABELS[row["component"]]
    pairs = sorted(((FEATURES[i], float(contrib[i])) for i in range(len(FEATURES)) if FEATURES[i] != "comp_id"),
                   key=lambda x: -x[1])
    out = []
    for f, v in pairs:
        if v <= 0.05 or f not in REASON_TEXT:
            continue
        out.append({"feature": f, "impact": round(v, 3), "text": REASON_TEXT[f](row, label)})
        if len(out) == top:
            break
    return out


# ------------------------------------------------------------------ anomaly
class AnomalyModel:
    def __init__(self):
        self.iforest: IsolationForest | None = None
        self.ref: np.ndarray | None = None

    def fit(self, mm: pd.DataFrame, healthy_mask: np.ndarray) -> None:
        X = np.log1p(mm.loc[healthy_mask, MACHINE_FEATURES].to_numpy(dtype=float).clip(min=0))
        self.iforest = IsolationForest(n_estimators=200, contamination="auto", random_state=0).fit(X)
        self.ref = np.sort(-self.iforest.score_samples(X))

    def score(self, mm: pd.DataFrame) -> np.ndarray:
        """0..1 = percentile of the anomaly score among healthy training snapshots."""
        X = np.log1p(mm[MACHINE_FEATURES].to_numpy(dtype=float).clip(min=0))
        s = -self.iforest.score_samples(X)
        return np.searchsorted(self.ref, s) / len(self.ref)


class DeepLogModel:
    """DeepLog-style LSTM: predict the next log template from the previous ``window``.
    An event the model did not expect (not in its top-k guesses) is an anomaly; the
    score of a machine is the share of unexpected events in the last 24 h."""

    def __init__(self, window: int = 10, top_k: int = 5):
        self.window, self.top_k = window, top_k
        self.vocab: dict[str, int] = {}
        self.net = None
        self.baseline_miss = 0.0

    def _build(self, n_vocab: int):
        import torch.nn as nn

        class Net(nn.Module):
            def __init__(self, n):
                super().__init__()
                self.emb = nn.Embedding(n + 1, 32)
                self.lstm = nn.LSTM(32, 64, batch_first=True)
                self.out = nn.Linear(64, n + 1)

            def forward(self, x):
                h, _ = self.lstm(self.emb(x))
                return self.out(h[:, -1])

        return Net(n_vocab)

    def _windows(self, seq: list[int]):
        w = self.window
        X = [seq[i - w:i] for i in range(w, len(seq))]
        y = seq[w:]
        return X, y

    def fit(self, sequences: list[list[str]], epochs: int = 3) -> dict:
        import torch
        torch.manual_seed(0)
        toks = {t for s in sequences for t in s}
        self.vocab = {t: i + 1 for i, t in enumerate(sorted(toks))}  # 0 = unknown
        X, y = [], []
        for s in sequences:
            a, b = self._windows([self.vocab[t] for t in s])
            X += a
            y += b
        if not X:
            return {}
        X = torch.tensor(X)
        y = torch.tensor(y)
        self.net = self._build(len(self.vocab))
        opt = torch.optim.Adam(self.net.parameters(), lr=3e-3)
        lossf = torch.nn.CrossEntropyLoss()
        self.net.train()
        n = len(X)
        for _ in range(epochs):
            perm = torch.randperm(n)
            for i in range(0, n, 512):
                idx = perm[i:i + 512]
                opt.zero_grad()
                loss = lossf(self.net(X[idx]), y[idx])
                loss.backward()
                opt.step()
        self.net.eval()
        self.baseline_miss = float(np.median([self.miss_rate(s) for s in sequences if len(s) > self.window] or [0]))
        return {"vocab": len(self.vocab), "windows": n, "final_loss": round(loss.item(), 4),
                "baseline_miss_rate": round(self.baseline_miss, 4)}

    def miss_rate(self, seq: list[str]) -> float:
        import torch
        if self.net is None or len(seq) <= self.window:
            return 0.0
        ids = [self.vocab.get(t, 0) for t in seq]
        X, y = self._windows(ids)
        with torch.no_grad():
            top = self.net(torch.tensor(X)).topk(self.top_k, dim=1).indices.numpy()
        y = np.array(y)
        miss = (y == 0) | ~(top == y[:, None]).any(1)
        return float(miss.mean())

    def score(self, seq: list[str]) -> float:
        """0..1: how far above the normal miss rate this sequence is."""
        mr = self.miss_rate(seq)
        return float(np.clip((mr - self.baseline_miss) / max(1 - self.baseline_miss, 1e-6) * 2, 0, 1))

    def __getstate__(self):
        d = self.__dict__.copy()
        d["state"] = self.net.state_dict() if self.net is not None else None
        d["net"] = None
        return d

    def __setstate__(self, d):
        state = d.pop("state", None)
        self.__dict__.update(d)
        if state is not None:
            self.net = self._build(len(self.vocab))
            self.net.load_state_dict(state)
            self.net.eval()


# --------------------------------------------------------------------- life
class LifeModel:
    """Weibull fit of days-between-failures per component (with censoring)."""

    def __init__(self):
        self.params: dict[str, tuple[float, float]] = {}

    def fit(self, durations: dict[str, list[tuple[float, bool]]]) -> dict:
        from lifelines import WeibullFitter
        for comp in catalog.COMPONENTS:
            data = durations.get(comp, [])
            if sum(1 for _, e in data if e) < 3:
                self.params[comp] = (catalog.MTBF_DAYS[comp] * 1.13, 2.0)
                continue
            T = np.array([max(d, 0.5) for d, _ in data])
            E = np.array([e for _, e in data])
            wf = WeibullFitter().fit(T, E)
            self.params[comp] = (float(wf.lambda_), float(wf.rho_))
        return {c: {"scale_days": round(l, 1), "shape": round(r, 2)} for c, (l, r) in self.params.items()}

    def expected_remaining(self, comp: str, age_days: float) -> float:
        """E[T - a | T > a] for a Weibull(scale, shape), by numeric integration."""
        lam, rho = self.params[comp]
        surv = lambda t: math.exp(-((t / lam) ** rho))
        s_a = surv(age_days)
        if s_a < 1e-9:
            return 0.5
        ts = np.linspace(age_days, age_days + 6 * lam, 600)
        vals = np.exp(-((ts / lam) ** rho))
        return float(np.trapezoid(vals, ts) / s_a)


def rul_days(life: LifeModel, comp: str, age_days: float, p7: float) -> float:
    """Combine the long-run Weibull estimate with the short-term classifier:
    a 7-day failure probability p implies a hazard of -ln(1-p)/7 per day."""
    weib = life.expected_remaining(comp, age_days)
    p = min(max(p7, 1e-4), 0.999)
    short = 7.0 / -math.log(1 - p)
    return round(min(weib, short), 1)
