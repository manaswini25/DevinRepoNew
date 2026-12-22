"""End-to-end investigation through the API for each runtime."""

import pytest

from app.orchestration.factory import available_runtimes
from tests.conftest import ANALYST, CUSTOMER, REFERENCE_CASE, SERVICE

RUNTIMES = available_runtimes()


@pytest.fixture(autouse=True)
def _case(client):
    client.post("/cases", json=REFERENCE_CASE, headers=CUSTOMER)


@pytest.mark.parametrize("runtime", RUNTIMES)
def test_investigation_reaches_pending_review(client, runtime):
    resp = client.post("/cases/BFS-FRD-1001/investigate",
                       json={"runtime": runtime}, headers=SERVICE)
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "pending_review"

    report = body["report"]
    assert report["runtime"] == runtime
    assert report["transaction"]["amount"] == 45000.0
    assert report["device"]["recognized"] is False
    assert report["device"]["auth_evidence_status"] == "not_confirmed"

    indicator_names = {i["name"] for i in report["risk"]["indicators"]}
    assert "geo_mismatch" in indicator_names
    assert "unrecognized_device" in indicator_names
    assert "auth_evidence_missing" in indicator_names

    rec = report["recommendation"]
    assert rec["recommended_route"] == "fraud_siu"
    assert rec["review_priority"] == "P1_high"
    assert rec["human_review_required"] is True
    assert rec["evidence_ids"]
    # Policy citations carry versioned references.
    assert all("chunk_id" in c and "version" in c
               for c in rec["policy_citations"])


@pytest.mark.parametrize("runtime", RUNTIMES)
def test_investigation_writes_audit_events(client, audit, runtime):
    client.post("/cases/BFS-FRD-1001/investigate",
                json={"runtime": runtime}, headers=SERVICE)
    actions = [e.action for e in audit.for_case("BFS-FRD-1001")]
    for expected in ("case_created", "complaint_extracted",
                     "evidence_collected", "risk_assessed",
                     "policy_retrieved", "recommendation_issued",
                     "review_gate_entered"):
        assert expected in actions
    assert audit.verify_chain()


@pytest.mark.parametrize("runtime", RUNTIMES)
def test_reinvestigate_pending_case_rejected(client, runtime):
    client.post("/cases/BFS-FRD-1001/investigate",
                json={"runtime": runtime}, headers=SERVICE)
    resp = client.post("/cases/BFS-FRD-1001/investigate",
                       json={"runtime": runtime}, headers=SERVICE)
    assert resp.status_code == 409


def test_customer_cannot_investigate(client):
    resp = client.post("/cases/BFS-FRD-1001/investigate",
                       json={}, headers=CUSTOMER)
    assert resp.status_code == 403


def test_unknown_runtime_rejected(client):
    resp = client.post("/cases/BFS-FRD-1001/investigate",
                       json={"runtime": "bogus"}, headers=SERVICE)
    assert resp.status_code == 400


def test_missing_case_404(client):
    resp = client.post("/cases/NOPE/investigate", json={}, headers=SERVICE)
    assert resp.status_code == 404
