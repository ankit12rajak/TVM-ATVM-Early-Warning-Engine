from __future__ import annotations

from datetime import datetime

from bson import ObjectId
from fastapi import APIRouter, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field

from engine import catalog

from .db import get_db
from .ingest import ingest_lines

router = APIRouter(prefix="/api")


def clean(doc: dict | None) -> dict | None:
    if doc is None:
        return None
    out = {}
    for k, v in doc.items():
        if isinstance(v, ObjectId):
            v = str(v)
        elif isinstance(v, dict):
            v = clean(v)
        elif isinstance(v, list):
            v = [clean(x) if isinstance(x, dict) else (str(x) if isinstance(x, ObjectId) else x) for x in v]
        out["id" if k == "_id" else k] = v
    return out


# ------------------------------------------------------------------ status
@router.get("/status")
def status():
    db = get_db()
    db.command("ping")
    return {
        "database": "ok",
        "counts": {c: db[c].estimated_document_count() for c in
                   ["machines", "raw_logs", "transactions", "maintenance", "alerts", "tickets"]},
    }


@router.get("/catalog")
def get_catalog():
    return {
        "components": [{"id": c, "label": catalog.COMPONENT_LABELS[c], **catalog.ACTIONS[c]} for c in catalog.COMPONENTS],
        "codes": [{"code": c, "component": comp, "severity": sev, "stage": stage, "examples": msgs}
                  for c, comp, sev, stage, msgs in catalog.EVENTS],
    }


# ------------------------------------------------------------------ states
def _mfilter(state: str | None, field: str = "machine_id") -> dict:
    """Mongo filter limiting a query to the machines of one state ('' / None / ALL = every state)."""
    if not state or state.upper() == "ALL":
        return {}
    return {field: {"$in": get_db().machines.distinct("_id", {"state": state.upper()})}}


@router.get("/states")
def list_states():
    """Every state / UT, with its machine count and the map area to show."""
    from engine.stations import STATES
    db = get_db()
    found = {}
    for r in db.machines.aggregate([{"$group": {
            "_id": "$state", "machines": {"$sum": 1},
            "lon_min": {"$min": {"$arrayElemAt": ["$location.coordinates", 0]}},
            "lon_max": {"$max": {"$arrayElemAt": ["$location.coordinates", 0]}},
            "lat_min": {"$min": {"$arrayElemAt": ["$location.coordinates", 1]}},
            "lat_max": {"$max": {"$arrayElemAt": ["$location.coordinates", 1]}}}}, {"$sort": {"_id": 1}}]):
        found[r["_id"]] = r
    out = []
    for code, (name, lat, lon) in STATES.items():
        r = found.get(code)
        out.append({"id": code, "name": name, "machines": r["machines"] if r else 0, "center": [lat, lon],
                    "bounds": [[r["lat_min"], r["lon_min"]], [r["lat_max"], r["lon_max"]]] if r else None})
    return sorted(out, key=lambda s: s["name"])


# ---------------------------------------------------------------- machines
@router.get("/machines")
def list_machines(state: str | None = None):
    db = get_db()
    health = {h["machine_id"]: h for h in db.health.find(_mfilter(state), {"_id": 0})}
    out = []
    for m in db.machines.find(_mfilter(state, "_id")).sort("_id"):
        d = clean(m)
        d["health"] = health.get(m["_id"])
        out.append(d)
    return out


@router.get("/machines/{machine_id}")
def get_machine(machine_id: str):
    db = get_db()
    m = db.machines.find_one({"_id": machine_id})
    if not m:
        raise HTTPException(404, "machine not found")
    d = clean(m)
    d["health"] = db.health.find_one({"machine_id": machine_id}, {"_id": 0})
    d["maintenance"] = [clean(x) for x in db.maintenance.find({"machine_id": machine_id}).sort("closed_ts", -1).limit(10)]
    return d


@router.get("/machines/{machine_id}/transactions")
def machine_transactions(machine_id: str, days: int = Query(14, ge=1, le=120)):
    db = get_db()
    last = db.transactions.find_one({"machine_id": machine_id}, sort=[("hour", -1)])
    if not last:
        return []
    from datetime import timedelta
    since = last["hour"] - timedelta(days=days)
    pipeline = [
        {"$match": {"machine_id": machine_id, "hour": {"$gt": since}}},
        {"$group": {
            "_id": {"$dateTrunc": {"date": "$hour", "unit": "day", "timezone": "Asia/Kolkata"}},
            "issued": {"$sum": "$issued"}, "failed": {"$sum": "$failed"},
            "latency": {"$avg": "$avg_latency_ms"},
            "up_hours": {"$sum": {"$cond": ["$up", 1, 0]}},
        }},
        {"$sort": {"_id": 1}},
    ]
    return [{"day": r["_id"], "issued": r["issued"], "failed": r["failed"],
             "fail_rate": round(r["failed"] / max(r["issued"] + r["failed"], 1), 4),
             "latency_ms": round(r["latency"] or 0, 0), "up_hours": r["up_hours"]}
            for r in db.transactions.aggregate(pipeline)]


# ------------------------------------------------------------------- logs
@router.get("/logs")
def query_logs(
    machine_id: str | None = None,
    component: str | None = None,
    level: str | None = None,
    code: str | None = None,
    q: str | None = None,
    before: datetime | None = None,
    state: str | None = None,
    limit: int = Query(100, ge=1, le=1000),
):
    db = get_db()
    f: dict = _mfilter(state)
    if machine_id:
        f["machine_id"] = machine_id
    if component:
        f["component"] = component
    if level:
        f["level"] = {"$in": level.split(",")}
    if code:
        f["code"] = code
    if q:
        f["$text"] = {"$search": q}
    if before:
        f["ts"] = {"$lt": before}
    cur = db.raw_logs.find(f, {"embedding": 0}).sort("ts", -1).limit(limit)
    return [clean(x) for x in cur]


class LinesIn(BaseModel):
    lines: list[str] = Field(..., max_length=50000)


@router.post("/ingest/lines")
def ingest(body: LinesIn):
    return ingest_lines(get_db(), body.lines)


@router.post("/ingest/file")
async def ingest_file(file: UploadFile):
    text = (await file.read()).decode("utf-8", errors="replace")
    return ingest_lines(get_db(), text.splitlines())


# ----------------------------------------------------------------- health
@router.get("/fleet/summary")
def fleet_summary(state: str | None = None):
    db = get_db()
    mf = _mfilter(state)
    h = list(db.health.find(mf, {"_id": 0, "components": 0}))
    by_status: dict[str, int] = {}
    for x in h:
        by_status[x["status"]] = by_status.get(x["status"], 0) + 1
    comp_risk: dict[str, int] = {}
    for x in db.health.find(mf, {"components": 1, "alert_threshold": 1}):
        for c in x["components"]:
            if c["prob"] >= x.get("alert_threshold", 0.5) or c["down"]:
                comp_risk[c["component"]] = comp_risk.get(c["component"], 0) + 1
    lines: dict[str, list] = {}
    machines = {m["_id"]: m for m in db.machines.find({}, {"line": 1})}
    for x in h:
        lines.setdefault(machines.get(x["machine_id"], {}).get("line", "?"), []).append(x["health_score"])
    since = max((x["ts"] for x in h), default=None)
    return {
        "machines": len(h),
        "by_status": by_status,
        "avg_health": round(sum(x["health_score"] for x in h) / max(len(h), 1), 1),
        "at_risk_components": dict(sorted(comp_risk.items(), key=lambda kv: -kv[1])),
        "by_line": {k: round(sum(v) / len(v), 1) for k, v in sorted(lines.items())},
        "as_of": since,
        "open_alerts": db.alerts.count_documents({**mf, "status": {"$in": ["open", "acknowledged"]}}),
        "open_tickets": db.tickets.count_documents({**mf, "status": {"$ne": "resolved"}}),
    }


@router.get("/machines/{machine_id}/health-history")
def health_history(machine_id: str, days: int = Query(14, le=90)):
    db = get_db()
    last = db.health_history.find_one({"machine_id": machine_id}, sort=[("ts", -1)])
    if not last:
        return []
    from datetime import timedelta
    cur = db.health_history.find({"machine_id": machine_id, "ts": {"$gte": last["ts"] - timedelta(days=days)}},
                                 {"_id": 0}).sort("ts", 1)
    return list(cur)


@router.get("/fleet/history")
def fleet_history(days: int = Query(14, le=60), state: str | None = None):
    """Health history of every machine (for map sparklines), oldest first."""
    db = get_db()
    last = db.health_history.find_one({}, sort=[("ts", -1)])
    if not last:
        return {}
    from datetime import timedelta
    out: dict[str, list] = {}
    for x in db.health_history.find({**_mfilter(state), "ts": {"$gte": last["ts"] - timedelta(days=days)}},
                                    {"_id": 0, "machine_id": 1, "ts": 1, "health_score": 1, "status": 1}).sort("ts", 1):
        out.setdefault(x.pop("machine_id"), []).append(x)
    return out


@router.get("/machines/{machine_id}/events-daily")
def events_daily(machine_id: str, days: int = Query(14, le=90)):
    """WARN/ERROR/CRITICAL events per IST day and component."""
    db = get_db()
    last = db.raw_logs.find_one({"machine_id": machine_id}, sort=[("ts", -1)])
    if not last:
        return []
    from datetime import timedelta
    rows = db.raw_logs.aggregate([
        {"$match": {"machine_id": machine_id, "ts": {"$gt": last["ts"] - timedelta(days=days)},
                    "level": {"$in": ["WARN", "ERROR", "CRITICAL"]}}},
        {"$group": {"_id": {"day": {"$dateToString": {"date": "$ts", "format": "%Y-%m-%d", "timezone": "Asia/Kolkata"}},
                            "component": "$component"}, "n": {"$sum": 1}}},
    ])
    by_day: dict[str, dict] = {}
    for r in rows:
        d = by_day.setdefault(r["_id"]["day"], {"day": r["_id"]["day"]})
        d[r["_id"]["component"] or "UNKNOWN"] = r["n"]
    return [by_day[k] for k in sorted(by_day)]


@router.get("/models/metrics")
def model_metrics():
    from .state import State
    out = {"nlp": State.nlp.metrics if State.nlp else None}
    out.update(State.models.metrics if State.models else {})
    return out


# -------------------------------------------------------------------- NLP
def _nlp():
    from .state import State
    if State.nlp is None:
        raise HTTPException(503, "NLP model not trained yet: run python -m scripts.build_nlp")
    return State.nlp


@router.get("/nlp/templates")
def nlp_templates():
    nlp = _nlp()
    db = get_db()
    counts = {r["_id"]: r for r in db.raw_logs.aggregate([
        {"$group": {"_id": "$template_id", "n": {"$sum": 1}, "component": {"$first": "$component"},
                    "last": {"$max": "$ts"}, "machines": {"$addToSet": "$machine_id"}}}])}
    out = []
    for tid in nlp.template_text:
        c = counts.get(tid, {})
        out.append({"template_id": tid, "template": nlp.current_template(tid), "count": c.get("n", 0),
                    "component": nlp.template_component.get(tid) or c.get("component"),
                    "machines": len(c.get("machines", [])), "last_seen": c.get("last")})
    return sorted(out, key=lambda x: -x["count"])


@router.get("/nlp/metrics")
def nlp_metrics():
    return _nlp().metrics


class TextsIn(BaseModel):
    texts: list[str] = Field(..., max_length=200)


@router.post("/nlp/classify")
def nlp_classify(body: TextsIn):
    res = _nlp().classify_texts(body.texts)
    return [{"text": t, "component": c, "confidence": round(p, 3)} for t, (c, p) in zip(body.texts, res)]


@router.get("/nlp/search")
def nlp_search(q: str, machine_id: str | None = None, state: str | None = None, limit: int = Query(50, le=500)):
    """Semantic log search: find log lines whose meaning matches the query."""
    found = _nlp().search(q, k=8)
    top = found[0][2] if found else 0
    # keep templates close in meaning to the best match, so weak matches don't flood the results
    hits = [h for h in found if h[2] >= max(0.3, top - 0.08)] or found[:2]
    f: dict = {**_mfilter(state), "template_id": {"$in": [h[0] for h in hits]}}
    if machine_id:
        f["machine_id"] = machine_id
    logs = [clean(x) for x in get_db().raw_logs.find(f).sort("ts", -1).limit(limit)]
    return {"templates": [{"template_id": t, "template": s, "similarity": round(v, 3)} for t, s, v in hits], "logs": logs}


class TxnIn(BaseModel):
    machine_id: str
    hour: datetime
    issued: int
    failed: int
    avg_latency_ms: float | None = None
    up: bool = True


@router.post("/ingest/transactions")
def ingest_transactions(rows: list[TxnIn]):
    db = get_db()
    n = 0
    for r in rows:
        d = r.model_dump()
        d["hour"] = d["hour"].replace(minute=0, second=0, microsecond=0)
        db.transactions.update_one({"machine_id": d["machine_id"], "hour": d["hour"]}, {"$set": d}, upsert=True)
        n += 1
    return {"upserted": n}


# ------------------------------------------------------- alerts & tickets
def _oid(x: str) -> ObjectId:
    try:
        return ObjectId(x)
    except Exception:
        raise HTTPException(400, "bad id")


def _publish(msg: dict) -> None:
    from .state import State
    if State.publish:
        State.publish(msg)


def _rescore_and_alert(db) -> list[dict]:
    from .alerts import generate_alerts
    from .scoring import score_fleet
    from .state import State
    with State.lock:
        docs = score_fleet(db, State.models, ks=[0], write_history=False)
        generate_alerts(db, docs, State.models.failure.threshold)
    return docs


@router.get("/alerts")
def list_alerts(status: str = "open,acknowledged", machine_id: str | None = None, state: str | None = None,
                limit: int = Query(200, le=1000)):
    f: dict = _mfilter(state)
    if status != "all":
        f["status"] = {"$in": status.split(",")}
    if machine_id:
        f["machine_id"] = machine_id
    sev = {"critical": 0, "high": 1, "medium": 2}
    rows = [clean(a) for a in get_db().alerts.find(f).sort("created_ts", -1).limit(limit)]
    return sorted(rows, key=lambda a: (a["status"] != "open", sev.get(a.get("severity"), 3), -(a.get("prob") or 0)))


@router.get("/alerts/stats")
def alert_stats(state: str | None = None):
    db = get_db()
    mf = _mfilter(state)
    out = {s: db.alerts.count_documents({**mf, "status": s}) for s in ["open", "acknowledged", "resolved", "auto_resolved", "dismissed"]}
    out["confirmed"] = db.alerts.count_documents({**mf, "feedback": "confirmed"})
    out["false_alarm"] = db.alerts.count_documents({**mf, "feedback": "false_alarm", "status": {"$ne": "dismissed"}}) + out["dismissed"]
    judged = out["confirmed"] + out["false_alarm"]
    out["field_precision"] = round(out["confirmed"] / judged, 3) if judged else None
    out["escalated_to_breakdown"] = db.alerts.count_documents({**mf, "escalated_ts": {"$exists": True}})
    return out


class AlertPatch(BaseModel):
    status: str


@router.patch("/alerts/{alert_id}")
def patch_alert(alert_id: str, body: AlertPatch):
    if body.status not in ("acknowledged", "dismissed", "open"):
        raise HTTPException(400, "status must be acknowledged, dismissed or open")
    db = get_db()
    upd = {"status": body.status}
    if body.status == "dismissed":
        upd["feedback"] = "false_alarm"
    r = db.alerts.find_one_and_update({"_id": _oid(alert_id)}, {"$set": upd}, return_document=True)
    if not r:
        raise HTTPException(404, "alert not found")
    _publish({"type": "alerts_changed"})
    return clean(r)


@router.get("/tickets")
def list_tickets(status: str = "all", machine_id: str | None = None, state: str | None = None):
    f: dict = _mfilter(state)
    if status != "all":
        f["status"] = {"$in": status.split(",")}
    if machine_id:
        f["machine_id"] = machine_id
    order = {"P1": 0, "P2": 1, "P3": 2}
    rows = [clean(t) for t in get_db().tickets.find(f).sort("opened_ts", -1).limit(500)]
    return sorted(rows, key=lambda t: (t["status"] == "resolved", order.get(t["priority"], 3)))


class TicketIn(BaseModel):
    machine_id: str
    component: str
    alert_id: str | None = None
    source: str = "manual"
    technician: str | None = None


@router.post("/tickets")
def post_ticket(body: TicketIn):
    from .alerts import create_ticket
    from .scoring import data_now
    db = get_db()
    try:
        t = create_ticket(db, body.machine_id, body.component, data_now(db), body.alert_id, body.source, body.technician)
    except ValueError as e:
        raise HTTPException(400, str(e))
    _publish({"type": "tickets_changed"})
    return clean(t)


class TicketPatch(BaseModel):
    status: str
    fault_found: bool = True
    actual_cause: str | None = None
    notes: str = ""
    technician: str | None = None


@router.patch("/tickets/{ticket_id}")
def patch_ticket(ticket_id: str, body: TicketPatch):
    from .alerts import resolve_ticket
    from .scoring import data_now
    from .state import State
    db = get_db()
    t = db.tickets.find_one({"_id": _oid(ticket_id)})
    if not t:
        raise HTTPException(404, "ticket not found")
    if body.actual_cause and body.actual_cause not in catalog.COMPONENTS:
        raise HTTPException(400, "unknown component")
    if body.status == "in_progress":
        db.tickets.update_one({"_id": t["_id"]}, {"$set": {"status": "in_progress", "started_ts": data_now(db),
                                                           **({"technician": body.technician} if body.technician else {})}})
    elif body.status == "resolved":
        now = data_now(db)
        t = resolve_ticket(db, ticket_id, now, body.fault_found, body.actual_cause, body.notes, body.technician)
        outcome = State.live.intervene(t["machine_id"], t["actual_cause"] or t["component"], now) if State.live else None
        db.tickets.update_one({"_id": t["_id"]}, {"$set": {"sim_outcome": outcome}})
        _rescore_and_alert(db)
    else:
        raise HTTPException(400, "status must be in_progress or resolved")
    _publish({"type": "tickets_changed"})
    return clean(db.tickets.find_one({"_id": t["_id"]}))


# ------------------------------------------------------- models & live
@router.post("/models/retrain")
def retrain():
    from .alerts import generate_alerts
    from .scoring import score_fleet, train_all
    from .state import State
    db = get_db()
    with State.lock:
        models = train_all(db)
        State.models = models
        docs = score_fleet(db, models, ks=[0])
        generate_alerts(db, docs, models.failure.threshold)
    _publish({"type": "retrained"})
    return models.metrics


class LiveIn(BaseModel):
    running: bool


@router.get("/live")
def live_status():
    from .state import State
    return State.live.status()


@router.post("/live")
def live_control(body: LiveIn):
    from .state import State
    try:
        return State.live.start() if body.running else State.live.stop()
    except RuntimeError as e:
        raise HTTPException(409, str(e))
