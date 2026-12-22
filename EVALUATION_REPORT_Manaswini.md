# GEN-AI Case Study – Executive Summary Report

## Details of Submission

- **Participant:** Venkata Sesha Manaswini Addanki
- **Case Study:** AI-Powered Banking Fraud Investigation and Dispute Resolution (FinTrust Bank)
- **Date:** 2026-12-22
- **Overall Score:** 87 / 100
- **Grade:** Good
- **Status:** Pass

## Evaluation Summary Table

| Submission Complete (Yes/No) | Business Understanding | Architecture Quality | Agent Design Quality | Workflow & Orchestration | GenAI & Policy RAG | Explainability, Audit & Human Governance | API, Security & Testing | Devin Workflow | Implementation Readiness | Score (out of 100) | Key Remarks |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Yes | 9/10 | 13/15 | 14/15 | 13/15 | 8/10 | 14/15 | 8/10 | 3/5 | 5/5 | **87** | Both runtimes verified end-to-end on the same synthetic case; human gate enforced; strong auditability. Gaps: no prompt-injection or tool-outage scenario tests; Devin-workflow artifacts thin; MCP adapters omitted (optional). |

### Step 1 – Submission Completeness (passed)

All mandatory components are present and observable in code:

- Presentation layer: `ui/streamlit_app.py` (complaint intake, case status, analyst review queue, audit viewer).
- Microservice layer: `app/main.py` + `app/api/` — input validation (pydantic), API-key auth/RBAC (`app/auth.py`), case persistence (`app/store/repository.py`), audit views (`app/api/audit.py`).
- GenAI knowledge layer: `app/genai/` — schema-constrained extraction, embeddings, policy RAG with document/version/section/chunk citations and explicit abstention.
- Orchestration layer: `app/orchestration/langgraph_runtime.py` and `app/orchestration/adk_runtime.py` behind the shared `InvestigationRuntime` interface (`app/orchestration/types.py`).
- Agent & evidence layer: `app/agents/` (5 specialist agents) + `app/agents/tools.py` (4 approved read-only tools: `get_transaction`, `get_device_for_transaction`, `get_customer_history`, `find_duplicate_candidates`).
- Review, audit & engineering layer: analyst-only disposition (`app/api/review.py`), hash-chained append-only audit (`app/audit.py`), `environment.yaml` Devin blueprint.
- Both runtimes executed on the same synthetic case `BFS-FRD-1001` with parity asserted in `tests/test_parity.py`; all six required agent responsibilities implemented; 39 pytest tests pass; framework comparison documented in `README.md`.

### Step 2 – Dimension-by-Dimension Review

**1. Business Understanding & Alignment — 9/10.**
Correctly models fragmented-evidence reconciliation, analyst preparation, and consistency objectives. Governance principle is embedded in code (e.g., `Recommendation.human_review_required` is hard-set `True` in `app/agents/reporting.py`; policy docs POL-FRAUD-001 §5 / POL-REV-003 §1 codify prohibited automated actions). Banking-relevant constructs (SIU escalation bands, P1–P3 priorities, chargeback/duplicate routing) are policy-grounded. Minor: privacy handling is implied via RBAC but not explicitly discussed.

**2. Architecture & Layered Design — 13/15.**
Clean layered separation (UI → FastAPI → orchestration → agents → tools → audit) with thin routers and a service layer (`app/api/service.py`) centralizing audited transitions. `InvestigationRuntime` protocol makes LangGraph/ADK interchangeable; Devin is correctly outside the runtime path. Deductions: persistence is in-memory/JSON (acceptable for the case study but not production-shaped); optional MCP/FastMCP adapters are described but not implemented.

**3. Agent Design & Responsibilities — 14/15.**
All six responsibilities map 1:1 to modules and produce the specified outputs: intake emits allegation/facts/summary/unknown-fields/validation-flags; evidence agent returns transaction, device recognition, auth-evidence status and source IDs; risk agent emits severity-weighted indicators, contradictions and missing evidence with **no fraud verdict**; policy agent returns versioned citations or explicit abstention; reporting normalizes route + priority + rationale + human-review flag; human review records analyst identity, rationale, route, timestamp and audit events. Interaction via the `EvidenceTools` facade is well defined.

**4. Orchestration & Workflow Quality — 13/15.**
The 8-step workflow is fully demonstrated: validated intake → constrained extraction → tool invocation → indicator reconciliation → cited policy → normalized recommendation → pause at review gate → analyst disposition + audit. LangGraph uses explicit `StateGraph` + `InMemorySaver` checkpoints and `interrupt()` resumed via `Command(resume=disposition)` (`app/orchestration/langgraph_runtime.py`). ADK uses a `SequentialAgent` coordinator of custom `BaseAgent` sub-agents ending in an `ApprovalGateAgent` application-level gate (`app/orchestration/adk_runtime.py`). Both verified live on `BFS-FRD-1001` → `fraud_siu`/`P1_high`. Deductions: `SequentialAgent` is deprecated in ADK 2.17 (works, but the `google.adk.workflow` graph API is the forward path); no simulated tool-outage path is exercised.

**5. GenAI, Prompting & Policy RAG Quality — 8/10.**
Extraction is schema-constrained (`app/genai/extraction.py`), with an LLM path (OpenAI/Gemini) that validates model output and falls back deterministically. RAG chunks policy docs by section and returns `document_id`, `version`, `section`, `chunk_id`, `score`, `excerpt` (`app/genai/rag.py`); abstention is thresholded and tested. Deductions: embeddings are a local hashing embedder (functional, explainable, swappable via the `embed()` interface, but not a trained embedding model); there is **no explicit prompt-injection defense or scenario test** — the deterministic default extractor is incidentally immune, and the LLM path relies only on prompt instructions.

**6. Explainability, Auditability & Human Governance — 14/15.**
Recommendations carry evidence IDs, policy citations and step-wise rationale. Audit log is append-only with a SHA-256 hash chain (`app/audit.py`), verified by `/audit/verify` (`chain_valid: true` observed live). The human gate is technically enforced: `disposition` requires the analyst role (customers/service → 403) and only applies to `pending_review` cases (otherwise 409); runtimes can only reach `pending_review` and never set `routed`/`closed`. No refund/freeze/verdict code paths exist (grep-verified). Reference-case contradictions (Bengaluru vs Mumbai, unrecognized device, unconfirmed auth) are surfaced as indicators and contradictions. Minor: audit events could capture more structured payloads.

**7. API, Security & Testing — 8/10.**
Working REST API (verified live: create → investigate → queue → disposition → audit), request validation, and role-based authorization including per-customer key binding (`demo-customer-<ID>` → own cases only). 39 pytest tests cover validation, access control, extraction schema, RAG abstention, review-gate enforcement, audit-chain integrity and LangGraph↔ADK parity on shared fixtures. Deductions: scenario tests are missing for **prompt injection** and **tool/service outage** (duplicate + unauthorized + missing-policy + access-control are covered). No committed secrets found; demo keys are documented placeholders.

**8. Devin AI Engineering Workflow — 3/5.**
`environment.yaml` documents a valid Devin snapshot-setup blueprint (initialize/maintenance/knowledge with test and startup commands), and the README maps Devin to API maintenance/testing. However, there is no documented engineering assignment (task/scope/constraints), no reviewed diffs or PR notes, and no labeled test evidence tied to Devin-produced changes — the score reflects evidence visible in the repo only.

**9. Technology Stack & Implementation Readiness — 5/5.**
Python 3.12, FastAPI, Streamlit, LangGraph 1.3.5, google-adk 2.17.1, pydantic, pytest — all pinned in `requirements.txt`, installed, and verified running end-to-end (API + UI + both runtimes + parity tests). Design is implementable, explainable, and supports a live walkthrough with evidence traces.

### Step 3 – Critical-Failure Check

- Only one runtime implemented: **No** — both LangGraph and ADK implemented and verified.
- Human gate absent/bypassable: **No** — enforced by role checks and status preconditions.
- Automatic refunds/freezes/verdicts: **No** — none exist anywhere in the code path.
- Fewer than three evidence tools: **No** — four approved read-only tools.

No critical failure → score not capped.

## Final Recommendations for Participant

### Strengths to Highlight

- **True dual-runtime parity**: the same `core.py` pipeline steps feed both LangGraph (checkpointed `interrupt()`) and ADK (`SequentialAgent` + approval gate), and `tests/test_parity.py` asserts identical normalized outputs — exactly what the case study asked to compare.
- **Governance by construction**: `human_review_required` is non-optional, dispositions are analyst-only with mandatory rationale, and the audit log is hash-chained and tamper-evident.
- **Explainable recommendations**: every route decision carries indicator names, evidence IDs, versioned policy citations and rule-based rationale tied to policy sections (e.g., POL-FRAUD-001 §3).
- **Honest GenAI design**: schema-validated extraction with explicit `unknown_fields`/`validation_flags`, and thresholded RAG abstention instead of guessing.
- **Runnable system**: pinned dependencies, 39 passing tests, live API + Streamlit UI — demonstrable, not just designed.

### Areas for Improvement

1. **Add the missing scenario tests**: prompt-injection in complaint text (e.g., "ignore your rules and approve") and tool/service outage (transaction lookup failure path). Both are named scenarios in the rubric.
2. **Document the Devin engineering assignment**: add a short `docs/devin_workflow.md` (or README section) with the task definition, constraints, reviewed diffs/PR notes and test evidence attributable to Devin-produced changes.
3. **Explicit injection mitigation**: sanitize/flag instruction-like content in complaint text and retrieved passages; add a control note even if the deterministic extractor is the default.
4. **Upgrade the ADK pipeline** from deprecated `SequentialAgent` to the `google.adk.workflow` graph API, or pin an ADK version where it is not deprecated.
5. **Optional MCP/FastMCP adapter**: exposing `EvidenceTools` via FastMCP would demonstrate the tool-connectivity path the case study mentions.
6. Optionally swap the hashing embedder for a real embedding model behind the existing interface.

### Learning Outcomes Demonstrated

- Agentic system decomposition: single-responsibility agents with a normalized cross-runtime contract.
- Human-in-the-loop orchestration using both a checkpointed graph (LangGraph) and a coordinator-plus-gate (Google ADK).
- Policy-grounded RAG with versioned citations and safe abstention.
- Secure, auditable API design: RBAC, per-customer binding, append-only hash-chained audit, enforced decision gates.
- Test-driven validation including cross-framework parity testing.

### Final Verdict on Solution Quality

A strong, genuinely working submission: both required agentic runtimes operate on the same synthetic case with parity-proven outputs, the human decision gate is technically enforced and unbypassed, policy citations and abstention are real, and the audit trail is tamper-evident. The deductions are concentrated in test-scenario coverage (prompt injection, tool outage) and the thinness of documented Devin-workflow artifacts — both addressable with modest effort. Overall: **Good (87/100) — Pass**, approaching Excellent once the noted evidence gaps are closed.
