from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from backend.config.models import supervisor_model
from backend.config.prompts import SUPERVISOR_PROMPT
from backend.graph.edges import VALID_AGENTS
from backend.graph.state import ResearchState


def _iso_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _extract_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, dict) and "text" in item:
                parts.append(str(item["text"]))
            else:
                parts.append(str(item))
        return "\n".join(parts)
    return str(content)


def _agent_completed(state: ResearchState, agent_name: str) -> bool:
    for item in reversed(state.get("agent_log", [])):
        if item.get("agent") == agent_name and item.get("status") == "completed":
            return True
    return False


def _fallback_route(state: ResearchState) -> str:
    if not _agent_completed(state, "web_scout"):
        return "web_scout"
    if not _agent_completed(state, "deep_reader"):
        return "deep_reader"
    if not _agent_completed(state, "academic_finder"):
        return "academic_finder"
    if not _agent_completed(state, "tech_analyst"):
        return "tech_analyst"
    if not _agent_completed(state, "fact_checker"):
        return "fact_checker"
    if not _agent_completed(state, "trend_spotter"):
        return "trend_spotter"
    if not _agent_completed(state, "competitive_mapper"):
        return "competitive_mapper"
    if not state.get("report_technical") or not state.get("report_executive"):
        return "report_writer"
    if not state.get("report_technical_cited") or not state.get("report_executive_cited"):
        return "citation_manager"
    return "FINISH"


def _prerequisites_met(state: ResearchState, decision: str) -> bool:
    checks = {
        "web_scout": True,
        "deep_reader": _agent_completed(state, "web_scout"),
        "academic_finder": True,
        "tech_analyst": _agent_completed(state, "deep_reader") and _agent_completed(state, "academic_finder"),
        "fact_checker": _agent_completed(state, "tech_analyst"),
        "trend_spotter": _agent_completed(state, "fact_checker"),
        "competitive_mapper": _agent_completed(state, "trend_spotter"),
        "report_writer": _agent_completed(state, "competitive_mapper"),
        "citation_manager": bool(state.get("report_technical")) and bool(state.get("report_executive")),
        "FINISH": bool(state.get("report_technical_cited")) and bool(state.get("report_executive_cited")),
    }
    return checks.get(decision, False)


def _llm_route(state: ResearchState) -> str:
    compact_state = {
        "topic": state.get("topic", ""),
        "audience": state.get("audience", "both"),
        "iterations": state.get("iterations", 0),
        "needs_more_research": state.get("needs_more_research", False),
        "search_results_count": len(state.get("search_results", [])),
        "page_content_count": len(state.get("page_content", {})),
        "papers_count": len(state.get("papers", [])),
        "has_technical_analysis": bool(state.get("technical_analysis")),
        "has_fact_check_results": bool(state.get("fact_check_results")),
        "has_trend_analysis": bool(state.get("trend_analysis")),
        "competitive_landscape_count": len(state.get("competitive_landscape", [])),
        "has_report_technical": bool(state.get("report_technical")),
        "has_report_executive": bool(state.get("report_executive")),
        "has_report_technical_cited": bool(state.get("report_technical_cited")),
        "has_report_executive_cited": bool(state.get("report_executive_cited")),
        "recent_errors": state.get("errors", [])[-3:],
    }
    response = supervisor_model.invoke(
        [
            SystemMessage(content=SUPERVISOR_PROMPT),
            HumanMessage(content=json.dumps(compact_state, ensure_ascii=True)),
        ]
    )
    decision = _extract_text(response.content).strip()
    return decision


def supervisor_node(state: ResearchState) -> dict:
    agent_name = "supervisor"
    timestamp = _iso_now()
    agent_log = list(state.get("agent_log", []))
    errors = list(state.get("errors", []))

    agent_log.append(
        {
            "agent": agent_name,
            "status": "started",
            "summary": "Reviewing state and selecting next agent.",
            "timestamp": timestamp,
        }
    )

    try:
        iterations = state.get("iterations", 0) + 1
        decision = "FINISH"
        updates: dict[str, Any] = {"iterations": iterations}

        if iterations >= 15:
            decision = "FINISH"
        elif state.get("needs_more_research") and iterations < 10:
            decision = "web_scout"
            updates["needs_more_research"] = False
        else:
            fallback_decision = _fallback_route(state)
            try:
                llm_decision = _llm_route(state)
            except Exception:
                llm_decision = fallback_decision

            if llm_decision in VALID_AGENTS or llm_decision == "FINISH":
                decision = llm_decision
            else:
                decision = fallback_decision

            if not _prerequisites_met(state, decision):
                decision = fallback_decision

            if decision == "citation_manager" and (
                not state.get("report_technical") or not state.get("report_executive")
            ):
                decision = "report_writer"

            if decision == "FINISH" and (
                not state.get("report_technical_cited") or not state.get("report_executive_cited")
            ):
                decision = fallback_decision

        updates["next_agent"] = decision
        if decision == "FINISH":
            updates["completed_at"] = _iso_now()

        agent_log.append(
            {
                "agent": agent_name,
                "status": "completed",
                "summary": f"Routed to {decision}.",
                "timestamp": _iso_now(),
            }
        )
        updates["agent_log"] = agent_log
        return updates
    except Exception as exc:
        error_message = str(exc)
        errors.append({"agent": agent_name, "error": error_message, "timestamp": _iso_now()})
        agent_log.append(
            {
                "agent": agent_name,
                "status": "error",
                "summary": error_message[:100],
                "timestamp": _iso_now(),
            }
        )
        return {"errors": errors, "agent_log": agent_log, "next_agent": "FINISH"}
