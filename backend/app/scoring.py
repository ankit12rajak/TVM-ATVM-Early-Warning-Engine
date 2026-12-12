"""Train the models and score the fleet into health records."""
from __future__ import annotations

import json
import logging
import pickle
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd
from pymongo import UpdateOne

from engine import catalog
from engine.features import build_features, failure_events, load_frames, machine_matrix
from engine.models import AnomalyModel, DeepLogModel, FailureModel, LifeModel, reasons, rul_days

from .config import MODEL_DIR, PREDICTION_HORIZON_DAYS

log = logging.getLogger(__name__)
HOUR = 3600.0


def data_now(db) -> datetime:
    """The engine's clock: how far the data goes - the newest log line, or the time
    up to which the live feed has been generated, whichever is later."""
    last = db.raw_logs.find_one({}, {"ts": 1}, sort=[("ts", -1)])
    meta = db.sim_meta.find_one({"_id": "sim"}, {"emitted_until": 1}) or {}
    times = [t for t in (last and last["ts"], meta.get("emitted_until")) if t]
    return max(times) if times else datetime.now(timezone.utc)


class Models:
    def __init__(self, failure, anomaly, deeplog, life, metrics):
        self.failure: FailureModel = failure
        self.anomaly: AnomalyModel = anomaly
        self.deeplog: DeepLogModel = deeplog
        self.life: LifeModel = life
        self.metrics: dict = metrics

    def save(self):
        MODEL_DIR.mkdir(parents=True, exist_ok=True)
        with open(MODEL_DIR / "ews.pkl", "wb") as f:
            pickle.dump(self, f)
        (MODEL_DIR / "ews_metrics.json").write_text(json.dumps(self.metrics, indent=2, default=str))

    @staticmethod
    def load():
        p = MODEL_DIR / "ews.pkl"
        if not p.exists():
            return None
        with open(p, "rb") as f:
            return pickle.load(f)


# ------------------------------------------------------------------ training
def _template_sequences(logs: pd.DataFrame, exclude: dict[str, np.ndarray] | None = None, pre_days: float = 14):
    seqs = []
    for mid, g in logs.sort_values("ts").groupby("machine_id"):
        if exclude and mid in exclude:
            th = g["th"].to_numpy()
            bad = np.zeros(len(g), dtype=bool)
            for ft in exclude[mid]:
                bad |= (th > ft - pre_days * 24) & (th <= ft + 36)
            g = g[~bad]
        seqs.append(g["template_id"].astype(str).tolist())
    return seqs


def train_all(db, lookback_days: int | None = None) -> Models:
    t0 = time.time()
    now = data_now(db)
    first = db.raw_logs.find_one({}, {"ts": 1}, sort=[("ts", 1)])["ts"]
    hist_days = int((now - first).total_seconds() // 86400)
    lookback_days = lookback_days or hist_days - 31
    fr = load_frames(db, now, lookback_days)
    ks = list(range(0, lookback_days))
    df = build_features(fr, now, ks, PREDICTION_HORIZON_DAYS)

    failure = FailureModel()
    metrics = {"trained_at": datetime.now(timezone.utc).isoformat(), "data_now": now.isoformat(),
               "feature_rows": int(len(df)), "failure_model": failure.evaluate(df)}
    failure.fit(df)
    metrics["feature_importance"] = dict(list(failure.importance().items())[:10])

    # anomaly: fit on snapshots far from any failure
    mm = machine_matrix(df)
    near = df.assign(near=(df["days_to_failure"] <= 14) | df["down"]).groupby(["machine_id", "k"])["near"].any()
    healthy = ~mm.set_index(["machine_id", "k"]).index.map(near).to_numpy(dtype=bool)
    anomaly = AnomalyModel()
    anomaly.fit(mm, healthy)

    fails = failure_events(fr.logs)
    fail_by_m = {m: g["th"].to_numpy() for m, g in fails.groupby("machine_id")}
    deeplog = DeepLogModel()
    seq_logs = fr.logs[fr.logs["level"] != "CRITICAL"].dropna(subset=["template_id"])
    metrics["deeplog"] = deeplog.fit(_template_sequences(seq_logs, fail_by_m))

    # life model: repair -> next failure intervals; open intervals are censored
    durations: dict[str, list] = defaultdict(list)
    maint = fr.maint
    now_h = now.timestamp() / HOUR
    for (mid, comp), g in maint.groupby(["machine_id", "component"]) if not maint.empty else []:
        rep = np.sort(g["closed_h"].to_numpy())
        ft = np.sort(fails[(fails["machine_id"] == mid) & (fails["component"] == comp)]["th"].to_numpy())
        for r in rep:
            nxt = ft[ft > r]
            durations[comp].append(((nxt[0] - r) / 24, True) if nxt.size else ((now_h - r) / 24, False))
    life = LifeModel()
    metrics["life_model"] = life.fit(durations)
    metrics["train_seconds"] = round(time.time() - t0, 1)

    models = Models(failure, anomaly, deeplog, life, metrics)
    models.save()
    return models


# ------------------------------------------------------------------- scoring
def status_of(score: float, down: bool) -> str:
    if down:
        return "DOWN"
    if score >= 80:
        return "HEALTHY"
    if score >= 50:
        return "WATCH"
    return "AT_RISK"


def score_fleet(db, models: Models, now: datetime | None = None, ks: list[int] | None = None,
                write_current: bool = True, write_history: bool = True) -> list[dict]:
    """Score all machines at ``now - k days`` for each k (k=0 is the live score)."""
    now = now or data_now(db)
    ks = ks or [0]
    fr = load_frames(db, now, max(ks) + 1)
    df = build_features(fr, now, ks, PREDICTION_HORIZON_DAYS)
    df["p"] = models.failure.predict(df)
    df.loc[df["down"], "p"] = 1.0
    contrib = models.failure.contributions(df)
    mm = machine_matrix(df)
    mm["iforest"] = models.anomaly.score(mm)
    if_by = mm.set_index(["machine_id", "k"])["iforest"].to_dict()

    logs = fr.logs
    logs_h = logs["th"].to_numpy() if not logs.empty else np.array([])
    now_h = now.timestamp() / HOUR
    by_m_logs = {m: g.index.to_numpy() for m, g in logs.groupby("machine_id")} if not logs.empty else {}

    docs = []
    for (mid, k), g in df.groupby(["machine_id", "k"]):
        t_h = now_h - 24 * k
        ts = datetime.fromtimestamp(t_h * HOUR, tz=timezone.utc)
        comps = []
        for i, row in g.iterrows():
            comps.append({
                "component": row["component"],
                "label": catalog.COMPONENT_LABELS[row["component"]],
                "prob": round(float(row["p"]), 4),
                "down": bool(row["down"]),
                "rul_days": 0.0 if row["down"] else rul_days(models.life, row["component"], row["days_since_repair"], row["p"]),
                "events_24h": int(row["cnt_1d"]),
                "trend_3d": round(float(row["trend_3d"]), 2),
                "new_templates_3d": int(row["new_templates_3d"]),
                "reasons": [] if row["down"] else reasons(row, contrib[df.index.get_loc(i)]),
                "action": catalog.ACTIONS[row["component"]]["action"],
                "spare": catalog.ACTIONS[row["component"]]["spare"],
            })
        comps.sort(key=lambda c: -c["prob"])
        # DeepLog over the last 24 h of events (k=0 only; history uses IF alone)
        idx = by_m_logs.get(mid, np.array([], dtype=int))
        dl = 0.0
        if k == 0 and len(idx):
            sel = logs.loc[idx]
            sel_h = logs_h[logs.index.get_indexer(idx)]
            recent = sel[(sel_h > t_h - 30) & (sel_h <= t_h) & (sel["level"] != "CRITICAL")].sort_values("ts")
            dl = models.deeplog.score(recent["template_id"].astype(str).tolist())
        iso = float(if_by.get((mid, k), 0.0))
        anomaly = max(iso, dl) if k == 0 else iso
        hard_down = [c for c in comps if c["down"] and catalog.TAKES_MACHINE_DOWN[c["component"]]]
        part_down = [c for c in comps if c["down"] and not catalog.TAKES_MACHINE_DOWN[c["component"]]]
        risk = max((c["prob"] for c in comps if not c["down"]), default=0.0)
        first = g.iloc[0]
        crit = float(first["machine_cnt_1d"])
        # risk relative to the alert threshold: at the threshold risk_level = 0.5
        thr = max(models.failure.threshold, 0.05)
        risk_level = 1 - 0.5 ** (risk / thr)
        score = 100 * (1 - 0.7 * risk_level) * (1 - 0.2 * anomaly)
        if part_down:
            score = min(score, 40)
        score = 0.0 if hard_down else round(float(np.clip(score, 0, 100)), 1)
        top = (hard_down or part_down or comps)[0]
        doc = {
            "machine_id": mid, "ts": ts,
            "health_score": score,
            "status": status_of(score, bool(hard_down)),
            "down_component": hard_down[0]["component"] if hard_down else None,
            "degraded_component": part_down[0]["component"] if part_down else None,
            "risk_component": top["component"], "risk_label": top["label"],
            "risk_prob": top["prob"], "rul_days": top["rul_days"],
            "alert_threshold": models.failure.threshold,
            "anomaly_score": round(anomaly, 3), "iforest_score": round(iso, 3), "deeplog_score": round(dl, 3),
            "events_24h": int(crit),
            "txn_fail_rate_24h": round(float(first["txn_fail_rate_1d"]), 4),
            "latency_ms_24h": round(float(first["latency_1d"]), 0),
            "components": comps,
        }
        if k == 0 and len(idx):
            sel = logs.loc[idx]
            last_bad = sel[sel["level"].isin(["WARN", "ERROR", "CRITICAL"])].sort_values("ts").tail(1)
            if len(last_bad):
                lb = db.raw_logs.find_one({"machine_id": mid, "ts": last_bad["ts"].iloc[0]}, {"message": 1, "level": 1, "code": 1, "ts": 1})
                if lb:
                    doc["last_issue"] = {"ts": lb["ts"], "level": lb["level"], "code": lb.get("code"), "message": lb["message"]}
            doc["last_seen"] = sel["ts"].max().to_pydatetime()
        docs.append(doc)

    if write_current:
        cur = [d for d in docs if d["ts"] == now]
        if cur:
            db.health.bulk_write([UpdateOne({"machine_id": d["machine_id"]}, {"$set": d}, upsert=True) for d in cur])
    hist = [{"machine_id": d["machine_id"], "ts": d["ts"], "health_score": d["health_score"],
             "risk_prob": d["risk_prob"], "risk_component": d["risk_component"], "status": d["status"]} for d in docs]
    if hist and write_history:
        db.health_history.insert_many(hist)
    return docs


def backfill_history(db, models: Models, days: int = 14) -> int:
    """Daily health snapshots for the sparklines."""
    db.health_history.delete_many({})
    docs = score_fleet(db, models, ks=list(range(days, 0, -1)), write_current=False)
    score_fleet(db, models, ks=[0])
    return len(docs)
