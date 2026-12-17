"""Privacy-conscious JSONL audit records for agent execution events."""
from __future__ import annotations

import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional
from uuid import uuid4


_SENSITIVE_FRAGMENTS = (
    "password", "secret", "token", "api_key", "apikey", "authorization",
    "cookie", "credential", "access_key", "private_key",
)


def _redact(value: Any, depth: int = 0) -> Any:
    if depth > 6:
        return "[depth-limited]"
    if isinstance(value, dict):
        safe = {}
        for key, item in value.items():
            key_text = str(key)
            lowered = key_text.casefold()
            if any(fragment in lowered for fragment in _SENSITIVE_FRAGMENTS):
                safe[key_text] = "[REDACTED]"
            else:
                safe[key_text] = _redact(item, depth + 1)
        return safe
    if isinstance(value, (list, tuple)):
        return [_redact(item, depth + 1) for item in value[:50]]
    if isinstance(value, str):
        return value[:2000]
    if value is None or isinstance(value, (bool, int, float)):
        return value
    return str(value)[:500]


class AgentAuditLogger:
    """Append-only local JSONL logger; caller chooses a safe log location."""

    def __init__(self, path: Optional[str] = None):
        self.path = Path(path) if path else None
        self._lock = threading.Lock()

    def record(
        self,
        event: str,
        *,
        plan_id: Optional[str] = None,
        goal: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        if not isinstance(event, str) or not event.strip():
            raise ValueError("event must be a non-empty string")
        entry = {
            "event_id": str(uuid4()),
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "event": event.strip()[:100],
            "plan_id": str(plan_id)[:100] if plan_id else None,
            "goal": str(goal)[:1000] if goal else None,
            "details": _redact(details or {}),
        }
        if self.path is not None:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            line = json.dumps(entry, ensure_ascii=False, default=str) + "\n"
            with self._lock:
                with self.path.open("a", encoding="utf-8") as handle:
                    handle.write(line)
                    handle.flush()
                    os.fsync(handle.fileno())
        return entry


agent_audit_logger = AgentAuditLogger()
