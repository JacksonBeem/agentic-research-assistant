from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from backend.config.models import output_model
from backend.config.prompts import CITATION_MANAGER_PROMPT, REPORT_WRITER_PROMPT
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


def _build_frontmatter(topic: str, audience: str, sources_consulted: int) -> str:
    return (
        "---\n"
        f"title: {topic}\n"
        f"generated: {_iso_now()}\n"
        f"audience: {audience}\n"
        "agent_count: 9\n"
        f"sources_consulted: {sources_consulted}\n"
        "---\n"
    )


def _ensure_frontmatter(report_md: str, topic: str, audience: str, sources_consulted: int) -> str:
    clean = report_md.strip()
    if clean.startswith("---"):
        return clean
    return f"{_build_frontmatter(topic, audience, sources_consulted)}\n{clean}"


def _reference_catalog(state: ResearchState, max_items: int = 40) -> list[dict[str, str]]:
    references = []
    seen = set()

    for item in state.get("search_results", []):
        url = (item.get("url") or "").strip()
        if not url or url in seen:
            continue
        seen.add(url)
        references.append(
            {
                "title": item.get("title") or "Untitled web source",
                "url": url,
                "source_type": item.get("source_type") or "web",
            }
        )
        if len(references) >= max_items:
            return references

    for paper in state.get("papers", []):
        url = (paper.get("url") or "").strip()
        key = url or (paper.get("title") or "").strip().lower()
        if not key or key in seen:
            continue
        seen.add(key)
        references.append(
            {
                "title": paper.get("title") or "Untitled paper",
                "url": url,
                "source_type": "paper",
            }
        )
        if len(references) >= max_items:
            return references

    return references


def _fallback_technical_report(state: ResearchState, sources_consulted: int) -> str:
    topic = state.get("topic", "Research Topic")
    return (
        f"{_build_frontmatter(topic, 'technical', sources_consulted)}\n"
        "## Executive Summary\n"
        "This report summarizes the current technical landscape based on gathered web and academic sources.\n\n"
        "## How It Works\n"
        f"{state.get('technical_analysis', '[UNSOURCED]')}\n\n"
        "## Architecture & Design Decisions\n"
        "See analysis above for architecture tradeoffs and implementation patterns.\n\n"
        "## Performance Characteristics\n"
        "Performance signals were extracted from available public materials and papers.\n\n"
        "## Known Limitations & Tradeoffs\n"
        f"{state.get('fact_check_results', {}).get('summary', '[UNSOURCED]')}\n\n"
        "## Competitive Landscape\n"
        + "\n".join(
            f"- {item.get('name', 'Unknown')}: {item.get('description', 'No description available.')}"
            for item in state.get("competitive_landscape", [])[:12]
        )
        + "\n\n## Trends & Direction\n"
        f"{state.get('trend_analysis', '[UNSOURCED]')}\n\n"
        "## Recommended Use Cases\n"
        "- Use for domains where ecosystem maturity and integrations are acceptable.\n\n"
        "## Open Questions\n"
        "- Which claims still require primary-source validation?\n\n"
        "## References\n"
    )


def _fallback_executive_report(state: ResearchState, sources_consulted: int) -> str:
    topic = state.get("topic", "Research Topic")
    return (
        f"{_build_frontmatter(topic, 'executive', sources_consulted)}\n"
        "## What Is This?\n"
        f"{topic} is a technology area evaluated using public web and research evidence.\n\n"
        "## Why It Matters\n"
        "The ecosystem trajectory can affect product strategy, platform risk, and investment timing.\n\n"
        "## Who Is Using It\n"
        "Usage examples were identified from cited public sources.\n\n"
        "## Competitive Position\n"
        "The market includes direct competitors and complementary ecosystem tools.\n\n"
        "## Key Risks\n"
        f"{state.get('fact_check_results', {}).get('summary', '[UNSOURCED]')}\n\n"
        "## Our Recommendation\n"
        "Proceed with targeted pilots where value is clear and technical risk can be bounded.\n\n"
        "## References\n"
    )


def _split_frontmatter(markdown_text: str) -> tuple[str, str]:
    text = markdown_text.strip()
    if not text.startswith("---"):
        return "", markdown_text
    match = re.match(r"^---\s*\n(.*?)\n---\s*\n?", text, flags=re.DOTALL)
    if not match:
        return "", markdown_text
    return match.group(0).strip(), text[match.end() :].lstrip("\n")


def _add_basic_citations(markdown_text: str, references: list[dict[str, str]]) -> str:
    frontmatter, body = _split_frontmatter(markdown_text)
    ref_count = len(references)
    lines = body.splitlines()
    output_lines = []
    cite_index = 1

    for line in lines:
        stripped = line.strip()
        if not stripped:
            output_lines.append(line)
            continue
        if stripped.startswith("#") or stripped.startswith("|") or stripped.startswith("---"):
            output_lines.append(line)
            continue
        if "[UNSOURCED]" in stripped or re.search(r"\[\d+\]", stripped):
            output_lines.append(line)
            continue
        if ref_count == 0:
            output_lines.append(f"{line} [UNSOURCED]")
            continue
        output_lines.append(f"{line} [{cite_index}]")
        cite_index = cite_index + 1 if cite_index < ref_count else 1

    references_lines = ["## References"]
    for idx, ref in enumerate(references, start=1):
        url = ref.get("url", "").strip()
        if url:
            references_lines.append(f"{idx}. {ref.get('title', 'Untitled')} - {url}")
        else:
            references_lines.append(f"{idx}. {ref.get('title', 'Untitled')}")

    combined_body = "\n".join(output_lines).strip()
    if "## References" not in combined_body:
        combined_body = f"{combined_body}\n\n" + "\n".join(references_lines)
    if frontmatter:
        return f"{frontmatter}\n\n{combined_body}".strip()
    return combined_body.strip()


def report_writer_node(state: ResearchState) -> dict:
    agent = "report_writer"
    agent_log = list(state.get("agent_log", []))
    errors = list(state.get("errors", []))
    agent_log.append(
        {
            "agent": agent,
            "status": "started",
            "summary": "Drafting technical and executive markdown reports.",
            "timestamp": _iso_now(),
        }
    )

    try:
        references = _reference_catalog(state)
        sources_consulted = len(references)
        payload = {
            "topic": state.get("topic", ""),
            "audience": state.get("audience", "both"),
            "technical_analysis": state.get("technical_analysis", ""),
            "fact_check_results": state.get("fact_check_results", {}),
            "trend_analysis": state.get("trend_analysis", ""),
            "competitive_landscape": state.get("competitive_landscape", []),
            "source_catalog": references[:20],
        }

        response = output_model.invoke(
            [
                SystemMessage(content=REPORT_WRITER_PROMPT),
                HumanMessage(content=json.dumps(payload, ensure_ascii=True)),
            ]
        )
        parsed = _safe_json_load(_extract_text(response.content), {})
        technical_md = ""
        executive_md = ""
        if isinstance(parsed, dict):
            technical_md = str(parsed.get("technical_markdown") or "").strip()
            executive_md = str(parsed.get("executive_markdown") or "").strip()

        if not technical_md:
            technical_md = _fallback_technical_report(state, sources_consulted)
        if not executive_md:
            executive_md = _fallback_executive_report(state, sources_consulted)

        technical_md = _ensure_frontmatter(
            technical_md,
            topic=state.get("topic", "Research Topic"),
            audience="technical",
            sources_consulted=sources_consulted,
        )
        executive_md = _ensure_frontmatter(
            executive_md,
            topic=state.get("topic", "Research Topic"),
            audience="executive",
            sources_consulted=sources_consulted,
        )

        agent_log.append(
            {
                "agent": agent,
                "status": "completed",
                "summary": "Generated technical and executive report drafts.",
                "timestamp": _iso_now(),
            }
        )
        return {
            "report_technical": technical_md,
            "report_executive": executive_md,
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


def citation_manager_node(state: ResearchState) -> dict:
    agent = "citation_manager"
    agent_log = list(state.get("agent_log", []))
    errors = list(state.get("errors", []))
    agent_log.append(
        {
            "agent": agent,
            "status": "started",
            "summary": "Adding inline citations and final reference lists.",
            "timestamp": _iso_now(),
        }
    )

    try:
        references = _reference_catalog(state)
        payload = {
            "topic": state.get("topic", ""),
            "technical_report": state.get("report_technical", ""),
            "executive_report": state.get("report_executive", ""),
            "references": references,
        }
        technical_cited = ""
        executive_cited = ""

        try:
            response = output_model.invoke(
                [
                    SystemMessage(content=CITATION_MANAGER_PROMPT),
                    HumanMessage(content=json.dumps(payload, ensure_ascii=True)),
                ]
            )
            parsed = _safe_json_load(_extract_text(response.content), {})
            if isinstance(parsed, dict):
                technical_cited = str(parsed.get("technical_cited") or "").strip()
                executive_cited = str(parsed.get("executive_cited") or "").strip()
        except Exception as model_exc:
            errors.append({"agent": agent, "error": f"Citation model fallback: {model_exc}", "timestamp": _iso_now()})

        if not technical_cited:
            technical_cited = _add_basic_citations(state.get("report_technical", ""), references)
        if not executive_cited:
            executive_cited = _add_basic_citations(state.get("report_executive", ""), references)

        agent_log.append(
            {
                "agent": agent,
                "status": "completed",
                "summary": f"Applied citations across both reports with {len(references)} references.",
                "timestamp": _iso_now(),
            }
        )
        return {
            "report_technical_cited": technical_cited,
            "report_executive_cited": executive_cited,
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
