from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from backend.config.models import analysis_model
from backend.config.prompts import (
    COMPETITIVE_MAPPER_PROMPT,
    FACT_CHECKER_PROMPT,
    TECH_ANALYST_PROMPT,
    TREND_SPOTTER_PROMPT,
)
from backend.graph.state import ResearchState


def _iso_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _extract_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        chunks = []
        for item in content:
            if isinstance(item, dict) and "text" in item:
                chunks.append(str(item["text"]))
            else:
                chunks.append(str(item))
        return "\n".join(chunks)
    return str(content)


def _safe_json_load(raw: str, default: Any) -> Any:
    text = raw.strip()
    if text.startswith("```"):
        parts = text.split("```")
        if len(parts) >= 2:
            text = parts[1]
            if text.lower().startswith("json"):
                text = text[4:]
    try:
        return json.loads(text)
    except Exception:
        return default


def _page_digest(page_content: dict[str, str], max_pages: int = 6, max_chars: int = 1600) -> list[dict[str, str]]:
    digest: list[dict[str, str]] = []
    for idx, (url, content) in enumerate(page_content.items()):
        if idx >= max_pages:
            break
        digest.append({"url": url, "excerpt": content[:max_chars]})
    return digest


def tech_analyst_node(state: ResearchState) -> dict:
    agent = "tech_analyst"
    agent_log = list(state.get("agent_log", []))
    errors = list(state.get("errors", []))
    agent_log.append(
        {
            "agent": agent,
            "status": "started",
            "summary": "Synthesizing technical architecture and performance analysis.",
            "timestamp": _iso_now(),
        }
    )

    try:
        payload = {
            "topic": state.get("topic", ""),
            "page_content": _page_digest(state.get("page_content", {})),
            "papers": state.get("papers", [])[:8],
        }
        response = analysis_model.invoke(
            [
                SystemMessage(content=TECH_ANALYST_PROMPT),
                HumanMessage(content=json.dumps(payload, ensure_ascii=True)),
            ]
        )
        technical_analysis = _extract_text(response.content).strip()
        if not technical_analysis:
            technical_analysis = (
                "## How It Works\nInsufficient signal to generate a reliable technical analysis.\n\n"
                "## Architecture & Design Decisions\n[UNSOURCED]\n\n"
                "## Performance Characteristics\n[UNSOURCED]\n\n"
                "## Known Limitations\n[UNSOURCED]\n\n"
                "## Maturity Level\nUnknown.\n\n"
                "## Integration Complexity\nUnknown."
            )

        agent_log.append(
            {
                "agent": agent,
                "status": "completed",
                "summary": "Produced structured technical analysis from collected sources.",
                "timestamp": _iso_now(),
            }
        )
        return {"technical_analysis": technical_analysis, "agent_log": agent_log, "errors": errors}
    except Exception as exc:
        error_message = str(exc)
        errors.append({"agent": agent, "error": error_message, "timestamp": _iso_now()})
        agent_log.append(
            {
                "agent": agent,
                "status": "error",
                "summary": error_message[:100],
                "timestamp": _iso_now(),
            }
        )
        return {"agent_log": agent_log, "errors": errors}


def fact_checker_node(state: ResearchState) -> dict:
    agent = "fact_checker"
    agent_log = list(state.get("agent_log", []))
    errors = list(state.get("errors", []))
    agent_log.append(
        {
            "agent": agent,
            "status": "started",
            "summary": "Validating key factual claims against gathered evidence.",
            "timestamp": _iso_now(),
        }
    )

    try:
        payload = {
            "topic": state.get("topic", ""),
            "technical_analysis": state.get("technical_analysis", ""),
            "page_content": _page_digest(state.get("page_content", {}), max_pages=8, max_chars=1200),
            "papers": state.get("papers", [])[:8],
        }
        response = analysis_model.invoke(
            [
                SystemMessage(content=FACT_CHECKER_PROMPT),
                HumanMessage(content=json.dumps(payload, ensure_ascii=True)),
            ]
        )
        parsed = _safe_json_load(_extract_text(response.content), {})
        claims = parsed.get("claims", []) if isinstance(parsed, dict) else []
        if not isinstance(claims, list):
            claims = []

        normalized_claims = []
        for item in claims[:15]:
            if not isinstance(item, dict):
                continue
            status = item.get("status", "UNVERIFIED")
            if status not in {"VERIFIED", "SINGLE_SOURCE", "DISPUTED", "UNVERIFIED"}:
                status = "UNVERIFIED"
            normalized_claims.append(
                {
                    "claim": str(item.get("claim", "")).strip(),
                    "status": status,
                    "supporting_sources": item.get("supporting_sources", []),
                    "notes": str(item.get("notes", "")).strip(),
                }
            )

        if not normalized_claims:
            normalized_claims = [
                {
                    "claim": "Insufficient extracted claims from analysis output.",
                    "status": "UNVERIFIED",
                    "supporting_sources": [],
                    "notes": "Fact checker fallback due to malformed model output.",
                }
            ]

        unverified_count = sum(1 for claim in normalized_claims if claim["status"] == "UNVERIFIED")
        unverified_ratio = unverified_count / max(len(normalized_claims), 1)
        needs_more_research = unverified_ratio > 0.30

        summary = (
            parsed.get("summary")
            if isinstance(parsed, dict) and isinstance(parsed.get("summary"), str)
            else f"Verified {len(normalized_claims) - unverified_count}/{len(normalized_claims)} claims."
        )
        fact_check_results = {
            "claims": normalized_claims,
            "summary": summary,
            "needs_more_research": needs_more_research,
        }

        agent_log.append(
            {
                "agent": agent,
                "status": "completed",
                "summary": f"Checked {len(normalized_claims)} claims; needs_more_research={needs_more_research}.",
                "timestamp": _iso_now(),
            }
        )
        return {
            "fact_check_results": fact_check_results,
            "needs_more_research": needs_more_research,
            "agent_log": agent_log,
            "errors": errors,
        }
    except Exception as exc:
        error_message = str(exc)
        errors.append({"agent": agent, "error": error_message, "timestamp": _iso_now()})
        agent_log.append(
            {
                "agent": agent,
                "status": "error",
                "summary": error_message[:100],
                "timestamp": _iso_now(),
            }
        )
        return {"agent_log": agent_log, "errors": errors}


def trend_spotter_node(state: ResearchState) -> dict:
    agent = "trend_spotter"
    agent_log = list(state.get("agent_log", []))
    errors = list(state.get("errors", []))
    agent_log.append(
        {
            "agent": agent,
            "status": "started",
            "summary": "Analyzing trend momentum and likely direction.",
            "timestamp": _iso_now(),
        }
    )

    try:
        payload = {
            "topic": state.get("topic", ""),
            "search_results": state.get("search_results", [])[:12],
            "page_content": _page_digest(state.get("page_content", {}), max_pages=8, max_chars=900),
            "papers": state.get("papers", [])[:8],
        }
        response = analysis_model.invoke(
            [
                SystemMessage(content=TREND_SPOTTER_PROMPT),
                HumanMessage(content=json.dumps(payload, ensure_ascii=True)),
            ]
        )
        trend_analysis = _extract_text(response.content).strip()
        if not trend_analysis:
            trend_analysis = (
                "## Last 12 Months\nInsufficient source signal to establish confident trends.\n\n"
                "## Momentum Leaders\n[UNSOURCED]\n\n"
                "## Stagnation Signals\n[UNSOURCED]\n\n"
                "## Next 12 Months Outlook\n[UNSOURCED]\n\n"
                "## Evidence Mapping\nNo reliable evidence map generated."
            )

        agent_log.append(
            {
                "agent": agent,
                "status": "completed",
                "summary": "Generated trend analysis with source-grounded signals.",
                "timestamp": _iso_now(),
            }
        )
        return {"trend_analysis": trend_analysis, "agent_log": agent_log, "errors": errors}
    except Exception as exc:
        error_message = str(exc)
        errors.append({"agent": agent, "error": error_message, "timestamp": _iso_now()})
        agent_log.append(
            {
                "agent": agent,
                "status": "error",
                "summary": error_message[:100],
                "timestamp": _iso_now(),
            }
        )
        return {"agent_log": agent_log, "errors": errors}


def competitive_mapper_node(state: ResearchState) -> dict:
    agent = "competitive_mapper"
    agent_log = list(state.get("agent_log", []))
    errors = list(state.get("errors", []))
    agent_log.append(
        {
            "agent": agent,
            "status": "started",
            "summary": "Mapping entities and ecosystem relationships.",
            "timestamp": _iso_now(),
        }
    )

    try:
        payload = {
            "topic": state.get("topic", ""),
            "search_results": state.get("search_results", [])[:14],
            "page_content": _page_digest(state.get("page_content", {}), max_pages=8, max_chars=900),
            "papers": state.get("papers", [])[:8],
        }
        response = analysis_model.invoke(
            [
                SystemMessage(content=COMPETITIVE_MAPPER_PROMPT),
                HumanMessage(content=json.dumps(payload, ensure_ascii=True)),
            ]
        )
        parsed = _safe_json_load(_extract_text(response.content), [])
        landscape: list[dict[str, Any]] = []

        if isinstance(parsed, list):
            for item in parsed:
                if not isinstance(item, dict):
                    continue
                category = str(item.get("category", "peripheral"))
                relationship = str(item.get("relationship", "complementary"))
                if category not in {"primary", "adjacent", "peripheral"}:
                    category = "peripheral"
                if relationship not in {"competing", "complementary", "converging"}:
                    relationship = "complementary"
                landscape.append(
                    {
                        "name": str(item.get("name", "")).strip(),
                        "category": category,
                        "relationship": relationship,
                        "description": str(item.get("one_line_description") or item.get("description") or "").strip(),
                        "url": str(item.get("url", "")).strip(),
                    }
                )

        if not landscape:
            landscape = []

        agent_log.append(
            {
                "agent": agent,
                "status": "completed",
                "summary": f"Mapped {len(landscape)} ecosystem entities.",
                "timestamp": _iso_now(),
            }
        )
        return {"competitive_landscape": landscape, "agent_log": agent_log, "errors": errors}
    except Exception as exc:
        error_message = str(exc)
        errors.append({"agent": agent, "error": error_message, "timestamp": _iso_now()})
        agent_log.append(
            {
                "agent": agent,
                "status": "error",
                "summary": error_message[:100],
                "timestamp": _iso_now(),
            }
        )
        return {"agent_log": agent_log, "errors": errors}
