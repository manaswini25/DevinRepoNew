"""Case persistence: in-memory store with optional JSON snapshotting."""

from __future__ import annotations

import json
import threading
import uuid
from pathlib import Path

from app.models.domain import (
    AllegationType,
    Case,
    CaseStatus,
    utc_now,
)


class CaseStore:
    def __init__(self, path: str | None = None):
        self._cases: dict[str, Case] = {}
        self._lock = threading.Lock()
        self._path = Path(path) if path else None
        if self._path and self._path.exists():
            data = json.loads(self._path.read_text() or "{}")
            for cid, raw in data.items():
                self._cases[cid] = Case.model_validate(raw)

    def _flush(self) -> None:
        if not self._path:
            return
        self._path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._path.with_suffix(".tmp")
        tmp.write_text(
            json.dumps({k: json.loads(v.model_dump_json())
                        for k, v in self._cases.items()}, indent=2)
        )
        tmp.replace(self._path)

    def create(
        self,
        customer_id: str,
        transaction_id: str,
        complaint_text: str,
        allegation_type: AllegationType = AllegationType.UNKNOWN,
        case_id: str | None = None,
    ) -> Case:
        with self._lock:
            cid = case_id or f"BFS-FRD-{uuid.uuid4().hex[:6].upper()}"
            if cid in self._cases:
                raise ValueError(f"Case {cid} already exists")
            case = Case(
                case_id=cid,
                customer_id=customer_id,
                transaction_id=transaction_id,
                complaint_text=complaint_text,
                allegation_type=allegation_type,
            )
            self._cases[cid] = case
            self._flush()
            return case

    def get(self, case_id: str) -> Case | None:
        return self._cases.get(case_id)

    def save(self, case: Case) -> Case:
        with self._lock:
            case.updated_at = utc_now()
            self._cases[case.case_id] = case
            self._flush()
            return case

    def list(self, status: CaseStatus | None = None) -> list[Case]:
        cases = list(self._cases.values())
        if status:
            cases = [c for c in cases if c.status == status]
        return sorted(cases, key=lambda c: c.created_at)
