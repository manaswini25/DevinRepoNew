"""Read-only evidence service endpoints (transaction, device, history)."""

from fastapi import APIRouter, Depends, HTTPException, status

from app.agents.tools import EvidenceTools
from app.auth import Principal, require_role
from app.models.domain import CustomerHistory, DeviceEvidence, TransactionEvidence

router = APIRouter(prefix="/evidence", tags=["evidence"])

_tools = EvidenceTools()


@router.get("/transactions/{txn_id}", response_model=TransactionEvidence)
def get_transaction(txn_id: str,
                    _: Principal = Depends(require_role("analyst", "service"))):
    txn = _tools.get_transaction(txn_id)
    if not txn:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Transaction not found")
    return txn


@router.get("/devices/{device_id}", response_model=DeviceEvidence)
def get_device(device_id: str,
               _: Principal = Depends(require_role("analyst", "service"))):
    device = _tools.get_device(device_id)
    if not device:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Device not found")
    return device


@router.get("/history/{customer_id}", response_model=CustomerHistory)
def get_history(customer_id: str,
                _: Principal = Depends(require_role("analyst", "service"))):
    history = _tools.get_customer_history(customer_id)
    if not history:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Customer not found")
    return history
