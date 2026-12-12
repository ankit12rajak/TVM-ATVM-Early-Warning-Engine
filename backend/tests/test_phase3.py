"""End-to-end on a test database: seed -> NLP -> train -> score.
Checks the early warning actually warns before failures."""
from datetime import timedelta

def test_failure_model_warns_early(pipeline):
    _, models = pipeline
    m = models.metrics["failure_model"]
    assert m["roc_auc"] > 0.8, m
    assert m["failure_catch_rate"] > 0.6, m
    assert m["median_lead_days"] >= 2, m
    assert m["precision"] > 0.6, m


def test_health_records(pipeline):
    db, models = pipeline
    h = list(db.health.find())
    assert len(h) == db.machines.count_documents({})
    for x in h:
        assert 0 <= x["health_score"] <= 100
        assert x["status"] in {"HEALTHY", "WATCH", "AT_RISK", "DOWN"}
        assert len(x["components"]) == 7
        assert x["components"][0]["prob"] >= x["components"][-1]["prob"]
    # machines predicted to fail must say why (degraded machines already have a failed part)
    risky = [x for x in h if x["status"] == "AT_RISK" and not x.get("degraded_component")]
    assert all(x["components"][0]["reasons"] for x in risky)
    assert db.health_history.count_documents({}) == 4 * len(h)


def test_predictions_match_hidden_truth(pipeline):
    """Machines flagged now should mostly really fail within the horizon."""
    db, models = pipeline
    now = max(x["ts"] for x in db.health.find())
    truth = {(t["machine_id"], t["component"]) for t in
             db.sim_failures.find({"failure_ts": {"$gt": now, "$lte": now + timedelta(days=7)}})}
    thr = models.failure.threshold
    flagged = {(x["machine_id"], c["component"]) for x in db.health.find()
               for c in x["components"] if c["prob"] >= thr and not c["down"]}
    assert flagged, "nothing flagged"
    assert len(flagged & truth) / len(flagged) >= 0.5


def test_life_model_and_rul(pipeline):
    _, models = pipeline
    from engine.models import rul_days
    assert rul_days(models.life, "PRINTER", 10, 0.95) < 3
    assert rul_days(models.life, "PRINTER", 10, 0.01) > 20
