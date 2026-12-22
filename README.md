# FinTrust Bank — AI-Assisted Fraud Investigation & Dispute Resolution

An explainable, **human-governed** investigation system for card-payment and
digital-transfer disputes. GenAI organizes fragmented evidence, specialist
agents reconcile indicators against synthetic banking policy, and an
**authorized analyst always makes the consequential decision**.

> All case records, customers, transactions, devices and policies in this
> repository are **fictional synthetic training data**. The system never
> issues refunds, freezes accounts, or declares fraud — it recommends a
> *review route* with citations, then waits in a human-review queue.

## Architecture

```
Streamlit UI (ui/streamlit_app.py)
        │  X-API-Key (customer / analyst / service roles)
        ▼
FastAPI microservice (app/main.py, app/api/)
  ├─ /cases            complaint intake + status        (customer, analyst)
  ├─ /cases/{id}/investigate   run a runtime            (analyst, service)
  ├─ /review/queue + /cases/{id}/disposition            (analyst only)
  ├─ /evidence/*       read-only transaction/device/history services
  ├─ /policies/search  policy RAG with versioned citations
  └─ /cases/{id}/audit + /audit/verify   hash-chained audit trail
        │
        ▼
Orchestration layer  (app/orchestration/) — one interface, two runtimes:
  ├─ LangGraph  (app/orchestration/langgraph_runtime.py)
  │     StateGraph → 5 agent nodes → human_review node calls interrupt()
  │     (InMemorySaver checkpoint, resumed via Command(resume=disposition))
  └─ Google ADK (app/orchestration/adk_runtime.py)
        SequentialAgent coordinator → custom BaseAgent sub-agents →
        ApprovalGateAgent marks the session awaiting_analyst
        (application-level approval gate)
        │
        ▼
Agent + evidence layer (app/agents/, app/orchestration/core.py)
  intake → evidence → risk/history → policy RAG → reporting
        │
        ▼
GenAI knowledge layer (app/genai/)
  complaint extraction → constrained JSON schema (LLM or deterministic offline)
  hashing embeddings + policy index → citations or explicit abstention
```

### Agent responsibilities

| Agent | Output |
|---|---|
| `agents/intake.py` | Allegation category, structured facts, summary, unknown fields, validation flags |
| `agents/evidence.py` | Transaction details, device recognition, auth-evidence status, source IDs |
| `agents/risk.py` | Indicators (severity-weighted), contradictions, missing evidence — **never a verdict** |
| `agents/policy.py` | Policy passages with doc/version/section/chunk refs, or explicit abstention |
| `agents/reporting.py` | Normalized recommendation: route + priority + rationale + `human_review_required=true` |
| Human review (`api/review.py`) | Analyst identity, approve/reject + rationale, final routing, audit event |

## Workflow (per case)

1. Customer submits a complaint (`POST /cases`) — validated + persisted, `case_created` audited.
2. GenAI extracts complaint facts into `ComplaintExtraction` (unknowns are flagged, never guessed).
3. The selected runtime invokes read-only tools: transaction, device signal, customer history.
4. Risk agent scores severity-weighted indicators (geo mismatch, unrecognized device, missing auth evidence, amount anomaly, duplicates, prior disputes).
5. Policy agent retrieves versioned passages; abstains below confidence threshold.
6. Reporting agent maps indicators → recommended route + priority **with policy-grounded rationale**.
7. The runtime pauses: LangGraph `interrupt()` / ADK approval gate → case `pending_review`.
8. Analyst approves/rejects with rationale (`POST /cases/{id}/disposition`) → `routed`/`closed`, `disposition_recorded` audited.

### Reference case (synthetic)

`BFS-FRD-1001 / CUST-1024 / TXN-98765` — disputed ₹45,000 online card payment.
Customer in Bengaluru, transaction in Mumbai, unrecognized device, auth
evidence not confirmed → indicators `geo_mismatch`, `unrecognized_device`,
`auth_evidence_missing`, `amount_anomaly`, `high_amount` → route `fraud_siu`,
priority `P1_high` (POL-FRAUD-001 §3, POL-REV-003 §2).

## Quickstart

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt

# API  → http://localhost:8000  (Swagger UI at /docs)
.venv/bin/uvicorn app.main:app --port 8000

# UI   → http://localhost:8501
.venv/bin/streamlit run ui/streamlit_app.py --server.port 8501

# Tests (38 tests incl. LangGraph↔ADK parity)
.venv/bin/python -m pytest
```

### Demo API keys (`X-API-Key` header)

| Key | Role | Can do |
|---|---|---|
| `demo-customer-key` | customer (CUST-1024) | file complaints, view own case/audit |
| `demo-customer-<CUST-ID>` | customer (that id) | e.g. `demo-customer-CUST-2048` — file/view only own cases |
| `demo-analyst-key` | analyst (`analyst-01`) | review queue, dispositions, evidence, audit |
| `demo-service-key` | service | trigger investigations, evidence reads |

Every customer key is bound to its customer id: filing or viewing a case for
another customer returns 403.

### cURL walkthrough

```bash
# 1. File the reference dispute
curl -X POST localhost:8000/cases -H "X-API-Key: demo-customer-key" \
  -H "Content-Type: application/json" -d '{
    "case_id": "BFS-FRD-1001", "customer_id": "CUST-1024",
    "transaction_id": "TXN-98765", "allegation_type": "unauthorized",
    "complaint_text": "I did not make a ₹45,000 online card payment. I was in Bengaluru at the time but the transaction was in Mumbai on an unrecognized device."}'

# 2. Investigate with either runtime
curl -X POST localhost:8000/cases/BFS-FRD-1001/investigate \
  -H "X-API-Key: demo-service-key" -H "Content-Type: application/json" \
  -d '{"runtime": "adk"}'        # or "langgraph"

# 3. Analyst queue + disposition
curl localhost:8000/review/queue -H "X-API-Key: demo-analyst-key"
curl -X POST localhost:8000/cases/BFS-FRD-1001/disposition \
  -H "X-API-Key: demo-analyst-key" -H "Content-Type: application/json" \
  -d '{"approved": true, "rationale": "Indicators corroborated; send to SIU."}'

# 4. Audit trail + hash-chain verification
curl localhost:8000/cases/BFS-FRD-1001/audit -H "X-API-Key: demo-analyst-key"
curl localhost:8000/audit/verify -H "X-API-Key: demo-analyst-key"
```

## LangGraph vs Google ADK

Both runtimes implement `InvestigationRuntime` (`investigate()` → pause at
review gate, `complete_review()` → finalize after disposition) over the same
pipeline steps in `orchestration/core.py`, so `tests/test_parity.py` asserts
byte-for-byte agreement of the normalized recommendation.

| | LangGraph | Google ADK |
|---|---|---|
| Model | `StateGraph`, TypedDict state, one node per agent | `SequentialAgent` coordinator, `BaseAgent` sub-agents, session state |
| Pause | `interrupt()` + `InMemorySaver` checkpoint (thread = case id) | `ApprovalGateAgent` stamps session; app-level gate |
| Resume | `Command(resume=disposition)` on the same thread | disposition written to session state |

## GenAI configuration

- **Extraction** defaults to a deterministic offline extractor producing the
  same JSON schema an LLM would; set `LLM_PROVIDER=openai|gemini` (+ key,
  `LLM_MODEL`) in `.env` to use a real model — output is always validated
  against the schema, falling back to deterministic extraction on any error.
- **Embeddings/RAG** use a hashing embedder + cosine index over chunked
  policy docs (`app/policies/*.md`); swap `HashingEmbedder` for a hosted
  embedder via the same `embed()` interface.
- **MCP adapters**: `agents/tools.py` is the single read-only evidence
  facade; it can be exposed via FastMCP without changing agent code.

## Security & governance

- API-key auth + role checks on every endpoint; customers see only their own cases.
- Dispositions require the analyst role *and* a rationale; only
  `pending_review` cases can be dispositioned.
- Evidence services are read-only; agent tools expose no writes.
- Audit log is append-only with a SHA-256 hash chain (`audit.verify_chain()`).

## Repo layout

```
app/
  api/        FastAPI routers + service layer (thin routers, audited actions)
  agents/     5 specialist agents + read-only tools facade
  genai/      extraction (schema-constrained), embeddings, policy RAG
  models/     domain + API pydantic models (shared runtime contract)
  orchestration/  core pipeline, langgraph_runtime, adk_runtime, factory
  policies/   synthetic versioned policy documents (markdown)
  store/      synthetic evidence DB + case repository
  auth.py, audit.py, config.py, main.py
ui/streamlit_app.py      intake + status + analyst review UI
tests/                   api, extraction, rag, review-gate, parity tests
environment.yaml         Devin snapshot-setup blueprint
```

## Tests

`pytest` — 38 tests: API/auth, extraction schema behavior, RAG citations and
abstention, human-review gating (no auto-decisions), and LangGraph↔ADK parity
on shared fixtures.
