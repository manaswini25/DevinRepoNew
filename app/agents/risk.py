"""Agent 3 - Risk Indicator / Customer History.

Output: observed indicators, disputed history, contradictions and missing
evidence. Never emits a fraud verdict.
"""

from __future__ import annotations

from app.agents.tools import EvidenceTools
from app.models.domain import (
    AllegationType,
    AuthEvidenceStatus,
    Case,
    ComplaintExtraction,
    CustomerHistory,
    DeviceEvidence,
    RiskAssessment,
    RiskIndicator,
    TransactionEvidence,
)

_HIGH_AMOUNT_THRESHOLD = 25_000.0   # per POL-REV-003 priority band
_CARD_ONLINE_AUTH_THRESHOLD = 10_000.0


def _geo_mismatch(extraction: ComplaintExtraction,
                  txn: TransactionEvidence) -> bool:
    """Customer-reported location vs the transaction-associated location
    from evidence (the evidence location is authoritative)."""
    if not txn.transaction_location:
        return False
    reported = extraction.customer_reported_location
    return (bool(reported)
            and reported.lower() != txn.transaction_location.lower())


def run(case: Case,
        extraction: ComplaintExtraction,
        txn: TransactionEvidence | None,
        device: DeviceEvidence | None,
        history: CustomerHistory | None,
        tools: EvidenceTools | None = None) -> RiskAssessment:
    tools = tools or EvidenceTools()
    assessment = RiskAssessment()

    if txn is None:
        assessment.missing_evidence.append("transaction_record")
        assessment.score = 0
        return assessment

    # --- High-severity indicators --------------------------------------
    if _geo_mismatch(extraction, txn):
        reported = extraction.customer_reported_location
        assessment.indicators.append(RiskIndicator(
            name="geo_mismatch",
            severity="high",
            detail=(f"Customer-reported location '{reported}' differs from "
                    f"transaction-associated location "
                    f"'{txn.transaction_location}'"),
            evidence_id=f"TXN:{txn.transaction_id}",
        ))
        assessment.contradictions.append(
            f"Customer location ({reported}) vs transaction location "
            f"({txn.transaction_location})"
        )

    if device is not None and not device.recognized:
        assessment.indicators.append(RiskIndicator(
            name="unrecognized_device",
            severity="high",
            detail=f"Device {device.device_id} is not recognized for "
                   f"customer {device.customer_id}",
            evidence_id=f"DEV:{device.device_id}",
        ))
    elif device is None:
        assessment.missing_evidence.append("device_signal")

    if txn.channel == "card_online" and txn.amount >= _CARD_ONLINE_AUTH_THRESHOLD:
        if device is None or device.auth_evidence_status in (
            AuthEvidenceStatus.NOT_CONFIRMED, AuthEvidenceStatus.UNAVAILABLE
        ):
            assessment.indicators.append(RiskIndicator(
                name="auth_evidence_missing",
                severity="high",
                detail=("Card-online transaction above Rs 10,000 without "
                        "confirmed authentication evidence"),
                evidence_id=f"DEV:{device.device_id}" if device else None,
            ))
            assessment.missing_evidence.append("authentication_evidence")

    # --- Medium indicators ----------------------------------------------
    if history and history.average_transaction_amount:
        if txn.amount >= 3 * history.average_transaction_amount:
            assessment.indicators.append(RiskIndicator(
                name="amount_anomaly",
                severity="medium",
                detail=(f"Amount {txn.amount:g} is >3x customer's average "
                        f"({history.average_transaction_amount:g})"),
                evidence_id=f"HIST:{case.customer_id}",
            ))
    if txn.amount >= _HIGH_AMOUNT_THRESHOLD:
        assessment.indicators.append(RiskIndicator(
            name="high_amount",
            severity="medium",
            detail=f"Disputed amount {txn.amount:g} exceeds Rs 25,000",
            evidence_id=f"TXN:{txn.transaction_id}",
        ))

    # --- Duplicate detection --------------------------------------------
    if extraction.allegation == AllegationType.DUPLICATE:
        dupes = [
            t for t in tools.find_duplicate_candidates(
                case.customer_id, txn.transaction_id)
            if t.amount == txn.amount
            and t.merchant_or_beneficiary == txn.merchant_or_beneficiary
            and abs((t.timestamp - txn.timestamp).total_seconds()) <= 15 * 60
        ]
        if dupes:
            d = dupes[0]
            assessment.indicators.append(RiskIndicator(
                name="duplicate_candidate",
                severity="medium",
                detail=(f"Transaction {d.transaction_id} matches amount, "
                        f"merchant and 15-min window"),
                evidence_id=f"TXN:{d.transaction_id}",
            ))
        else:
            assessment.contradictions.append(
                "Duplicate claimed but no matching transaction found"
            )

    if history and history.prior_disputes:
        assessment.indicators.append(RiskIndicator(
            name="prior_dispute_history",
            severity="low",
            detail=f"{len(history.prior_disputes)} prior dispute(s) on file",
            evidence_id=f"HIST:{case.customer_id}",
        ))
    if history is None:
        assessment.missing_evidence.append("customer_history")

    # --- Score: weighted sum, used only for priority/routing suggestions --
    weights = {"high": 3.0, "medium": 1.5, "low": 0.5}
    assessment.score = sum(weights[i.severity] for i in assessment.indicators)
    return assessment
