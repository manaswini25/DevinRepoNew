"""Human review queue and analyst disposition endpoints."""

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.deps import get_audit, get_store
from app.api.service import record_disposition
from app.audit import AuditLog
from app.auth import Principal, require_role
from app.models.api import (
    DispositionRequest,
    DispositionResponse,
    ReviewQueueItem,
)
from app.models.domain import CaseStatus, ReviewPriority
from app.store.repository import CaseStore

router = APIRouter(tags=["review"])

_PRIORITY_ORDER = {ReviewPriority.P1_HIGH: 0, ReviewPriority.P2_MEDIUM: 1,
                   ReviewPriority.P3_LOW: 2}


@router.get("/review/queue", response_model=list[ReviewQueueItem])
def review_queue(principal: Principal = Depends(require_role("analyst")),
                 store: CaseStore = Depends(get_store)):
    items = []
    for c in store.list(CaseStatus.PENDING_REVIEW):
        rec = c.report.recommendation
        items.append(ReviewQueueItem(
            case_id=c.case_id, customer_id=c.customer_id,
            transaction_id=c.transaction_id,
            review_priority=rec.review_priority,
            recommended_route=rec.recommended_route,
            created_at=c.created_at.isoformat(),
        ))
    items.sort(key=lambda i: _PRIORITY_ORDER[i.review_priority])
    return items


@router.post("/cases/{case_id}/disposition",
             response_model=DispositionResponse)
async def disposition(case_id: str, body: DispositionRequest,
                      principal: Principal = Depends(require_role("analyst")),
                      store: CaseStore = Depends(get_store),
                      audit: AuditLog = Depends(get_audit)):
    case = store.get(case_id)
    if not case:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Case not found")
    case = await record_disposition(
        case, principal, body.approved, body.rationale,
        body.final_route, store, audit)
    return DispositionResponse(
        case_id=case.case_id, status=case.status,
        analyst_id=case.disposition.analyst_id,
        approved=case.disposition.approved,
        final_route=case.disposition.final_route,
    )
