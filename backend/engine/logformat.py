"""Raw log line format shared by the simulator, the ingest API and the parser.

    2026-12-01T10:02:11Z ATVM-DDR-01 WARN [HOP-201] Hopper 2 dispense retry cnt=3 coin=10

The ``[CODE]`` part is optional: some firmware writes free text only, which is
why the NLP layer has to work out the component from the message itself.
"""
import re
from datetime import datetime, timezone

LINE_RE = re.compile(
    r"^(?P<ts>\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z?)\s+"
    r"(?P<machine_id>[A-Z0-9][A-Z0-9\-]+)\s+"
    r"(?P<level>INFO|WARN|WARNING|ERROR|CRITICAL|FATAL)\s+"
    r"(?:\[(?P<code>[A-Z]{3}-\d{3})\]\s+)?"
    r"(?P<message>.+?)\s*$"
)

_LEVEL_ALIASES = {"WARNING": "WARN", "FATAL": "CRITICAL"}


def format_line(ts: datetime, machine_id: str, level: str, message: str, code: str | None = None) -> str:
    stamp = ts.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    code_part = f"[{code}] " if code else ""
    return f"{stamp} {machine_id} {level} {code_part}{message}"


def parse_line(line: str) -> dict | None:
    """Split a raw line into fields. Returns None for lines that don't match."""
    m = LINE_RE.match(line.strip())
    if not m:
        return None
    ts_text = m.group("ts").rstrip("Z")
    ts = datetime.fromisoformat(ts_text).replace(tzinfo=timezone.utc)
    level = m.group("level")
    return {
        "ts": ts,
        "machine_id": m.group("machine_id"),
        "level": _LEVEL_ALIASES.get(level, level),
        "code": m.group("code"),
        "message": m.group("message"),
        "raw": line.strip(),
    }
