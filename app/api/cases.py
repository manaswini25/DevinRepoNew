"""Case intake and status endpoints."""

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.deps import get_audit, get_store
from app.audit import AuditLog
from app.auth import Principal, require_role
from app.models.api import CaseCreateRequest, CaseSummary
from app.models.domain import Case
from app.store.repository import CaseStore

router = APIRouter(prefix="/cases", tags=["cases"])


def _summary(c: Case) -> CaseSummary:
    rec = c.report.recommendation if c.report and c.report.recommendation else None
    return CaseSummary(
        case_id=c.case_id, customer_id=c.customer_id,
        transaction_id=c.transaction_id, allegation_type=c.allegation_type,
        status=c.status, runtime=c.runtime,
        review_priority=rec.review_priority if rec else None,
        recommended_route=rec.recommended_route if rec else None,
    )


@router.post("", response_model=CaseSummary, status_code=status.HTTP_201_CREATED)
def create_case(body: CaseCreateRequest,
                principal: Principal = Depends(require_role("customer")),
                store: CaseStore = Depends(get_store),
                audit: AuditLog = Depends(get_audit)):
    # Customers may only file cases for themselves.
    if body.customer_id != principal.customer_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN,
                            "Cannot file a case for another customer")
    try:
        case = store.create(
            customer_id=body.customer_id,
            transaction_id=body.transaction_id,
            complaint_text=body.complaint_text,
            allegation_type=body.allegation_type,
            case_id=body.case_id,
        )
    except ValueError as e:
        raise HTTPException(status.HTTP_409_CONFLICT, str(e))
    audit.record(case.case_id, principal.subject, "case_created",
                 {"transaction_id": case.transaction_id,
                  "allegation": case.allegation_type.value})
    return _summary(case)


@router.get("", response_model=list[CaseSummary])
def list_cases(status: str | None = None,
               principal: Principal = Depends(
                   require_role("analyst", "service")),
               store: CaseStore = Depends(get_store)):
    from app.models.domain import CaseStatus
    st = CaseStatus(status) if status else None
    return [_summary(c) for c in store.list(st)]


@router.get("/{case_id}", response_model=Case)
def get_case(case_id: str,
             principal: Principal = Depends(
                 require_role("customer", "analyst", "service")),
             store: CaseStore = Depends(get_store)):
    case = store.get(case_id)
    if not case:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Case not found")
    if principal.role == "customer" and case.customer_id != principal.customer_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Not your case")
    return case
