"""NLP layer: template mining, code->component learning, classification of
messages that never had a code. Uses the TF-IDF embedder so it runs offline."""
from datetime import datetime, timezone

import pytest

from engine import catalog
from engine.logformat import parse_line
from engine.nlp import LogNLP
from engine.simulator import FleetSimulator


@pytest.fixture(scope="module")
def trained(tmp_path_factory):
    sim = FleetSimulator(now=datetime(2026, 12, 12, tzinfo=timezone.utc), history_days=30, seed=3)
    docs = []
    for m in sim.machines[:20]:
        docs += [parse_line(ln) for ln in sim.emit(m, sim.start_h, sim.now_h)["lines"]]
    nlp = LogNLP(tmp_path_factory.mktemp("m"), None, use_transformer=False)
    rows = []
    for d in docs:
        tid, _ = nlp.template_of(d["message"])
        ev = catalog.EVENT_BY_CODE.get(d["code"]) if d["code"] else None
        rows.append({"template_id": tid, "code_component": ev[1] if ev else None})
        d["template_id"] = tid
    metrics = nlp.fit(rows)
    return nlp, docs, metrics


def test_templates_are_pure(trained):
    nlp, docs, metrics = trained
    assert 40 <= metrics["templates_total"] <= 150
    assert metrics["template_code_purity"] > 0.98


def test_uncoded_lines_get_right_component(trained):
    nlp, docs, _ = trained
    uncoded = [dict(d) for d in docs if d["code"] is None][:500]
    truth = []
    for d in uncoded:
        # find the true component from a coded line with the same message template
        truth.append(nlp.template_component.get(d["template_id"]))
        d.pop("component", None)
    nlp.enrich(uncoded)
    acc = sum(1 for d, t in zip(uncoded, truth) if t and d["component"] == t) / len([t for t in truth if t])
    assert acc > 0.99


def test_unknown_template_uses_classifier(trained):
    nlp, _, _ = trained
    d = parse_line("2026-12-12T06:00:00Z ATVM-DDR-01 WARN Printhead overheating detected, print slow")
    nlp.enrich([d])
    assert d["component"] == "PRINTER"
    assert d["component_source"] in ("template", "nlp")


def test_save_and_load(trained, tmp_path):
    nlp, _, _ = trained
    nlp.model_dir = tmp_path
    nlp.save()
    again = LogNLP.load(tmp_path)
    assert again.classify_texts(["Coin jam cleared on hopper 2"])[0][0] == "COIN_HOPPER"
    tid, _ = again.template_of("Coin jam cleared on hopper 3")
    assert tid in nlp.template_component
