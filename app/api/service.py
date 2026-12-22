"""Application service layer: coordinates store, runtimes and audit.

Keeps routers thin and guarantees every material action emits audit events
with identical semantics across both runtimes.
"""

from __future__ import annotations

from fastapi import HTTPException, status

from app.audit import AuditLog
from app.auth import Principal
from app.models.domain import (
    AgentReport,
    Case,
    CaseStatus,
    Disposition,
    ReviewRoute,
)
from app.orchestration.factory import get_runtime
from app.store.repository import CaseStore


def audit_investigation(audit: AuditLog, case: Case, report: AgentReport) -> None:
    """Emit one audit event per completed pipeline stage."""
    actor = f"runtime:{report.runtime}"
    if report.extraction:
        audit.record(case.case_id, actor, "complaint_extracted",
                     {"allegation": report.extraction.allegation.value,
                      "summary": report.extraction.summary,
                      "extractor": report.extraction.extractor})
    if report.transaction or report.device:
        audit.record(
            case.case_id, actor, "evidence_collected",
            {"transaction_found": report.transaction is not None,
             "device_recognized": report.device.recognized if report.device else None,
             "auth_evidence": (report.device.auth_evidence_status.value
                               if report.device else None)},
            evidence_ids=[r for r in report.recommendation.evidence_ids]
            if report.recommendation else [],
        )
    if report.risk:
        audit.record(case.case_id, actor, "risk_assessed",
                     {"score": report.risk.score,
                      "indicators": [i.name for i in report.risk.indicators],
                      "missing": report.risk.missing_evidence})
    if report.policy:
        audit.record(case.case_id, actor, "policy_retrieved",
                     {"abstained": report.policy.abstained,
                      "reason": report.policy.abstain_reason,
                      "citations": [c.chunk_id
                                    for c in report.policy.citations]})
    if report.recommendation:
        audit.record(
            case.case_id, actor, "recommendation_issued",
            {"route": report.recommendation.recommended_route.value,
             "priority": report.recommendation.review_priority.value,
             "rationale": report.recommendation.rationale},
            evidence_ids=report.recommendation.evidence_ids,
        )
    audit.record(case.case_id, actor, "review_gate_entered",
                 {"status": CaseStatus.PENDING_REVIEW.value})


async def run_investigation(case: Case, runtime_name: str | None,
                            store: CaseStore, audit: AuditLog) -> Case:
    if case.status == CaseStatus.PENDING_REVIEW and case.report:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "Case is already pending review")
    if case.status in (CaseStatus.ROUTED, CaseStatus.CLOSED):
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "Case already dispositioned")

    runtime = get_runtime(runtime_name)
    case.status = CaseStatus.INVESTIGATING
    case.runtime = runtime.name
    store.save(case)

    try:
        report = await runtime.investigate(case)
    except Exception:
        case.status = CaseStatus.INTAKE
        store.save(case)
        raise

    if report.recommendation:
        report.recommendation.human_review_required = True
    case.report = report
    case.status = CaseStatus.PENDING_REVIEW
    store.save(case)
    audit_investigation(audit, case, report)
    return case


async def record_disposition(case: Case, principal: Principal, approved: bool,
                             rationale: str, final_route: ReviewRoute | None,
                             store: CaseStore, audit: AuditLog) -> Case:
    """Analyst disposition - the only consequential transition in the system."""
    if case.status != CaseStatus.PENDING_REVIEW:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Case status is {case.status.value}; only pending_review cases "
            "can be dispositioned")

    route = final_route
    if approved and route is None and case.report and case.report.recommendation:
        route = case.report.recommendation.recommended_route

    disposition = Disposition(
        analyst_id=principal.analyst_id or principal.subject,
        approved=approved,
        final_route=route if approved else None,
        rationale=rationale,
    )
    case.disposition = disposition
    case.status = CaseStatus.ROUTED if approved else CaseStatus.CLOSED
    store.save(case)

    # Close out the paused workflow for whichever runtime investigated.
    if case.runtime:
        try:
            await get_runtime(case.runtime).complete_review(case, disposition)
        except Exception:
            pass  # disposition + audit are the source of truth

    audit.record(
        case.case_id, disposition.analyst_id, "disposition_recorded",
        {"approved": approved,
         "final_route": route.value if (approved and route) else None,
         "rationale": rationale},
        evidence_ids=(case.report.recommendation.evidence_ids
                      if case.report and case.report.recommendation else []),
    )
    return case
