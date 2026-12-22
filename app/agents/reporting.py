"""Agent 5 - Reporting and Recommendation.

Output: normalized case report, evidence-backed review priority, recommended
route and the human-review flag (always True). Explainable, rule-grounded
mapping from risk + policy to a *routing suggestion* - never a verdict.
"""

from __future__ import annotations

from app.models.domain import (
    AllegationType,
    ComplaintExtraction,
    EvidenceRef,
    PolicyPassage,
    Recommendation,
    ReviewPriority,
    ReviewRoute,
    RiskAssessment,
)

# Hard evidence gaps force verification routing (POL-REV-003 s4). Soft
# gaps like unconfirmed authentication evidence are themselves risk
# indicators (POL-FRAUD-001 s3) and do not block escalation.
_HARD_GAPS = {"transaction_record", "customer_history"}


def run(extraction: ComplaintExtraction,
        risk: RiskAssessment,
        policy: PolicyPassage,
        evidence_refs: list[EvidenceRef]) -> Recommendation:
    rationale: list[str] = []

    high = sum(1 for i in risk.indicators if i.severity == "high")
    medium = sum(1 for i in risk.indicators if i.severity == "medium")

    hard_missing = [m for m in risk.missing_evidence if m in _HARD_GAPS]
    soft_missing = [m for m in risk.missing_evidence if m not in _HARD_GAPS]

    # --- Route selection --------------------------------------------------
    if policy.abstained or hard_missing:
        route = ReviewRoute.CUSTOMER_VERIFICATION
        if policy.abstained:
            rationale.append(
                f"Policy retrieval abstained: {policy.abstain_reason}")
        for m in hard_missing:
            rationale.append(f"Missing required evidence: {m}")
        for m in soft_missing:
            rationale.append(f"Evidence gap noted: {m}")
    elif extraction.allegation == AllegationType.DUPLICATE:
        if any(i.name == "duplicate_candidate" for i in risk.indicators):
            route = ReviewRoute.DISPUTE_OPERATIONS
            rationale.append(
                "Verified duplicate candidate found within 15-minute window")
        else:
            route = ReviewRoute.STANDARD_REVIEW
            rationale.append(
                "Duplicate claimed but no matching transaction found")
    elif high >= 2:
        # POL-FRAUD-001 s3: two or more high-severity indicators -> SIU.
        route = ReviewRoute.FRAUD_SIU
        rationale.append(
            f"{high} high-severity indicators meet POL-FRAUD-001 s3 "
            "escalation criteria")
    elif high >= 1 or medium >= 1:
        route = ReviewRoute.CUSTOMER_VERIFICATION
        rationale.append(
            "Mixed indicators; verification recommended per POL-FRAUD-001 s4")
    else:
        route = ReviewRoute.STANDARD_REVIEW
        rationale.append("No high-severity indicators; standard review")

    # --- Priority (POL-REV-003 s2) ---------------------------------------
    amount_high = any(i.name == "high_amount" for i in risk.indicators)
    if high >= 2 or (amount_high and high >= 1):
        priority = ReviewPriority.P1_HIGH
    elif high >= 1 or medium >= 2:
        priority = ReviewPriority.P2_MEDIUM
    else:
        priority = ReviewPriority.P3_LOW
    rationale.append(f"Priority {priority.value} per POL-REV-003 s2")
    rationale.append(
        "Routing recommendation only; analyst disposition required "
        "(POL-REV-003 s1)")

    return Recommendation(
        recommended_route=route,
        review_priority=priority,
        rationale=rationale,
        evidence_ids=[r.evidence_id for r in evidence_refs],
        policy_citations=policy.citations,
        human_review_required=True,
    )
