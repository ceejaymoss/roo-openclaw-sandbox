"""
Roo audit log

One JSON line per LLM call. Captures who/where/which-model/how-much so cost,
latency and routing accuracy can be tracked at thousands-of-users scale.

Designed to be cheap and crash-safe: a failure to write an audit record must
never break the user-facing request, so all writes are best-effort.

See ROO_UPGRADE_PLAN.md §5 for the harness rationale.
"""
from __future__ import annotations

import json
import logging
import os
import threading
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)

_DEFAULT_PATH = "data/roo_audit.jsonl"
_lock = threading.Lock()


@dataclass
class AuditEvent:
    """One LLM call. Field names are stable — downstream dashboards depend on them."""
    timestamp: float
    call_site: str
    tier: str
    model: str
    tokens_in: int
    tokens_out: int
    latency_ms: int
    message_id: Optional[str] = None
    user: Optional[str] = None
    channel: Optional[str] = None
    skill: Optional[str] = None
    decision_path: Optional[str] = None
    cost_cents: Optional[float] = None
    extra: Dict[str, Any] = field(default_factory=dict)


def _audit_path() -> Path:
    return Path(os.environ.get("ROO_AUDIT_LOG_PATH", _DEFAULT_PATH))


def record(event: AuditEvent) -> None:
    """Append one event as a JSON line. Best-effort — never raises."""
    try:
        path = _audit_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        line = json.dumps(asdict(event), separators=(",", ":"))
        with _lock:
            with path.open("a", encoding="utf-8") as f:
                f.write(line + "\n")
    except Exception:
        logger.exception("audit.record failed (suppressed)")


def now_ms() -> int:
    return int(time.time() * 1000)
