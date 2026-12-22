"""Case API: intake validation, auth, and authorization."""

from tests.conftest import ANALYST, CUSTOMER, REFERENCE_CASE, SERVICE


def test_create_case_and_get(client):
    resp = client.post("/cases", json=REFERENCE_CASE, headers=CUSTOMER)
    assert resp.status_code == 201
    body = resp.json()
    assert body["case_id"] == "BFS-FRD-1001"
    assert body["status"] == "intake"

    got = client.get("/cases/BFS-FRD-1001", headers=CUSTOMER)
    assert got.status_code == 200
    assert got.json()["transaction_id"] == "TXN-98765"


def test_create_requires_auth(client):
    assert client.post("/cases", json=REFERENCE_CASE).status_code == 401


def test_analyst_cannot_file_cases(client):
    resp = client.post("/cases", json=REFERENCE_CASE, headers=ANALYST)
    assert resp.status_code == 403


def test_customer_cannot_file_for_someone_else(client):
    bad = {**REFERENCE_CASE, "customer_id": "CUST-9999"}
    assert client.post("/cases", json=bad, headers=CUSTOMER).status_code == 403


def test_per_customer_keys(client):
    """demo-customer-<ID> keys are bound to that customer only."""
    other = {"X-API-Key": "demo-customer-CUST-2048"}
    payload = {**REFERENCE_CASE, "case_id": "BFS-FRD-2048",
               "customer_id": "CUST-2048"}
    resp = client.post("/cases", json=payload, headers=other)
    assert resp.status_code == 201
    # Can view own case
    assert client.get("/cases/BFS-FRD-2048", headers=other).status_code == 200
    # Cannot file or view as another customer
    bad = {**payload, "case_id": "BFS-FRD-2049", "customer_id": "CUST-1024"}
    assert client.post("/cases", json=bad, headers=other).status_code == 403
    client.post("/cases", json=REFERENCE_CASE, headers=CUSTOMER)
    assert client.get("/cases/BFS-FRD-1001", headers=other).status_code == 403


def test_duplicate_case_id_conflict(client):
    client.post("/cases", json=REFERENCE_CASE, headers=CUSTOMER)
    resp = client.post("/cases", json=REFERENCE_CASE, headers=CUSTOMER)
    assert resp.status_code == 409


def test_short_complaint_rejected(client):
    bad = {**REFERENCE_CASE, "complaint_text": "bad"}
    assert client.post("/cases", json=bad, headers=CUSTOMER).status_code == 422


def test_list_cases_requires_analyst(client):
    assert client.get("/cases", headers=CUSTOMER).status_code == 403
    client.post("/cases", json=REFERENCE_CASE, headers=CUSTOMER)
    resp = client.get("/cases", headers=ANALYST)
    assert resp.status_code == 200 and len(resp.json()) == 1


def test_evidence_endpoints_read_only(client):
    resp = client.get("/evidence/transactions/TXN-98765", headers=SERVICE)
    assert resp.status_code == 200
    assert resp.json()["transaction_location"] == "Mumbai"
    assert client.get("/evidence/transactions/TXN-98765",
                      headers=CUSTOMER).status_code == 403
    assert client.get("/evidence/transactions/NOPE",
                      headers=SERVICE).status_code == 404


def test_health_lists_runtimes(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert "langgraph" in resp.json()["runtimes"]
