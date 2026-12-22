"""LangGraph orchestration runtime.

Explicit StateGraph with one node per specialist agent and a final
human-review node that calls `interrupt()`, checkpointed via InMemorySaver
under the case's thread_id. The graph pauses before any consequential step;
`complete_review()` resumes it with the analyst disposition.
"""

from __future__ import annotations

import asyncio
import operator
from typing import Annotated, Any, TypedDict

from app.models.domain import (
    AgentReport,
    Case,
    ComplaintExtraction,
    CustomerHistory,
    DeviceEvidence,
    Disposition,
    EvidenceRef,
    PolicyPassage,
    Recommendation,
    RiskAssessment,
    TransactionEvidence,
)
from app.orchestration import core
from app.orchestration.types import LANGGRAPH, RuntimeUnavailable


class _State(TypedDict, total=False):
    case: dict[str, Any]
    extraction: dict[str, Any] | None
    txn: dict[str, Any] | None
    device: dict[str, Any] | None
    history: dict[str, Any] | None
    evidence_refs: list[dict[str, Any]]
    risk: dict[str, Any] | None
    policy: dict[str, Any] | None
    recommendation: dict[str, Any] | None
    review_decision: dict[str, Any] | None
    completed: Annotated[list[str], operator.add]


def _ctx(case_dict: dict[str, Any]) -> core.PipelineContext:
    return core.PipelineContext(case=Case.model_validate(case_dict),
                                runtime=LANGGRAPH)


def _intake_node(state: _State) -> dict:
    ctx = _ctx(state["case"])
    core.step_intake(ctx)
    return {"extraction": ctx.extraction.model_dump(mode="json"),
            "completed": ctx.completed_agents}


def _evidence_node(state: _State) -> dict:
    ctx = _ctx(state["case"])
    core.step_evidence(ctx)
    return {
        "txn": ctx.txn.model_dump(mode="json") if ctx.txn else None,
        "device": ctx.device.model_dump(mode="json") if ctx.device else None,
        "evidence_refs": [r.model_dump(mode="json") for r in ctx.evidence_refs],
        "completed": ctx.completed_agents,
    }


def _risk_node(state: _State) -> dict:
    ctx = _ctx(state["case"])
    ctx.extraction = ComplaintExtraction.model_validate(state["extraction"])
    ctx.txn = (TransactionEvidence.model_validate(state["txn"])
               if state.get("txn") else None)
    ctx.device = (DeviceEvidence.model_validate(state["device"])
                  if state.get("device") else None)
    core.step_risk(ctx)
    return {
        "history": ctx.history.model_dump(mode="json") if ctx.history else None,
        "risk": ctx.risk.model_dump(mode="json"),
        "completed": ctx.completed_agents,
    }


def _policy_node(state: _State) -> dict:
    ctx = _ctx(state["case"])
    ctx.extraction = ComplaintExtraction.model_validate(state["extraction"])
    ctx.risk = RiskAssessment.model_validate(state["risk"])
    core.step_policy(ctx)
    return {"policy": ctx.policy.model_dump(mode="json"),
            "completed": ctx.completed_agents}


def _report_node(state: _State) -> dict:
    ctx = _ctx(state["case"])
    ctx.extraction = ComplaintExtraction.model_validate(state["extraction"])
    ctx.risk = RiskAssessment.model_validate(state["risk"])
    ctx.policy = PolicyPassage.model_validate(state["policy"])
    ctx.evidence_refs = [EvidenceRef.model_validate(r)
                         for r in state.get("evidence_refs", [])]
    core.step_report(ctx)
    return {"recommendation": ctx.recommendation.model_dump(mode="json"),
            "completed": ctx.completed_agents}


def _human_review_node(state: _State) -> dict:
    """Pause point: interrupts the graph until an analyst disposition is
    supplied via Command(resume=...)."""
    from langgraph.types import interrupt

    decision = interrupt({
        "type": "human_review_required",
        "case_id": state["case"]["case_id"],
        "recommended_route": state["recommendation"]["recommended_route"],
        "review_priority": state["recommendation"]["review_priority"],
    })
    return {"review_decision": decision}


class LangGraphRuntime:
    name = LANGGRAPH

    def __init__(self):
        try:
            from langgraph.checkpoint.memory import InMemorySaver
            from langgraph.graph import END, START, StateGraph
        except ImportError as e:  # pragma: no cover
            raise RuntimeUnavailable(f"langgraph not installed: {e}") from e

        self._end = END
        builder = StateGraph(_State)
        builder.add_node("intake", _intake_node)
        builder.add_node("evidence", _evidence_node)
        builder.add_node("risk", _risk_node)
        builder.add_node("policy", _policy_node)
        builder.add_node("report", _report_node)
        builder.add_node("human_review", _human_review_node)
        builder.add_edge(START, "intake")
        builder.add_edge("intake", "evidence")
        builder.add_edge("evidence", "risk")
        builder.add_edge("risk", "policy")
        builder.add_edge("policy", "report")
        builder.add_edge("report", "human_review")
        builder.add_edge("human_review", END)
        self._checkpointer = InMemorySaver()
        self._graph = builder.compile(checkpointer=self._checkpointer)

    @staticmethod
    def _config(case: Case) -> dict:
        return {"configurable": {"thread_id": case.case_id}}

    async def investigate(self, case: Case) -> AgentReport:
        config = self._config(case)
        result = await asyncio.to_thread(
            self._graph.invoke, {"case": case.model_dump(mode="json")}, config
        )
        return self._to_report(case, result)

    @staticmethod
    def _to_report(case: Case, state: dict) -> AgentReport:
        risk = RiskAssessment.model_validate(state["risk"])
        return AgentReport(
            case_id=case.case_id,
            runtime=LANGGRAPH,
            extraction=ComplaintExtraction.model_validate(state["extraction"]),
            transaction=(TransactionEvidence.model_validate(state["txn"])
                         if state.get("txn") else None),
            device=(DeviceEvidence.model_validate(state["device"])
                    if state.get("device") else None),
            history=(CustomerHistory.model_validate(state["history"])
                     if state.get("history") else None),
            risk=risk,
            policy=PolicyPassage.model_validate(state["policy"]),
            recommendation=Recommendation.model_validate(
                state["recommendation"]),
            missing_evidence=risk.missing_evidence,
            completed_agents=state.get("completed", []),
        )

    async def complete_review(self, case: Case, disposition: Disposition) -> None:
        """Resume the checkpointed graph; the interrupt returns the
        disposition and the graph completes."""
        from langgraph.types import Command

        config = self._config(case)
        await asyncio.to_thread(
            self._graph.invoke,
            Command(resume=disposition.model_dump(mode="json")),
            config,
        )
