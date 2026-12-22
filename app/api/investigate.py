"""Investigation trigger endpoint - runs a chosen runtime up to the
human-review gate."""

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.deps import get_audit, get_store
from app.api.service import run_investigation
from app.audit import AuditLog
from app.auth import Principal, require_role
from app.models.api import InvestigateRequest, InvestigateResponse
from app.orchestration.types import RuntimeUnavailable
from app.store.repository import CaseStore

router = APIRouter(tags=["investigation"])


@router.post("/cases/{case_id}/investigate",
             response_model=InvestigateResponse)
async def investigate(case_id: str,
                      body: InvestigateRequest | None = None,
                      principal: Principal = Depends(
                          require_role("analyst", "service")),
                      store: CaseStore = Depends(get_store),
                      audit: AuditLog = Depends(get_audit)):
    case = store.get(case_id)
    if not case:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Case not found")
    runtime_name = body.runtime if body else None
    try:
        case = await run_investigation(case, runtime_name, store, audit)
    except RuntimeUnavailable as e:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(e))
    except ValueError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))
    return InvestigateResponse(case_id=case.case_id, status=case.status,
                               report=case.report)
