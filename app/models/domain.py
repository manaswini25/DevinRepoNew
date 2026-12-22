"""Domain models for fraud/dispute investigation.

These types define the normalized contract shared by both orchestration
runtimes (LangGraph and Google ADK), so parity tests can compare outputs.
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------


class AllegationType(str, Enum):
    UNAUTHORIZED = "unauthorized"
    DUPLICATE = "duplicate"
    SUSPICIOUS = "suspicious"
    UNKNOWN = "unknown"


class CaseStatus(str, Enum):
    INTAKE = "intake"
    INVESTIGATING = "investigating"
    PENDING_REVIEW = "pending_review"
    ROUTED = "routed"            # analyst approved a review route
    CLOSED = "closed"            # analyst rejected route / closed case


class TransactionStatus(str, Enum):
    POSTED = "posted"
    PENDING = "pending"
    DECLINED = "declined"
    REVERSED = "reversed"


class AuthEvidenceStatus(str, Enum):
    CONFIRMED = "confirmed"          # strong auth evidence present
    NOT_CONFIRMED = "not_confirmed"  # requested but not yet verified
    UNAVAILABLE = "unavailable"
    NOT_REQUIRED = "not_required"


class ReviewPriority(str, Enum):
    P1_HIGH = "P1_high"
    P2_MEDIUM = "P2_medium"
    P3_LOW = "P3_low"


class ReviewRoute(str, Enum):
    """Allowed destinations. None of these perform refunds/freezes; they are
    review queues owned by humans."""

    FRAUD_SIU = "fraud_siu"                    # special investigations unit
    CUSTOMER_VERIFICATION = "customer_verification"
    DISPUTE_OPERATIONS = "dispute_operations"  # chargeback/duplicate handling
    STANDARD_REVIEW = "standard_review"
    CLOSE_NO_ACTION = "close_no_action"


class ExtractionFlag(str, Enum):
    MISSING_TRANSACTION_ID = "missing_transaction_id"
    MISSING_AMOUNT = "missing_amount"
    MISSING_LOCATION = "missing_location"
    MISSING_ALLEGATION = "missing_allegation"
    AMBIGUOUS_TEXT = "ambiguous_text"


# ---------------------------------------------------------------------------
# Complaint intake / GenAI extraction
# ---------------------------------------------------------------------------


class ComplaintExtraction(BaseModel):
    """Structured output of the GenAI complaint extractor (schema-constrained)."""

    allegation: AllegationType = AllegationType.UNKNOWN
    summary: str = ""
    amount: float | None = None
    currency: str | None = None
    merchant_or_beneficiary: str | None = None
    customer_reported_location: str | None = None
    transaction_location_claimed: str | None = None
    occurred_on: str | None = None
    device_unrecognized: bool | None = None
    facts: list[str] = Field(default_factory=list)
    unknown_fields: list[str] = Field(default_factory=list)
    validation_flags: list[ExtractionFlag] = Field(default_factory=list)
    extractor: str = "offline-deterministic"


class EvidenceRef(BaseModel):
    """Pointer to a piece of evidence with its source identifier."""

    evidence_id: str
    source: str          # e.g. "transaction_service", "policy_rag"
    detail: str = ""


# ---------------------------------------------------------------------------
# Evidence records (read-only services)
# ---------------------------------------------------------------------------


class TransactionEvidence(BaseModel):
    transaction_id: str
    customer_id: str
    amount: float
    currency: str = "INR"
    channel: str
    merchant_or_beneficiary: str
    timestamp: datetime
    status: TransactionStatus
    transaction_location: str | None = None
    device_id: str | None = None


class DeviceEvidence(BaseModel):
    device_id: str
    customer_id: str
    recognized: bool
    first_seen: datetime | None = None
    auth_evidence_status: AuthEvidenceStatus = AuthEvidenceStatus.UNAVAILABLE
    auth_method: str | None = None
    last_login: datetime | None = None


class PriorDispute(BaseModel):
    dispute_id: str
    transaction_id: str
    allegation: AllegationType
    outcome: str
    filed_on: datetime


class CustomerHistory(BaseModel):
    customer_id: str
    customer_since: datetime | None = None
    typical_locations: list[str] = Field(default_factory=list)
    average_transaction_amount: float | None = None
    prior_disputes: list[PriorDispute] = Field(default_factory=list)
    verified_confirmations: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Agent outputs
# ---------------------------------------------------------------------------


class RiskIndicator(BaseModel):
    name: str
    severity: str  # "high" | "medium" | "low"
    detail: str
    evidence_id: str | None = None


class RiskAssessment(BaseModel):
    indicators: list[RiskIndicator] = Field(default_factory=list)
    contradictions: list[str] = Field(default_factory=list)
    missing_evidence: list[str] = Field(default_factory=list)
    score: float = 0.0


class PolicyCitation(BaseModel):
    document_id: str
    version: str
    section: str
    chunk_id: str
    score: float
    excerpt: str


class PolicyPassage(BaseModel):
    citations: list[PolicyCitation] = Field(default_factory=list)
    abstained: bool = False
    abstain_reason: str | None = None


class Recommendation(BaseModel):
    """Normalized recommendation produced by both runtimes.

    IMPORTANT: this is a review routing recommendation only - never a fraud
    verdict and never an automatic refund/freeze."""

    recommended_route: ReviewRoute
    review_priority: ReviewPriority
    rationale: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)
    policy_citations: list[PolicyCitation] = Field(default_factory=list)
    human_review_required: bool = True


class AgentReport(BaseModel):
    """Full normalized investigation output (runtime-agnostic)."""

    case_id: str
    runtime: str
    extraction: ComplaintExtraction | None = None
    transaction: TransactionEvidence | None = None
    device: DeviceEvidence | None = None
    history: CustomerHistory | None = None
    risk: RiskAssessment | None = None
    policy: PolicyPassage | None = None
    recommendation: Recommendation | None = None
    missing_evidence: list[str] = Field(default_factory=list)
    completed_agents: list[str] = Field(default_factory=list)


class Disposition(BaseModel):
    """Analyst decision on the recommended route. This is the only place a
    consequential action is recorded, and it always requires an analyst."""

    analyst_id: str
    approved: bool
    final_route: ReviewRoute | None = None
    rationale: str
    timestamp: datetime = Field(default_factory=utc_now)


class AuditEvent(BaseModel):
    event_id: str
    case_id: str
    actor: str              # customer id, analyst id, or agent/runtime name
    action: str
    payload: dict[str, Any] = Field(default_factory=dict)
    evidence_ids: list[str] = Field(default_factory=list)
    timestamp: datetime = Field(default_factory=utc_now)
    prev_hash: str = ""
    event_hash: str = ""


# ---------------------------------------------------------------------------
# Case record
# ---------------------------------------------------------------------------


class Case(BaseModel):
    case_id: str
    customer_id: str
    transaction_id: str
    complaint_text: str
    allegation_type: AllegationType = AllegationType.UNKNOWN
    status: CaseStatus = CaseStatus.INTAKE
    runtime: str | None = None              # which orchestrator investigated
    thread_id: str | None = None            # langgraph checkpoint thread
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)
    report: AgentReport | None = None
    disposition: Disposition | None = None
