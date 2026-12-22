"""Shared orchestration types.

Both runtimes implement `InvestigationRuntime`. `investigate()` runs the
agent pipeline and stops at the human-review gate; `complete_review()`
finalizes runtime state after the analyst disposition. Neither performs
consequential actions - that belongs only to the analyst-facing API.
"""

from __future__ import annotations

import asyncio
from typing import Protocol

from app.models.domain import AgentReport, Case, Disposition

LANGGRAPH = "langgraph"
ADK = "adk"


class RuntimeUnavailable(RuntimeError):
    pass


class InvestigationRuntime(Protocol):
    name: str

    async def investigate(self, case: Case) -> AgentReport:
        """Run the investigation pipeline and pause at the review gate.

        Returns the normalized report. The case moves to PENDING_REVIEW;
        no fraud decision is made here."""
        ...

    async def complete_review(self, case: Case, disposition: Disposition) -> None:
        """Record the analyst disposition into runtime state so the paused
        workflow finishes cleanly."""
        ...


def run_async(coro):
    """Run a coroutine to completion (for sync callers/tests)."""
    return asyncio.run(coro)
