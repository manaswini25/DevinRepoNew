"""Append-only, hash-chained audit log.

Each event carries the SHA-256 of the previous event plus its own content,
giving a tamper-evident trail without any mutable state. Events are kept
in memory and flushed to a JSONL file.
"""

from __future__ import annotations

import hashlib
import json
import threading
import uuid
from pathlib import Path

from app.models.domain import AuditEvent

_GENESIS = "GENESIS"


def _hash_event(event_id: str, case_id: str, actor: str, action: str,
                payload: str, timestamp: str, prev_hash: str) -> str:
    blob = "|".join([event_id, case_id, actor, action, payload, timestamp, prev_hash])
    return hashlib.sha256(blob.encode()).hexdigest()


class AuditLog:
    """Thread-safe append-only audit trail."""

    def __init__(self, path: str | None = None):
        self._events: list[AuditEvent] = []
        self._lock = threading.Lock()
        self._path = Path(path) if path else None
        if self._path and self._path.exists():
            for line in self._path.read_text().splitlines():
                if line.strip():
                    self._events.append(AuditEvent.model_validate_json(line))

    def record(
        self,
        case_id: str,
        actor: str,
        action: str,
        payload: dict | None = None,
        evidence_ids: list[str] | None = None,
    ) -> AuditEvent:
        with self._lock:
            prev_hash = self._events[-1].event_hash if self._events else _GENESIS
            event = AuditEvent(
                event_id=f"EVT-{uuid.uuid4().hex[:12]}",
                case_id=case_id,
                actor=actor,
                action=action,
                payload=payload or {},
                evidence_ids=evidence_ids or [],
                prev_hash=prev_hash,
            )
            event.event_hash = _hash_event(
                event.event_id, event.case_id, event.actor, event.action,
                json.dumps(event.payload, sort_keys=True, default=str),
                event.timestamp.isoformat(), prev_hash,
            )
            self._events.append(event)
            if self._path:
                self._path.parent.mkdir(parents=True, exist_ok=True)
                with self._path.open("a") as f:
                    f.write(event.model_dump_json() + "\n")
            return event

    def for_case(self, case_id: str) -> list[AuditEvent]:
        return [e for e in self._events if e.case_id == case_id]

    def verify_chain(self) -> bool:
        """Verify hash-chain integrity across the whole log."""
        prev = _GENESIS
        for e in self._events:
            expected = _hash_event(
                e.event_id, e.case_id, e.actor, e.action,
                json.dumps(e.payload, sort_keys=True, default=str),
                e.timestamp.isoformat(), e.prev_hash,
            )
            if e.prev_hash != prev or e.event_hash != expected:
                return False
            prev = e.event_hash
        return True
