"""Approved read-only tool APIs for investigation agents.

Every tool returns structured evidence with stable source identifiers. In
production these wrap internal read-only services; MCP/FastMCP adapters can
expose the same functions to agent runtimes without code changes.
"""

from __future__ import annotations

from app.models.domain import (
    CustomerHistory,
    DeviceEvidence,
    TransactionEvidence,
)
from app.store.fixtures import EVIDENCE_DB, EvidenceDB


class EvidenceTools:
    """Read-only evidence facade. No writes, ever."""

    def __init__(self, db: EvidenceDB = EVIDENCE_DB):
        self._db = db

    def get_transaction(self, transaction_id: str) -> TransactionEvidence | None:
        return self._db.get_transaction(transaction_id)

    def get_device_for_transaction(
        self, transaction: TransactionEvidence
    ) -> DeviceEvidence | None:
        if not transaction.device_id:
            return None
        return self._db.get_device(transaction.device_id)

    def get_customer_history(self, customer_id: str) -> CustomerHistory | None:
        return self._db.get_history(customer_id)

    def find_duplicate_candidates(
        self, customer_id: str, exclude_txn: str
    ) -> list[TransactionEvidence]:
        return self._db.find_duplicate_candidates(customer_id, exclude_txn)
