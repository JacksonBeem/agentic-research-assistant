from __future__ import annotations

from langgraph.graph import END

from .state import ResearchState

VALID_AGENTS = [
    "web_scout",
    "deep_reader",
    "academic_finder",
    "tech_analyst",
    "fact_checker",
    "trend_spotter",
    "competitive_mapper",
    "report_writer",
    "citation_manager",
]


def route_to_agent(state: ResearchState) -> str:
    if state.get("iterations", 0) >= 15:
        return END

    next_agent = (state.get("next_agent") or "").strip()
    if not next_agent or next_agent == "FINISH":
        return END

    if next_agent in VALID_AGENTS:
        return next_agent

    return END
