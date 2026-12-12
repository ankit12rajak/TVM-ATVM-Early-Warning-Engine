"""Mine templates over all stored logs, train the component classifier, and
write template/component back to every log line.

    python -m scripts.build_nlp
"""
import sys
import time
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pymongo import UpdateMany  # noqa: E402

from app.config import EMBEDDING_MODEL, MODEL_DIR, USE_TRANSFORMER  # noqa: E402
from app.db import get_db  # noqa: E402
from engine import catalog  # noqa: E402
from engine.nlp import LogNLP  # noqa: E402


def build(db, model_dir=MODEL_DIR, use_transformer=USE_TRANSFORMER) -> LogNLP:
    t0 = time.time()
    nlp = LogNLP(model_dir, EMBEDDING_MODEL, use_transformer)
    rows = []
    by_template: dict[str, list] = defaultdict(list)
    cur = db.raw_logs.find({}, {"message": 1, "code": 1}).sort("ts", 1)
    for d in cur:
        tid, _ = nlp.template_of(d["message"])
        ev = catalog.EVENT_BY_CODE.get(d.get("code")) if d.get("code") else None
        rows.append({"template_id": tid, "code_component": ev[1] if ev else None})
        by_template[tid].append((d["_id"], bool(ev)))
    metrics = nlp.fit(rows)

    tids = list(by_template)
    preds = dict(zip(tids, nlp.classify_texts([nlp.current_template(t) for t in tids])))
    ops = []
    for tid, items in by_template.items():
        tmpl = nlp.current_template(tid)
        ops.append(UpdateMany({"_id": {"$in": [i for i, _ in items]}}, {"$set": {"template_id": tid, "template": tmpl}}))
        uncoded = [i for i, coded in items if not coded]
        if uncoded:
            comp = nlp.template_component.get(tid)
            src, conf = ("template", 1.0) if comp else ("nlp", round(preds[tid][1], 3))
            comp = comp or preds[tid][0]
            ops.append(UpdateMany({"_id": {"$in": uncoded}},
                                  {"$set": {"component": comp, "component_source": src, "component_conf": conf}}))
    for i in range(0, len(ops), 500):
        db.raw_logs.bulk_write(ops[i:i + 500], ordered=False)
    nlp.save()
    metrics["lines"] = len(rows)
    metrics["seconds"] = round(time.time() - t0, 1)
    return nlp


if __name__ == "__main__":
    n = build(get_db())
    print(n.metrics)
