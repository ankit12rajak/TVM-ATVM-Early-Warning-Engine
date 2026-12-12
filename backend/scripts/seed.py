"""Generate the synthetic fleet history and load it into MongoDB.

    python -m scripts.seed [--days 120] [--seed 42] [--db tvm_ews]

Log lines go through the same ingest path the API uses.
"""
import argparse
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.db import ensure_indexes, get_db  # noqa: E402
from app.ingest import ingest_lines  # noqa: E402
from engine.simulator import FleetSimulator  # noqa: E402

HORIZON_DAYS = 120  # failures are scheduled this far ahead, for live mode
COLLECTIONS = ["machines", "raw_logs", "transactions", "maintenance", "sim_failures", "health", "health_history",
               "alerts", "tickets", "rejected_lines", "sim_interventions", "features"]


def seed(db, days: int = 120, seed_value: int = 42, now: datetime | None = None) -> dict:
    t0 = time.time()
    for c in COLLECTIONS:
        db.drop_collection(c)
    ensure_indexes(db)

    now = now or datetime.now(timezone.utc)
    sim = FleetSimulator(now=now, history_days=days, seed=seed_value, horizon_days=HORIZON_DAYS)
    db.machines.insert_many([m.doc() for m in sim.machines])
    db.sim_meta.replace_one({"_id": "sim"}, {"_id": "sim", "seed": seed_value, "now": sim.now,
                                               "history_days": days, "horizon_days": HORIZON_DAYS}, upsert=True)
    known = {m.machine_id for m in sim.machines}

    totals = {"lines": 0, "rejected": 0, "transactions": 0, "maintenance": 0}
    for m in sim.machines:
        out = sim.emit(m, sim.start_h, sim.now_h)
        res = ingest_lines(db, out["lines"], known)
        totals["lines"] += res["accepted"]
        totals["rejected"] += res["rejected"]
        if out["transactions"]:
            db.transactions.insert_many(out["transactions"])
            totals["transactions"] += len(out["transactions"])
        if out["maintenance"]:
            db.maintenance.insert_many(out["maintenance"])
            totals["maintenance"] += len(out["maintenance"])
    db.sim_failures.insert_many(sim.truth())

    down = sum(1 for m in sim.machines if sim.is_down_now(m)[0])
    totals["machines"] = len(sim.machines)
    print(f"machines={len(sim.machines)} down_now={down} {totals} "
          f"failures_in_window={db.sim_failures.count_documents({'future': False})} "
          f"future_failures={db.sim_failures.count_documents({'future': True})} "
          f"in {time.time() - t0:.1f}s")
    return totals


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=120)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--db", default=None)
    args = ap.parse_args()
    seed(get_db(args.db), args.days, args.seed)


if __name__ == "__main__":
    main()
