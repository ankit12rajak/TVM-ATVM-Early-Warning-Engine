"""Live mode: the simulated fleet runs on the real clock, so the dashboard always
shows the current date and time. Every few seconds:
    simulator -> new raw log lines -> ingest (+NLP)
and every ``score_every`` seconds:
    score fleet -> alerts -> WebSocket push
When the server starts after a pause, the missing period (up to 30 days) is
filled in first. With real machines, replace the simulator with the machines'
log feed (the /api/ingest endpoints) and keep the scoring loop.
"""
from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, timezone

from pymongo.errors import BulkWriteError

from engine.simulator import FleetSimulator, from_hours, to_hours

from .alerts import generate_alerts
from .db import get_db
from .ingest import ingest_lines
from .scoring import score_fleet
from .state import State

log = logging.getLogger(__name__)
MAX_CATCH_UP_H = 30 * 24


def wall_h() -> float:
    return to_hours(datetime.now(timezone.utc))


class LiveRunner:
    def __init__(self, broadcast):
        self.broadcast = broadcast       # callable(dict) -> None, thread-safe
        self.running = False
        self.tick_seconds = 5.0          # how often new log lines are generated
        self.score_every = 30.0          # how often the fleet is re-scored (seconds)
        self.sim: FleetSimulator | None = None
        self.clock_h: float | None = None
        self.last_history_h: float | None = None
        self.last_score_wall = 0.0
        self.last_tick: dict = {}
        self.catching_up = False
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()

    # ------------------------------------------------------------ simulator
    def _load_sim(self) -> FleetSimulator | None:
        db = get_db()
        meta = db.sim_meta.find_one({"_id": "sim"})
        if not meta:
            return None
        sim = FleetSimulator(now=meta["now"], history_days=meta["history_days"], seed=meta["seed"],
                             horizon_days=meta.get("horizon_days", 120))
        for iv in db.sim_interventions.find().sort("ts", 1):
            sim.apply_intervention(iv["machine_id"], iv["component"], to_hours(iv["ts"]))
        return sim

    def intervene(self, machine_id: str, component: str, ts: datetime) -> str | None:
        """Record a technician's repair and apply it to the simulated machine.
        Load the simulator first, so the saved interventions it replays don't include this one."""
        if self.sim is None:
            self.sim = self._load_sim()
        get_db().sim_interventions.insert_one({"machine_id": machine_id, "component": component, "ts": ts})
        return self.sim.apply_intervention(machine_id, component, to_hours(ts)) if self.sim else None

    # ---------------------------------------------------------------- control
    def start(self) -> dict:
        if self.running:
            return self.status()
        if self.sim is None:
            self.sim = self._load_sim()
        if self.sim is None:
            raise RuntimeError("no simulation data: run python -m scripts.seed first")
        if State.models is None:
            raise RuntimeError("models not trained: run python -m scripts.train first")
        meta = get_db().sim_meta.find_one({"_id": "sim"})
        self.clock_h = to_hours(meta.get("emitted_until") or meta["now"])
        self.last_history_h = self.clock_h
        self.running = True
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True, name="live-sim")
        self._thread.start()
        return self.status()

    def stop(self) -> dict:
        self.running = False
        self._stop.set()
        return self.status()

    def status(self) -> dict:
        return {"running": self.running, "catching_up": self.catching_up, "tick_seconds": self.tick_seconds,
                "score_every": self.score_every,
                "clock": from_hours(self.clock_h).isoformat() if self.clock_h else None, "last_tick": self.last_tick}

    # ------------------------------------------------------------------ loop
    def _loop(self) -> None:
        try:
            self.catch_up()
        except Exception:
            log.exception("live catch-up failed")
        while not self._stop.is_set():
            t0 = time.time()
            try:
                self.tick()
            except Exception:  # keep running; surface in logs
                log.exception("live tick failed")
            self._stop.wait(max(0.5, self.tick_seconds - (time.time() - t0)))

    def catch_up(self) -> None:
        """Fill the period between the last generated data and now."""
        now = wall_h()
        if now - self.clock_h < 0.25:
            return
        self.catching_up = True
        try:
            self.clock_h = max(self.clock_h, now - MAX_CATCH_UP_H)
            self.broadcast({"type": "catching_up", "from": from_hours(self.clock_h).isoformat()})
            while self.clock_h < now - 1e-6 and not self._stop.is_set():
                self._emit(self.clock_h, min(self.clock_h + 24, now))
            self.tick(force_score=True)
        finally:
            self.catching_up = False

    def _emit(self, a: float, b: float) -> dict:
        db = get_db()
        sim = self.sim
        sim.now_h, sim.now = b, from_hours(b)
        lines, txns, maint = [], [], []
        for m in sim.machines:
            out = sim.emit(m, a, b)
            lines += out["lines"]
            txns += out["transactions"]
            maint += [x for x in out["maintenance"] if x["type"] == "corrective"]
        with State.lock:
            res = ingest_lines(db, lines, set(sim.by_id))
            if txns:
                try:
                    db.transactions.insert_many(txns, ordered=False)
                except BulkWriteError:
                    pass  # hour already recorded
            if maint:
                db.maintenance.insert_many(maint)
            self.clock_h = b
            db.sim_meta.update_one({"_id": "sim"}, {"$set": {"emitted_until": from_hours(b)}})
        return {"lines": res["accepted"], "repairs": len(maint)}

    def tick(self, force_score: bool = False) -> dict:
        a, b = self.clock_h, wall_h()
        emitted = self._emit(a, b) if b > a else {"lines": 0, "repairs": 0}
        now = from_hours(self.clock_h)
        msg = {"type": "tick", "clock": now.isoformat(), **emitted, "scored": False, "alerts": []}
        if force_score or time.time() - self.last_score_wall >= self.score_every:
            db = get_db()
            with State.lock:
                write_hist = self.clock_h - self.last_history_h >= 1.0 or force_score
                if write_hist:
                    self.last_history_h = self.clock_h
                docs = score_fleet(db, State.models, now=now, ks=[0], write_history=write_hist)
                new_alerts = generate_alerts(db, docs, State.models.failure.threshold)
            self.last_score_wall = time.time()
            counts: dict[str, int] = {}
            for d in docs:
                counts[d["status"]] = counts.get(d["status"], 0) + 1
            msg.update(scored=True, by_status=counts, alerts=[
                {"id": str(x["_id"]), "machine_id": x["machine_id"], "label": x["label"], "prob": x["prob"],
                 "type": x["type"], "severity": x["severity"], "station_name": x.get("station_name")}
                for x in new_alerts])
        self.last_tick = {k: v for k, v in msg.items() if k != "alerts"}
        self.broadcast(msg)
        return self.last_tick
