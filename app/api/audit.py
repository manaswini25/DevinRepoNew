"""Audit trail endpoints."""

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.deps import get_audit, get_store
from app.audit import AuditLog
from app.auth import Principal, require_role
from app.models.domain import AuditEvent
from app.store.repository import CaseStore

router = APIRouter(tags=["audit"])


@router.get("/cases/{case_id}/audit", response_model=list[AuditEvent])
def case_audit(case_id: str,
               principal: Principal = Depends(
                   require_role("customer", "analyst", "service")),
               store: CaseStore = Depends(get_store),
               audit: AuditLog = Depends(get_audit)):
    case = store.get(case_id)
    if not case:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Case not found")
    if principal.role == "customer" and case.customer_id != principal.customer_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Not your case")
    return audit.for_case(case_id)


@router.get("/audit/verify")
def verify_chain(_: Principal = Depends(require_role("analyst")),
                 audit: AuditLog = Depends(get_audit)):
    return {"chain_valid": audit.verify_chain(),
            "events": len(audit._events)}
