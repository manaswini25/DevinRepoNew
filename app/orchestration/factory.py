"""Runtime factory: select LangGraph or ADK behind the same interface."""

from __future__ import annotations

from app.config import get_settings
from app.orchestration.types import ADK, LANGGRAPH, InvestigationRuntime

_runtimes: dict[str, InvestigationRuntime] = {}


def available_runtimes() -> list[str]:
    out = []
    for name, mod in ((LANGGRAPH, "langgraph"), (ADK, "google.adk")):
        try:
            __import__(mod)
            out.append(name)
        except ImportError:
            pass
    return out


def get_runtime(name: str | None = None) -> InvestigationRuntime:
    name = (name or get_settings().default_runtime).lower()
    if name not in _runtimes:
        if name == LANGGRAPH:
            from app.orchestration.langgraph_runtime import LangGraphRuntime
            _runtimes[name] = LangGraphRuntime()
        elif name == ADK:
            from app.orchestration.adk_runtime import AdkRuntime
            _runtimes[name] = AdkRuntime()
        else:
            raise ValueError(
                f"Unknown runtime '{name}'. Choose from {available_runtimes()}")
    return _runtimes[name]


def reset_runtimes() -> None:
    """Test hook: drop cached runtime instances."""
    _runtimes.clear()
