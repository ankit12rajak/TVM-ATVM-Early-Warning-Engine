"""Alerts, work orders, feedback loop, live simulation and WebSocket."""
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.alerts import generate_alerts
from engine.simulator import FleetSimulator, to_hours


@pytest.fixture(scope="module")
def client(pipeline):
    from app.main import app
    db, models = pipeline
    generate_alerts(db, list(db.health.find()), models.failure.threshold)
    with TestClient(app) as c:
        yield c


def test_alerts_open_once(client, pipeline):
    db, models = pipeline
    alerts = client.get("/api/alerts").json()
    assert alerts, "expected early-warning alerts"
    assert all(a["prob"] >= models.failure.threshold or a["type"] == "breakdown" for a in alerts)
    assert all(a["reasons"] for a in alerts if a["type"] == "early_warning")
    before = db.alerts.count_documents({})
    generate_alerts(db, list(db.health.find()), models.failure.threshold)
    assert db.alerts.count_documents({}) == before, "re-scoring must update, not duplicate"


def test_work_order_feedback_loop(client, pipeline):
    db, models = pipeline
    alert = next(a for a in client.get("/api/alerts").json() if a["type"] == "early_warning")
    mid, comp = alert["machine_id"], alert["component"]

    t = client.post("/api/tickets", json={"machine_id": mid, "component": comp, "alert_id": alert["id"]}).json()
    assert t["status"] == "open" and t["number"].startswith("WO-")
    assert client.post("/api/tickets", json={"machine_id": mid, "component": comp}).json()["id"] == t["id"]
    assert db.alerts.find_one({"machine_id": mid, "component": comp, "status": "acknowledged"})

    assert client.patch(f"/api/tickets/{t['id']}", json={"status": "in_progress"}).json()["status"] == "in_progress"
    # what should happen, from a fresh copy of the simulator (hidden ground truth)
    from app.scoring import data_now
    meta = db.sim_meta.find_one()
    fresh = FleetSimulator(now=meta["now"], history_days=meta["history_days"], seed=meta["seed"],
                           horizon_days=meta["horizon_days"])
    expected = fresh.apply_intervention(mid, comp, to_hours(data_now(db)))
    done = client.patch(f"/api/tickets/{t['id']}", json={"status": "resolved", "fault_found": True,
                                                         "notes": "replaced part"}).json()
    assert done["status"] == "resolved"
    assert done["sim_outcome"] == expected
    assert db.sim_interventions.count_documents({"machine_id": mid, "component": comp}) == 1
    assert db.maintenance.find_one({"machine_id": mid, "source": "work_order", "component": comp})
    assert db.alerts.find_one({"_id": db.alerts.find_one({"machine_id": mid, "component": comp, "feedback": "confirmed"})["_id"]})
    # after the repair the model should no longer flag this component
    h = db.health.find_one({"machine_id": mid})
    c = next(x for x in h["components"] if x["component"] == comp)
    assert c["prob"] < alert["prob"]
    assert client.get("/api/alerts/stats").json()["confirmed"] >= 1


def test_intervention_prevents_failure():
    from datetime import datetime, timezone
    sim = FleetSimulator(now=datetime(2026, 12, 12, tzinfo=timezone.utc), history_days=30, seed=5)
    # find a component in its pre-failure ramp right now
    target = None
    for m in sim.machines:
        for comp, fails in m.failures.items():
            for f in fails:
                if f.t - f.lead < sim.now_h < f.t - 24:
                    target = (m, comp, f)
    assert target
    m, comp, f = target
    assert sim.apply_intervention(m.machine_id, comp, sim.now_h) == "failure_prevented"
    out = sim.emit(m, sim.now_h, f.t + 48)
    code = {"PRINTER": "PRN-900", "COIN_HOPPER": "HOP-900", "NOTE_ACCEPTOR": "NTA-900", "CARD_READER": "CRD-900",
            "TOUCHSCREEN": "TCH-900", "NETWORK": "NET-900", "POWER": "PWR-900"}[comp]
    assert not any(code in ln for ln in out["lines"])


def test_live_tick_and_websocket(client, pipeline):
    from app.live import wall_h
    from app.scoring import data_now
    from app.state import State
    db, _ = pipeline
    sent = []
    runner = State.live
    runner.broadcast = sent.append
    runner.sim = runner._load_sim()
    runner.clock_h = wall_h() - 0.5          # pretend the feed stopped 30 minutes ago
    runner.last_history_h = runner.clock_h
    n_before = db.raw_logs.count_documents({})
    res = runner.tick(force_score=True)
    assert res["scored"] and res["lines"] > 0 and db.raw_logs.count_documents({}) > n_before
    assert abs(runner.clock_h - wall_h()) < 0.01, "live clock must follow the real clock"
    assert sent and sent[-1]["type"] == "tick"
    assert abs(to_hours(data_now(db)) - wall_h()) < 0.01
    with client.websocket_connect("/ws") as ws:
        assert ws.receive_json()["type"] == "hello"
    assert client.get("/api/live").json()["running"] is False


def test_state_filter(client, pipeline):
    states = client.get("/api/states").json()
    assert len(states) == 36  # every state and union territory
    assert {s["id"] for s in states if s["machines"] == 0} == {"SK", "AN", "DH", "LA", "LD"}
    for st in [s for s in states if s["id"] in ("MH", "WB", "DL")]:
        ms = client.get("/api/machines", params={"state": st["id"]}).json()
        assert len(ms) == st["machines"] and all(m["state"] == st["id"] for m in ms)
        summ = client.get("/api/fleet/summary", params={"state": st["id"]}).json()
        assert summ["machines"] == st["machines"]
    assert len(client.get("/api/machines").json()) == sum(s["machines"] for s in states)
