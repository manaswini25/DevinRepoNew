"""Synthetic evidence database - fictional training data only.

Read-only services (transactions, device signals, customer history) are
simulated here. In production these would be calls to approved internal
read-only APIs or MCP-compatible adapters.
"""

from datetime import datetime, timezone

from app.models.domain import (
    AllegationType,
    AuthEvidenceStatus,
    CustomerHistory,
    DeviceEvidence,
    PriorDispute,
    TransactionEvidence,
    TransactionStatus,
)

T = lambda s: datetime.fromisoformat(s).replace(tzinfo=timezone.utc)


TRANSACTIONS: dict[str, TransactionEvidence] = {
    # Reference case BFS-FRD-1001: Rs 45,000 online card payment, txn in
    # Mumbai while customer reports being in Bengaluru, unrecognized device.
    "TXN-98765": TransactionEvidence(
        transaction_id="TXN-98765",
        customer_id="CUST-1024",
        amount=45000.00,
        currency="INR",
        channel="card_online",
        merchant_or_beneficiary="QuickGadgets Electronics",
        timestamp=T("2026-12-18T14:32:00"),
        status=TransactionStatus.POSTED,
        transaction_location="Mumbai",
        device_id="DEV-AX991",
    ),
    # Duplicate-payment fixture.
    "TXN-55210": TransactionEvidence(
        transaction_id="TXN-55210",
        customer_id="CUST-2048",
        amount=3200.00,
        currency="INR",
        channel="card_present",
        merchant_or_beneficiary="City Mart Grocers",
        timestamp=T("2026-12-19T09:05:00"),
        status=TransactionStatus.POSTED,
        transaction_location="Chennai",
        device_id="DEV-C2048",
    ),
    "TXN-55211": TransactionEvidence(
        transaction_id="TXN-55211",
        customer_id="CUST-2048",
        amount=3200.00,
        currency="INR",
        channel="card_present",
        merchant_or_beneficiary="City Mart Grocers",
        timestamp=T("2026-12-19T09:07:00"),
        status=TransactionStatus.POSTED,
        transaction_location="Chennai",
        device_id="DEV-C2048",
    ),
    # Low-risk transfer for contrast in parity/priority tests.
    "TXN-31007": TransactionEvidence(
        transaction_id="TXN-31007",
        customer_id="CUST-3300",
        amount=1500.00,
        currency="INR",
        channel="upi_transfer",
        merchant_or_beneficiary="R. Sharma",
        timestamp=T("2026-12-20T18:41:00"),
        status=TransactionStatus.POSTED,
        transaction_location="Hyderabad",
        device_id="DEV-H3300",
    ),
}


DEVICES: dict[str, DeviceEvidence] = {
    "DEV-AX991": DeviceEvidence(
        device_id="DEV-AX991",
        customer_id="CUST-1024",
        recognized=False,
        first_seen=T("2026-12-18T14:28:00"),
        auth_evidence_status=AuthEvidenceStatus.NOT_CONFIRMED,
        auth_method=None,
        last_login=T("2026-12-18T14:28:00"),
    ),
    "DEV-C2048": DeviceEvidence(
        device_id="DEV-C2048",
        customer_id="CUST-2048",
        recognized=True,
        first_seen=T("2024-03-11T10:00:00"),
        auth_evidence_status=AuthEvidenceStatus.NOT_REQUIRED,
        auth_method="pin",
        last_login=T("2026-12-19T08:50:00"),
    ),
    "DEV-H3300": DeviceEvidence(
        device_id="DEV-H3300",
        customer_id="CUST-3300",
        recognized=True,
        first_seen=T("2023-06-01T12:00:00"),
        auth_evidence_status=AuthEvidenceStatus.CONFIRMED,
        auth_method="otp",
        last_login=T("2026-12-20T18:30:00"),
    ),
}


HISTORY: dict[str, CustomerHistory] = {
    "CUST-1024": CustomerHistory(
        customer_id="CUST-1024",
        customer_since=T("2019-04-02T00:00:00"),
        typical_locations=["Bengaluru"],
        average_transaction_amount=8500.00,
        prior_disputes=[],
        verified_confirmations=["2026-12-18 customer reports in Bengaluru"],
    ),
    "CUST-2048": CustomerHistory(
        customer_id="CUST-2048",
        customer_since=T("2021-01-15T00:00:00"),
        typical_locations=["Chennai"],
        average_transaction_amount=2800.00,
        prior_disputes=[
            PriorDispute(
                dispute_id="DSP-8891",
                transaction_id="TXN-44120",
                allegation=AllegationType.DUPLICATE,
                outcome="resolved_duplicate_confirmed",
                filed_on=T("2025-11-02T00:00:00"),
            )
        ],
        verified_confirmations=[],
    ),
    "CUST-3300": CustomerHistory(
        customer_id="CUST-3300",
        customer_since=T("2022-08-20T00:00:00"),
        typical_locations=["Hyderabad"],
        average_transaction_amount=2200.00,
        prior_disputes=[],
        verified_confirmations=["2026-12-20 recipient known to customer"],
    ),
}


class EvidenceDB:
    """Read-only access to synthetic evidence services."""

    def get_transaction(self, transaction_id: str) -> TransactionEvidence | None:
        return TRANSACTIONS.get(transaction_id)

    def get_device(self, device_id: str) -> DeviceEvidence | None:
        return DEVICES.get(device_id)

    def get_history(self, customer_id: str) -> CustomerHistory | None:
        return HISTORY.get(customer_id)

    def find_duplicate_candidates(
        self, customer_id: str, exclude_txn: str
    ) -> list[TransactionEvidence]:
        return [
            t
            for t in TRANSACTIONS.values()
            if t.customer_id == customer_id and t.transaction_id != exclude_txn
        ]


EVIDENCE_DB = EvidenceDB()
