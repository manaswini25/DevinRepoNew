"""Google ADK orchestration runtime.

A SequentialAgent coordinator whose sub-agents are custom BaseAgent
implementations wrapping the same pipeline steps as the LangGraph runtime.
The human-review requirement is enforced as an application-level approval
gate: the ApprovalGate agent runs last and marks the session as awaiting an
analyst decision; the API layer pauses the case until `complete_review()`
records the disposition into the session state.
"""

from __future__ import annotations

from typing import Any, AsyncGenerator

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
from app.orchestration.types import ADK, RuntimeUnavailable

try:
    from google.adk.agents import BaseAgent, SequentialAgent
    from google.adk.agents.invocation_context import InvocationContext
    from google.adk.events import Event, EventActions
    from google.adk.runners import Runner
    from google.adk.sessions import InMemorySessionService
    from google.genai import types as genai_types

    _ADK_AVAILABLE = True
except ImportError:  # pragma: no cover
    _ADK_AVAILABLE = False

    class BaseAgent:  # type: ignore[no-redef]
        pass


def _emit(ctx: "InvocationContext", delta: dict[str, Any]) -> "Event":
    return Event(author=ctx.agent.name,
                 actions=EventActions(state_delta=delta))


class _StepAgent(BaseAgent):
    """BaseAgent that runs one shared pipeline step against session state."""

    def _load_ctx(self, state: dict) -> core.PipelineContext:
        ctx = core.PipelineContext(
            case=Case.model_validate(state["case"]), runtime=ADK)
        if state.get("extraction"):
            ctx.extraction = ComplaintExtraction.model_validate(
                state["extraction"])
        if state.get("txn"):
            ctx.txn = TransactionEvidence.model_validate(state["txn"])
        if state.get("device"):
            ctx.device = DeviceEvidence.model_validate(state["device"])
        if state.get("risk"):
            ctx.risk = RiskAssessment.model_validate(state["risk"])
        if state.get("policy"):
            ctx.policy = PolicyPassage.model_validate(state["policy"])
        if state.get("evidence_refs"):
            ctx.evidence_refs = [EvidenceRef.model_validate(r)
                                 for r in state["evidence_refs"]]
        ctx.completed_agents = list(state.get("completed", []))
        return ctx

    async def _run_async_impl(
        self, ctx: "InvocationContext"
    ) -> AsyncGenerator["Event", None]:
        pctx = self._load_ctx(ctx.session.state)
        delta = self.execute(pctx)
        delta["completed"] = pctx.completed_agents
        yield _emit(ctx, delta)

    def execute(self, pctx: core.PipelineContext) -> dict[str, Any]:
        raise NotImplementedError


class IntakeAgent(_StepAgent):

    def execute(self, pctx: core.PipelineContext) -> dict[str, Any]:
        core.step_intake(pctx)
        return {"extraction": pctx.extraction.model_dump(mode="json")}


class EvidenceAgent(_StepAgent):

    def execute(self, pctx: core.PipelineContext) -> dict[str, Any]:
        core.step_evidence(pctx)
        return {
            "txn": pctx.txn.model_dump(mode="json") if pctx.txn else None,
            "device": pctx.device.model_dump(mode="json") if pctx.device else None,
            "evidence_refs": [r.model_dump(mode="json") for r in pctx.evidence_refs],
        }


class RiskAgent(_StepAgent):

    def execute(self, pctx: core.PipelineContext) -> dict[str, Any]:
        core.step_risk(pctx)
        return {
            "history": pctx.history.model_dump(mode="json") if pctx.history else None,
            "risk": pctx.risk.model_dump(mode="json"),
        }


class PolicyAgent(_StepAgent):

    def execute(self, pctx: core.PipelineContext) -> dict[str, Any]:
        core.step_policy(pctx)
        return {"policy": pctx.policy.model_dump(mode="json")}


class ReportAgent(_StepAgent):

    def execute(self, pctx: core.PipelineContext) -> dict[str, Any]:
        core.step_report(pctx)
        return {"recommendation": pctx.recommendation.model_dump(mode="json")}


class ApprovalGateAgent(_StepAgent):
    """Application-level human-review gate.

    Does not decide anything - it stamps the session so the case moves to
    PENDING_REVIEW and waits for an analyst disposition."""


    def execute(self, pctx: core.PipelineContext) -> dict[str, Any]:
        pctx.completed_agents.append("approval_gate")
        return {
            "approval_gate": {
                "status": "awaiting_analyst",
                "case_id": pctx.case.case_id,
                "human_review_required": True,
            }
        }


def _build_pipeline() -> "SequentialAgent":
    return SequentialAgent(
        name="fraud_investigation",
        description="Coordinator: intake -> evidence -> risk -> policy -> "
                    "report -> human approval gate",
        sub_agents=[
            IntakeAgent(name="complaint_intake"),
            EvidenceAgent(name="transaction_device_evidence"),
            RiskAgent(name="risk_indicator_history"),
            PolicyAgent(name="policy_retrieval"),
            ReportAgent(name="reporting_recommendation"),
            ApprovalGateAgent(name="approval_gate"),
        ],
    )


class AdkRuntime:
    name = ADK

    def __init__(self):
        if not _ADK_AVAILABLE:
            raise RuntimeUnavailable("google-adk is not installed")
        self._session_service = InMemorySessionService()
        self._app_name = "fintrust_fraud_investigation"
        self._runner = Runner(
            app_name=self._app_name,
            agent=_build_pipeline(),
            session_service=self._session_service,
        )

    async def investigate(self, case: Case) -> AgentReport:
        # Re-investigation of the same case reuses the session id; drop any
        # prior session so the pipeline starts fresh.
        existing = await self._session_service.get_session(
            app_name=self._app_name, user_id=case.customer_id,
            session_id=case.case_id)
        if existing is not None:
            await self._session_service.delete_session(
                app_name=self._app_name, user_id=case.customer_id,
                session_id=case.case_id)
        session = await self._session_service.create_session(
            app_name=self._app_name,
            user_id=case.customer_id,
            session_id=case.case_id,
            state={"case": case.model_dump(mode="json"), "completed": []},
        )
        msg = genai_types.Content(
            role="user",
            parts=[genai_types.Part(
                text=f"Investigate case {case.case_id}")],
        )
        async for _event in self._runner.run_async(
            user_id=case.customer_id, session_id=session.id, new_message=msg
        ):
            pass  # drain events; state_delta already merged into session

        state = (await self._session_service.get_session(
            app_name=self._app_name, user_id=case.customer_id,
            session_id=session.id)).state
        return self._to_report(case, state)

    @staticmethod
    def _to_report(case: Case, state: dict) -> AgentReport:
        risk = RiskAssessment.model_validate(state["risk"])
        return AgentReport(
            case_id=case.case_id,
            runtime=ADK,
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
            completed_agents=[a for a in state.get("completed", [])
                              if a != "approval_gate"],
        )

    async def complete_review(self, case: Case,
                              disposition: Disposition) -> None:
        """Record the analyst disposition into the ADK session (gate close)."""
        session = await self._session_service.get_session(
            app_name=self._app_name, user_id=case.customer_id,
            session_id=case.case_id)
        if session is not None:
            session.state["approval_gate"] = {
                "status": "decided",
                "case_id": case.case_id,
                "disposition": disposition.model_dump(mode="json"),
            }
