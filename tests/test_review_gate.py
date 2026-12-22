"""Human-governance tests: no automatic consequential outcomes."""

from tests.conftest import ANALYST, CUSTOMER, REFERENCE_CASE, SERVICE


def _investigate(client, runtime="langgraph"):
    client.post("/cases", json=REFERENCE_CASE, headers=CUSTOMER)
    client.post("/cases/BFS-FRD-1001/investigate",
                json={"runtime": runtime}, headers=SERVICE)


def test_case_pauses_for_human_review(client):
    _investigate(client)
    case = client.get("/cases/BFS-FRD-1001", headers=ANALYST).json()
    assert case["status"] == "pending_review"
    # No disposition, no verdict: recommendation is routing only.
    assert case["disposition"] is None
    assert case["report"]["recommendation"]["human_review_required"] is True


def test_review_queue_lists_pending(client):
    _investigate(client)
    queue = client.get("/review/queue", headers=ANALYST).json()
    assert len(queue) == 1
    assert queue[0]["case_id"] == "BFS-FRD-1001"
    assert queue[0]["review_priority"] == "P1_high"
    # Customers cannot see the analyst queue.
    assert client.get("/review/queue", headers=CUSTOMER).status_code == 403


def test_disposition_approve_routes_case(client):
    _investigate(client)
    resp = client.post("/cases/BFS-FRD-1001/disposition",
                       json={"approved": True,
                             "rationale": "Indicators corroborated; send to SIU."},
                       headers=ANALYST)
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "routed"
    assert body["final_route"] == "fraud_siu"
    assert body["analyst_id"] == "analyst-01"


def test_disposition_reject_closes_case(client):
    _investigate(client)
    resp = client.post("/cases/BFS-FRD-1001/disposition",
                       json={"approved": False,
                             "rationale": "Customer confirmed the payment."},
                       headers=ANALYST)
    assert resp.status_code == 200
    assert resp.json()["status"] == "closed"


def test_disposition_requires_analyst(client):
    _investigate(client)
    assert client.post("/cases/BFS-FRD-1001/disposition",
                       json={"approved": True, "rationale": "x" * 10},
                       headers=CUSTOMER).status_code == 403
    assert client.post("/cases/BFS-FRD-1001/disposition",
                       json={"approved": True, "rationale": "x" * 10},
                       headers=SERVICE).status_code == 403


def test_disposition_requires_rationale(client):
    _investigate(client)
    resp = client.post("/cases/BFS-FRD-1001/disposition",
                       json={"approved": True, "rationale": "ok"},
                       headers=ANALYST)
    assert resp.status_code == 422


def test_disposition_only_when_pending(client):
    client.post("/cases", json=REFERENCE_CASE, headers=CUSTOMER)
    resp = client.post("/cases/BFS-FRD-1001/disposition",
                       json={"approved": True, "rationale": "too early"},
                       headers=ANALYST)
    assert resp.status_code == 409


def test_audit_trail_complete(client):
    _investigate(client)
    client.post("/cases/BFS-FRD-1001/disposition",
                json={"approved": True, "rationale": "Approved for SIU review."},
                headers=ANALYST)
    events = client.get("/cases/BFS-FRD-1001/audit",
                        headers=ANALYST).json()
    actions = [e["action"] for e in events]
    assert actions[0] == "case_created"
    assert actions[-1] == "disposition_recorded"
    assert all(e["prev_hash"] for e in events)
    assert client.get("/audit/verify", headers=ANALYST).json()["chain_valid"]
