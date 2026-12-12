import os
import sys
from pathlib import Path

os.environ["MONGO_DB"] = "tvm_ews_test"
os.environ.setdefault("USE_TRANSFORMER", "0")
os.environ["LIVE_AUTOSTART"] = "0"
import tempfile
os.environ["MODEL_DIR"] = tempfile.mkdtemp(prefix="ews_test_models_")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402


@pytest.fixture(scope="session")
def pipeline():
    """Test database with 150 days of history, NLP built and models trained."""
    from datetime import datetime, timezone

    from app.db import get_db
    from app.scoring import backfill_history, train_all
    from scripts.build_nlp import build
    from scripts.seed import seed

    db = get_db()
    seed(db, days=100, seed_value=11, now=datetime.now(timezone.utc))
    build(db)
    models = train_all(db)
    backfill_history(db, models, days=3)
    yield db, models
    db.client.drop_database(db.name)
