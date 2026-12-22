"""API request/response schemas."""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.models.domain import (
    AgentReport,
    AllegationType,
    CaseStatus,
    ReviewPriority,
    ReviewRoute,
)


class CaseCreateRequest(BaseModel):
    customer_id: str = Field(..., examples=["CUST-1024"])
    transaction_id: str = Field(..., examples=["TXN-98765"])
    complaint_text: str = Field(..., min_length=10)
    allegation_type: AllegationType = AllegationType.UNKNOWN
    case_id: str | None = None  # optional client-supplied reference id


class CaseSummary(BaseModel):
    case_id: str
    customer_id: str
    transaction_id: str
    allegation_type: AllegationType
    status: CaseStatus
    runtime: str | None = None
    review_priority: ReviewPriority | None = None
    recommended_route: ReviewRoute | None = None


class InvestigateRequest(BaseModel):
    runtime: str | None = None  # "langgraph" | "adk"; defaults to settings


class InvestigateResponse(BaseModel):
    case_id: str
    status: CaseStatus
    report: AgentReport


class ReviewQueueItem(BaseModel):
    case_id: str
    customer_id: str
    transaction_id: str
    review_priority: ReviewPriority
    recommended_route: ReviewRoute
    created_at: str


class DispositionRequest(BaseModel):
    """Analyst decision. Approving routes the case; rejecting closes it.
    `final_route` may override the recommended route when approving."""

    approved: bool
    rationale: str = Field(..., min_length=5)
    final_route: ReviewRoute | None = None


class DispositionResponse(BaseModel):
    case_id: str
    status: CaseStatus
    analyst_id: str
    approved: bool
    final_route: ReviewRoute | None
