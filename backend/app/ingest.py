"""Ingest raw log lines: split into fields, enrich (code dictionary + NLP), store."""
from __future__ import annotations

from typing import Callable, Iterable

from pymongo.database import Database

from engine import catalog
from engine.logformat import parse_line

# The NLP enricher is plugged in once the models are trained (Phase 2).
_enricher: Callable[[list[dict]], None] | None = None


def set_enricher(fn: Callable[[list[dict]], None] | None) -> None:
    global _enricher
    _enricher = fn


def code_fields(doc: dict) -> None:
    """Fill component/severity from the error-code dictionary when a code is present."""
    code = doc.get("code")
    ev = catalog.EVENT_BY_CODE.get(code) if code else None
    if ev:
        doc["component"] = ev[1]
        doc["severity"] = ev[2]
        doc["component_source"] = "code"
    else:
        doc.setdefault("component", None)
        doc["severity"] = doc["level"]
        doc["component_source"] = None


def ingest_lines(db: Database, lines: Iterable[str], known_machines: set[str] | None = None) -> dict:
    docs, rejected = [], []
    if known_machines is None:
        known_machines = set(db.machines.distinct("_id"))
    for line in lines:
        if not line or not line.strip():
            continue
        doc = parse_line(line)
        if doc is None:
            rejected.append({"line": line[:500], "reason": "unparseable"})
            continue
        if doc["machine_id"] not in known_machines:
            rejected.append({"line": line[:500], "reason": f"unknown machine {doc['machine_id']}"})
            continue
        code_fields(doc)
        docs.append(doc)
    if docs and _enricher is not None:
        _enricher(docs)
    if docs:
        db.raw_logs.insert_many(docs, ordered=False)
    if rejected:
        db.rejected_lines.insert_many([dict(r) for r in rejected])
    return {"accepted": len(docs), "rejected": len(rejected), "rejected_samples": rejected[:5]}
