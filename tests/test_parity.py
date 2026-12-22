"""Parity: LangGraph and ADK produce the same normalized recommendation for
the same case fixtures.

Skipped automatically when a runtime's framework is not installed.
"""

import asyncio

import pytest

from app.orchestration.factory import available_runtimes, get_runtime
from app.store.repository import CaseStore
from tests.conftest import DUPLICATE_CASE, REFERENCE_CASE

RUNTIMES = available_runtimes()
pytestmark = pytest.mark.skipif(
    len(RUNTIMES) < 2, reason="both runtimes required for parity tests")


def _norm(report):
    """Fields that must agree across runtimes."""
    rec = report.recommendation
    return {
        "route": rec.recommended_route,
        "priority": rec.review_priority,
        "human_review": rec.human_review_required,
        "allegation": report.extraction.allegation,
        "indicators": sorted(i.name for i in report.risk.indicators),
        "score": report.risk.score,
        "evidence_ids": sorted(rec.evidence_ids),
        "policy_chunks": sorted(c.chunk_id for c in rec.policy_citations),
        "completed": sorted(report.completed_agents),
    }


def _investigate(runtime_name, payload):
    store = CaseStore()
    case = store.create(**payload)
    return asyncio.run(get_runtime(runtime_name).investigate(case))


@pytest.mark.parametrize("payload", [REFERENCE_CASE, DUPLICATE_CASE])
def test_runtime_parity(payload):
    reports = {name: _investigate(name, payload)
               for name in ("langgraph", "adk")}
    lg, adk = _norm(reports["langgraph"]), _norm(reports["adk"])
    assert lg == adk, f"Runtime divergence:\nlanggraph={lg}\nadk={adk}"


def test_reference_case_route_and_priority():
    """The synthetic reference case escalates to SIU at P1."""
    for runtime_name in ("langgraph", "adk"):
        report = _investigate(runtime_name, REFERENCE_CASE)
        rec = report.recommendation
        assert rec.recommended_route.value == "fraud_siu"
        assert rec.review_priority.value == "P1_high"
        assert rec.human_review_required
        assert "authentication_evidence" in report.missing_evidence
