"""Test fixtures: fresh store/audit per test, FastAPI TestClient."""

import pytest
from fastapi.testclient import TestClient

from app.audit import AuditLog
from app.api.deps import get_audit, get_store
from app.main import create_app
from app.orchestration.factory import reset_runtimes
from app.store.repository import CaseStore

CUSTOMER = {"X-API-Key": "demo-customer-key"}
ANALYST = {"X-API-Key": "demo-analyst-key"}
SERVICE = {"X-API-Key": "demo-service-key"}

REFERENCE_CASE = {
    "case_id": "BFS-FRD-1001",
    "customer_id": "CUST-1024",
    "transaction_id": "TXN-98765",
    "allegation_type": "unauthorized",
    "complaint_text": (
        "I did not make a ₹45,000 online card payment. I was in Bengaluru "
        "at the time but the transaction was in Mumbai on an unrecognized "
        "device."),
}

DUPLICATE_CASE = {
    "case_id": "BFS-FRD-2002",
    "customer_id": "CUST-2048",      # not the demo customer -> use service-side create helper
    "transaction_id": "TXN-55210",
    "allegation_type": "duplicate",
    "complaint_text": "I was charged twice ₹3,200 at the same merchant.",
}


@pytest.fixture()
def store():
    return CaseStore()  # in-memory only


@pytest.fixture()
def audit():
    return AuditLog()


@pytest.fixture()
def client(store, audit):
    app = create_app()
    app.dependency_overrides[get_store] = lambda: store
    app.dependency_overrides[get_audit] = lambda: audit
    reset_runtimes()
    with TestClient(app) as c:
        yield c
    reset_runtimes()


@pytest.fixture()
def reference_case(store):
    return store.create(**{k: v for k, v in REFERENCE_CASE.items()})
