"""Train the failure / anomaly / DeepLog / life models and score the fleet.

    python -m scripts.train
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.db import get_db  # noqa: E402
from app.alerts import generate_alerts  # noqa: E402
from app.scoring import backfill_history, train_all  # noqa: E402

if __name__ == "__main__":
    db = get_db()
    models = train_all(db)
    print(json.dumps(models.metrics, indent=2, default=str))
    n = backfill_history(db, models, days=14)
    print(f"health snapshots written: {n} history + {db.health.count_documents({})} current")
    new = generate_alerts(db, list(db.health.find()), models.failure.threshold)
    print(f"alerts opened: {len(new)}")
