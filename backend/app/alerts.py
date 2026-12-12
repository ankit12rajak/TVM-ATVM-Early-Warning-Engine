"""Alert engine + work orders (tickets) + technician feedback."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from bson import ObjectId
from pymongo.database import Database

from engine import catalog

OPEN = ["open", "acknowledged"]
TECHS = ["R. Patil", "S. Khan", "A. Shinde", "M. Iyer", "P. Desai", "K. Naik"]


def _severity(prob: float, down: bool) -> str:
    if down or prob >= 0.8:
        return "critical"
    if prob >= 0.6:
        return "high"
    return "medium"


def generate_alerts(db: Database, health_docs: list[dict], threshold: float) -> list[dict]:
    """Open/update/auto-resolve alerts from the current health scores.
    Returns the alerts that were newly opened (for live notifications)."""
    new_alerts = []
    machines = {m["_id"]: m for m in db.machines.find({}, {"station_name": 1, "kind": 1})}
    for h in health_docs:
        mid = h["machine_id"]
        for c in h["components"]:
            comp, prob, down = c["component"], c["prob"], c["down"]
            existing = db.alerts.find_one({"machine_id": mid, "component": comp, "status": {"$in": OPEN}})
            firing = down or prob >= threshold
            if firing:
                kind = "breakdown" if down else "early_warning"
                fields = {
                    "prob": prob, "rul_days": c["rul_days"], "reasons": c["reasons"],
                    "severity": _severity(prob, down), "type": kind, "last_ts": h["ts"],
                    "health_score": h["health_score"],
                }
                if existing:
                    if existing.get("type") == "early_warning" and kind == "breakdown":
                        fields["escalated_ts"] = h["ts"]
                    fields["peak_prob"] = max(existing.get("peak_prob", 0), prob)
                    db.alerts.update_one({"_id": existing["_id"]}, {"$set": fields})
                else:
                    doc = {
                        "machine_id": mid, "component": comp, "label": c["label"],
                        "station_name": machines.get(mid, {}).get("station_name"),
                        "status": "open", "created_ts": h["ts"], "peak_prob": prob,
                        "first_prob": prob, "action": c["action"], "spare": c["spare"], **fields,
                    }
                    doc["_id"] = db.alerts.insert_one(doc).inserted_id
                    new_alerts.append(doc)
            elif existing and prob < threshold * 0.5 and not existing.get("ticket_id"):
                # condition cleared on its own (e.g. a transient burst of errors)
                db.alerts.update_one({"_id": existing["_id"]}, {"$set": {
                    "status": "auto_resolved", "resolved_ts": h["ts"], "prob": prob}})
    return new_alerts


def create_ticket(db: Database, machine_id: str, component: str, now: datetime,
                  alert_id: str | None = None, source: str = "manual", technician: str | None = None) -> dict:
    if component not in catalog.COMPONENTS:
        raise ValueError(f"unknown component {component}")
    if not db.machines.find_one({"_id": machine_id}):
        raise ValueError(f"unknown machine {machine_id}")
    dup = db.tickets.find_one({"machine_id": machine_id, "component": component, "status": {"$ne": "resolved"}})
    if dup:
        return dup
    h = db.health.find_one({"machine_id": machine_id}) or {}
    comp = next((c for c in h.get("components", []) if c["component"] == component), {})
    alert = None
    if alert_id:
        alert = db.alerts.find_one({"_id": ObjectId(alert_id)})
    if alert is None:
        alert = db.alerts.find_one({"machine_id": machine_id, "component": component, "status": {"$in": OPEN}})
    rul = comp.get("rul_days", 7.0)
    down = comp.get("down", False)
    priority = "P1" if down or comp.get("prob", 0) >= 0.8 else "P2" if comp.get("prob", 0) >= 0.5 else "P3"
    n = db.tickets.count_documents({})
    ticket = {
        "number": f"WO-{1001 + n}",
        "machine_id": machine_id, "component": component, "label": catalog.COMPONENT_LABELS[component],
        "station_name": db.machines.find_one({"_id": machine_id}).get("station_name"),
        "status": "open", "priority": priority, "source": source,
        "opened_ts": now,
        "due_ts": now + timedelta(hours=4 if down else max(6.0, min(rul * 24 * 0.5, 72))),
        "technician": technician or TECHS[n % len(TECHS)],
        "prob_at_open": comp.get("prob"), "down_at_open": down,
        "reasons": comp.get("reasons", []),
        "action": catalog.ACTIONS[component]["action"], "spare": catalog.ACTIONS[component]["spare"],
        "alert_id": alert["_id"] if alert else None,
    }
    ticket["_id"] = db.tickets.insert_one(ticket).inserted_id
    if alert:
        db.alerts.update_one({"_id": alert["_id"]}, {"$set": {"status": "acknowledged", "ticket_id": ticket["_id"]}})
    return ticket


def resolve_ticket(db: Database, ticket_id: str, now: datetime, fault_found: bool, actual_cause: str | None,
                   notes: str = "", technician: str | None = None) -> dict:
    """Technician closes the work order. This is the feedback loop:
    - writes a maintenance record (resets the component's 'days since repair')
    - marks the alert as confirmed / false alarm (alert precision)
    The caller tells the simulator the part was fixed (LiveRunner.intervene)."""
    t = db.tickets.find_one({"_id": ObjectId(ticket_id)})
    if not t:
        raise ValueError("ticket not found")
    if t["status"] == "resolved":
        return t
    cause = actual_cause or t["component"]
    upd = {"status": "resolved", "closed_ts": now, "fault_found": fault_found, "actual_cause": cause if fault_found else None,
           "notes": notes, "technician": technician or t["technician"]}
    db.tickets.update_one({"_id": t["_id"]}, {"$set": upd})
    db.maintenance.insert_one({
        "machine_id": t["machine_id"], "type": "corrective" if t.get("down_at_open") else "predictive",
        "component": cause if fault_found else t["component"], "opened_ts": t["opened_ts"], "closed_ts": now,
        "failure_ts": now if t.get("down_at_open") else None,
        "actual_cause": cause if fault_found else None, "technician": upd["technician"],
        "notes": notes or t["action"], "source": "work_order", "ticket": t["number"],
    })
    if t.get("alert_id"):
        db.alerts.update_one({"_id": t["alert_id"]}, {"$set": {
            "status": "resolved", "resolved_ts": now, "feedback": "confirmed" if fault_found else "false_alarm"}})
    return db.tickets.find_one({"_id": t["_id"]})
