from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from engine.logformat import format_line, parse_line
from engine.simulator import FleetSimulator, to_hours

NOW = datetime(2026, 12, 12, 6, 0, tzinfo=timezone.utc)


def test_log_line_roundtrip():
    line = format_line(NOW, "ATVM-DDR-01", "WARN", "Hopper 2 dispense retry cnt=3 coin=10", "HOP-201")
    assert line == "2026-12-12T06:00:00Z ATVM-DDR-01 WARN [HOP-201] Hopper 2 dispense retry cnt=3 coin=10"
    d = parse_line(line)
    assert d["code"] == "HOP-201" and d["level"] == "WARN" and d["ts"] == NOW
    free = parse_line("2026-12-12T06:00:00Z TVM-M1-AND-01 WARNING Cutter blade did not return")
    assert free["code"] is None and free["level"] == "WARN"
    assert parse_line("garbage line") is None


@pytest.fixture(scope="module")
def sim():
    return FleetSimulator(now=NOW, history_days=60, seed=7)


def test_fleet_shape(sim):
    assert 250 <= len(sim.machines) <= 350
    assert len({m.state for m in sim.machines}) == 31  # every state/UT that has a railway
    assert {m.kind for m in sim.machines} == {"ATVM", "TVM"}
    assert len({m.machine_id for m in sim.machines}) == len(sim.machines)


def test_errors_ramp_up_before_failures(sim):
    """Precursor codes for a component should be much more frequent in the 3 days
    before its (non-silent) failures than in a quiet period."""
    before, quiet = 0, 0
    checked = 0
    for m in sim.machines:
        fails = [f for f in m.failures["PRINTER"] if not f.silent and sim.start_h + 20 * 24 < f.t < sim.now_h]
        if not fails:
            continue
        f = fails[0]
        out_before = sim.emit(m, f.t - 72, f.t)
        out_quiet = sim.emit(m, f.t - f.lead - 72, f.t - f.lead)
        count = lambda out: sum(1 for ln in out["lines"] if "Print" in ln or "print" in ln or "Cutter" in ln or "Thermal" in ln)
        before += count(out_before)
        quiet += count(out_quiet)
        checked += 1
    assert checked >= 5
    assert before > 4 * max(quiet, 1), (before, quiet)


def test_emit_is_reproducible(sim):
    m = sim.machines[0]
    a = sim.emit(m, sim.now_h - 48, sim.now_h)
    b = sim.emit(m, sim.now_h - 48, sim.now_h)
    assert a["lines"] == b["lines"]
    assert all(parse_line(ln) for ln in a["lines"])


@pytest.fixture(scope="module")
def client():
    from app.db import get_db
    from app.main import app
    db = get_db()
    for c in ["machines", "raw_logs", "transactions", "rejected_lines"]:
        db.drop_collection(c)
    db.machines.insert_one({"_id": "ATVM-DDR-01", "machine_id": "ATVM-DDR-01", "kind": "ATVM",
                            "location": {"type": "Point", "coordinates": [72.843, 19.018]}})
    with TestClient(app) as c:
        yield c
    get_db().client.drop_database("tvm_ews_test")


def test_api_ingest_and_query(client):
    r = client.get("/api/status")
    assert r.status_code == 200 and r.json()["database"] == "ok"
    lines = [
        "2026-12-12T06:00:00Z ATVM-DDR-01 WARN [HOP-201] Hopper 2 dispense retry cnt=3 coin=10",
        "2026-12-12T06:05:00Z ATVM-DDR-01 ERROR Cutter blade did not return to home position (retry 2)",
        "2026-12-12T06:06:00Z ATVM-XXX-99 INFO Unknown machine",
        "not a log line",
    ]
    r = client.post("/api/ingest/lines", json={"lines": lines})
    assert r.json()["accepted"] == 2 and r.json()["rejected"] == 2
    logs = client.get("/api/logs", params={"machine_id": "ATVM-DDR-01"}).json()
    assert len(logs) == 2
    coded = next(x for x in logs if x["code"] == "HOP-201")
    assert coded["component"] == "COIN_HOPPER" and coded["severity"] == "WARN"
    r = client.post("/api/ingest/file", files={"file": ("x.log", "\n".join(lines[:1]).encode())})
    assert r.json()["accepted"] == 1
    assert client.get("/api/machines").json()[0]["id"] == "ATVM-DDR-01"
    assert client.get("/api/machines/NOPE").status_code == 404
