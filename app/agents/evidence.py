"""Agent 2 - Transaction and Device Evidence.

Output: transaction details, device recognition, authentication evidence
status and source IDs. Read-only.
"""

from __future__ import annotations

from app.agents.tools import EvidenceTools
from app.models.domain import (
    Case,
    DeviceEvidence,
    EvidenceRef,
    TransactionEvidence,
)


def run(case: Case,
        tools: EvidenceTools | None = None) -> tuple[
            TransactionEvidence | None, DeviceEvidence | None, list[EvidenceRef]]:
    tools = tools or EvidenceTools()
    refs: list[EvidenceRef] = []

    txn = tools.get_transaction(case.transaction_id)
    if txn:
        refs.append(EvidenceRef(
            evidence_id=f"TXN:{txn.transaction_id}",
            source="transaction_service",
            detail=f"{txn.amount:g} {txn.currency} via {txn.channel} at "
                   f"{txn.merchant_or_beneficiary} ({txn.status.value})",
        ))
    else:
        refs.append(EvidenceRef(
            evidence_id=f"TXN:{case.transaction_id}",
            source="transaction_service",
            detail="Transaction record not found",
        ))

    device = tools.get_device_for_transaction(txn) if txn else None
    if device:
        refs.append(EvidenceRef(
            evidence_id=f"DEV:{device.device_id}",
            source="device_signal_service",
            detail=f"recognized={device.recognized} "
                   f"auth_evidence={device.auth_evidence_status.value}",
        ))

    return txn, device, refs
