"""Agent 1 - Complaint Intake / GenAI assistant.

Output: allegation category, structured facts, summary, unknown fields and
input-validation flags.
"""

from __future__ import annotations

from app.agents.tools import EvidenceTools
from app.genai.extraction import ComplaintExtractor
from app.models.domain import AllegationType, Case, ComplaintExtraction


def run(case: Case,
        extractor: ComplaintExtractor | None = None,
        tools: EvidenceTools | None = None) -> ComplaintExtraction:
    extractor = extractor or ComplaintExtractor()
    ext = extractor.extract(case.complaint_text)

    # Explicit allegation in the request wins over text inference.
    if case.allegation_type != AllegationType.UNKNOWN:
        ext.allegation = case.allegation_type

    # Fill structured fields from the case record when the text omits them.
    tools = tools or EvidenceTools()
    txn = tools.get_transaction(case.transaction_id)
    if ext.amount is None and txn is not None:
        ext.amount = txn.amount
        ext.currency = txn.currency
    if ext.merchant_or_beneficiary is None and txn is not None:
        ext.merchant_or_beneficiary = txn.merchant_or_beneficiary
    if txn is None:
        ext.unknown_fields.append("transaction_record")
    return ext
