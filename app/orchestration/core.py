"""Runtime-agnostic pipeline steps shared by LangGraph and ADK.

Each step mutates a `PipelineContext`. Keeping the logic here guarantees the
two orchestration runtimes produce identical normalized reports, which the
parity tests assert.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.agents import evidence as evidence_agent
from app.agents import intake as intake_agent
from app.agents import policy as policy_agent
from app.agents import reporting as reporting_agent
from app.agents import risk as risk_agent
from app.agents.tools import EvidenceTools
from app.genai.extraction import ComplaintExtractor
from app.genai.rag import PolicyRetriever
from app.models.domain import (
    AgentReport,
    Case,
    ComplaintExtraction,
    CustomerHistory,
    DeviceEvidence,
    EvidenceRef,
    PolicyPassage,
    Recommendation,
    RiskAssessment,
    TransactionEvidence,
)


@dataclass
class PipelineContext:
    case: Case
    runtime: str
    extractor: ComplaintExtractor | None = None
    retriever: PolicyRetriever | None = None
    tools: EvidenceTools = field(default_factory=EvidenceTools)

    extraction: ComplaintExtraction | None = None
    txn: TransactionEvidence | None = None
    device: DeviceEvidence | None = None
    history: CustomerHistory | None = None
    evidence_refs: list[EvidenceRef] = field(default_factory=list)
    risk: RiskAssessment | None = None
    policy: PolicyPassage | None = None
    recommendation: Recommendation | None = None
    completed_agents: list[str] = field(default_factory=list)


def step_intake(ctx: PipelineContext) -> None:
    ctx.extraction = intake_agent.run(ctx.case, ctx.extractor, ctx.tools)
    ctx.completed_agents.append("complaint_intake")


def step_evidence(ctx: PipelineContext) -> None:
    ctx.txn, ctx.device, ctx.evidence_refs = evidence_agent.run(
        ctx.case, ctx.tools
    )
    ctx.completed_agents.append("transaction_device_evidence")


def step_risk(ctx: PipelineContext) -> None:
    ctx.history = ctx.tools.get_customer_history(ctx.case.customer_id)
    ctx.risk = risk_agent.run(
        ctx.case, ctx.extraction, ctx.txn, ctx.device, ctx.history, ctx.tools
    )
    ctx.completed_agents.append("risk_indicator_history")


def step_policy(ctx: PipelineContext) -> None:
    ctx.policy = policy_agent.run(ctx.extraction, ctx.risk, ctx.retriever)
    ctx.completed_agents.append("policy_retrieval")


def step_report(ctx: PipelineContext) -> None:
    ctx.recommendation = reporting_agent.run(
        ctx.extraction, ctx.risk, ctx.policy, ctx.evidence_refs
    )
    ctx.completed_agents.append("reporting_recommendation")


def build_report(ctx: PipelineContext) -> AgentReport:
    missing = list(ctx.risk.missing_evidence) if ctx.risk else []
    return AgentReport(
        case_id=ctx.case.case_id,
        runtime=ctx.runtime,
        extraction=ctx.extraction,
        transaction=ctx.txn,
        device=ctx.device,
        history=ctx.history,
        risk=ctx.risk,
        policy=ctx.policy,
        recommendation=ctx.recommendation,
        missing_evidence=missing,
        completed_agents=list(ctx.completed_agents),
    )
