"""Loaded models shared by the API (NLP + prediction models)."""
from __future__ import annotations

import logging
import threading

from engine.nlp import LogNLP

from .config import MODEL_DIR
from .ingest import set_enricher

log = logging.getLogger(__name__)


class State:
    nlp: LogNLP | None = None
    nlp_mtime: float | None = None
    nlp_templates_at_load: int = 0
    models = None
    lock = threading.RLock()
    live = None        # LiveRunner
    publish = None     # callable(dict): push a message to all WebSocket clients


def load_nlp() -> LogNLP | None:
    State.nlp = LogNLP.load(MODEL_DIR)
    p = MODEL_DIR / "nlp.pkl"
    State.nlp_mtime = p.stat().st_mtime if p.exists() else None
    State.nlp_templates_at_load = len(State.nlp.template_text) if State.nlp else 0
    set_enricher(State.nlp.enrich if State.nlp else None)
    return State.nlp


def save_nlp_if_unchanged() -> bool:
    """Persist templates learned while running, unless the model was rebuilt on disk meanwhile."""
    nlp = State.nlp
    p = MODEL_DIR / "nlp.pkl"
    if nlp is None or len(nlp.template_text) == State.nlp_templates_at_load:
        return False
    if p.exists() and p.stat().st_mtime != State.nlp_mtime:
        log.warning("nlp.pkl was rebuilt while the server ran; not overwriting it")
        return False
    nlp.save()
    return True


def load_models():
    from .scoring import Models
    State.models = Models.load()
    return State.models
