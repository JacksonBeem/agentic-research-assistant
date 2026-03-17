from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse

from backend.config.models import discovery_model
from backend.config.prompts import ACADEMIC_FINDER_PROMPT, WEB_SCOUT_PROMPT
from backend.graph.state import ResearchState
from backend.tools.academic_tools import search_arxiv, search_semantic_scholar
from backend.tools.fetch_tools import fetch_page
from backend.tools.search_tools import tavily_search_tool


def _iso_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _extract_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        fragments = []
        for item in content:
            if isinstance(item, dict) and "text" in item:
                fragments.append(str(item["text"]))
            else:
                fragments.append(str(item))
        return "\n".join(fragments)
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


def _source_type_from_url(url: str) -> str:
    host = urlparse(url).netloc.lower()
    if "arxiv.org" in host or "semanticscholar.org" in host or "acm.org" in host or "ieee.org" in host:
        return "academic"
    if "github.com" in host or "gitlab.com" in host:
        return "opensource"
    if host.endswith(".gov") or host.endswith(".edu"):
        return "institutional"
    if "blog" in host or "medium.com" in host or "substack.com" in host:
        return "blog"
    if "news" in host or "techcrunch.com" in host or "theverge.com" in host:
        return "news"
    return "web"


def _normalize_tavily_results(raw: Any) -> list[dict[str, Any]]:
    if isinstance(raw, dict):
        if "results" in raw and isinstance(raw["results"], list):
            return [item for item in raw["results"] if isinstance(item, dict)]
        return [raw]
    if isinstance(raw, list):
        return [item for item in raw if isinstance(item, dict)]
    if isinstance(raw, str):
        parsed = _safe_json_load(raw, [])
        if isinstance(parsed, list):
            return [item for item in parsed if isinstance(item, dict)]
        if isinstance(parsed, dict):
            return _normalize_tavily_results(parsed)
    return []


def _run_async(coro):
    try:
        return asyncio.run(coro)
    except RuntimeError:
        loop = asyncio.new_event_loop()
        try:
            return loop.run_until_complete(coro)
        finally:
            loop.close()


def _query_plan(topic: str) -> list[str]:
    base_queries = [
        topic,
        f"{topic} technical architecture deep dive",
        f"{topic} enterprise adoption and commercial landscape",
        f"{topic} research papers benchmarks",
        f"{topic} latest developments last 12 months",
    ]
    try:
        response = discovery_model.invoke(
            f"{WEB_SCOUT_PROMPT}\n\nTopic: {topic}\nReturn ONLY a JSON array of 5 search queries."
        )
        generated = _safe_json_load(_extract_text(response.content), [])
        if isinstance(generated, list):
            deduped = []
            for query in generated:
                if isinstance(query, str) and query.strip():
                    clean = query.strip()
                    if clean not in deduped:
                        deduped.append(clean)
                if len(deduped) == 5:
                    break
            if len(deduped) >= 3:
                return deduped
    except Exception:
        pass
    return base_queries


def web_scout_node(state: ResearchState) -> dict:
    agent = "web_scout"
    agent_log = list(state.get("agent_log", []))
    errors = list(state.get("errors", []))
    agent_log.append(
        {
            "agent": agent,
            "status": "started",
            "summary": "Running multi-angle web discovery queries.",
            "timestamp": _iso_now(),
        }
    )

    try:
        topic = state.get("topic", "")
        queries = _query_plan(topic)[:5]
        deduped: dict[str, dict[str, Any]] = {}

        for query in queries:
            try:
                raw = tavily_search_tool.invoke(query)
            except TypeError:
                raw = tavily_search_tool.invoke({"query": query})
            except Exception as exc:
                errors.append({"agent": agent, "error": str(exc), "timestamp": _iso_now()})
                continue

            for item in _normalize_tavily_results(raw):
                url = (item.get("url") or "").strip()
                if not url:
                    continue
                title = (item.get("title") or "Untitled").strip()
                snippet = (item.get("content") or item.get("snippet") or "").strip()
                score = float(item.get("score") or item.get("relevance_score") or 0.5)
                existing = deduped.get(url)
                candidate = {
                    "url": url,
                    "title": title,
                    "snippet": snippet,
                    "source_type": _source_type_from_url(url),
                    "relevance_score": round(score, 4),
                }
                if existing is None or candidate["relevance_score"] > existing["relevance_score"]:
                    deduped[url] = candidate

        ranked = sorted(deduped.values(), key=lambda x: x["relevance_score"], reverse=True)
        search_results = ranked[:24]
        agent_log.append(
            {
                "agent": agent,
                "status": "completed",
                "summary": f"Collected {len(search_results)} deduplicated web sources.",
                "timestamp": _iso_now(),
            }
        )
        return {"search_results": search_results, "agent_log": agent_log, "errors": errors}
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


async def _fetch_top_pages(urls: list[str]) -> dict[str, str]:
    fetched = await asyncio.gather(*(fetch_page(url) for url in urls), return_exceptions=True)
    page_content: dict[str, str] = {}
    for url, body in zip(urls, fetched):
        if isinstance(body, Exception):
            page_content[url] = ""
            continue
        page_content[url] = body or ""
    return page_content


def deep_reader_node(state: ResearchState) -> dict:
    agent = "deep_reader"
    agent_log = list(state.get("agent_log", []))
    errors = list(state.get("errors", []))
    agent_log.append(
        {
            "agent": agent,
            "status": "started",
            "summary": "Fetching and cleaning top source pages.",
            "timestamp": _iso_now(),
        }
    )

    try:
        ranked_sources = state.get("search_results", [])[:6]
        urls = [item.get("url", "") for item in ranked_sources if item.get("url")]
        fetched = _run_async(_fetch_top_pages(urls)) if urls else {}

        merged_content = dict(state.get("page_content", {}))
        successful = 0
        failed = 0
        for url, content in fetched.items():
            cleaned = (content or "").strip()
            if cleaned:
                merged_content[url] = cleaned
                successful += 1
            else:
                failed += 1
                errors.append({"agent": agent, "error": f"Fetch failed for {url}", "timestamp": _iso_now()})

        agent_log.append(
            {
                "agent": agent,
                "status": "completed",
                "summary": f"Cleaned {successful} pages; skipped {failed} failed fetches.",
                "timestamp": _iso_now(),
            }
        )
        return {"page_content": merged_content, "agent_log": agent_log, "errors": errors}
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


def academic_finder_node(state: ResearchState) -> dict:
    agent = "academic_finder"
    agent_log = list(state.get("agent_log", []))
    errors = list(state.get("errors", []))
    agent_log.append(
        {
            "agent": agent,
            "status": "started",
            "summary": "Searching arXiv and Semantic Scholar for relevant papers.",
            "timestamp": _iso_now(),
        }
    )

    try:
        topic = state.get("topic", "")
        arxiv_results = search_arxiv(topic, max_results=8)
        scholar_results = search_semantic_scholar(topic, max_results=8)
        combined = arxiv_results + scholar_results

        deduped: dict[str, dict[str, Any]] = {}
        for paper in combined:
            title = (paper.get("title") or "").strip()
            if not title:
                continue
            key = title.lower()
            current = deduped.get(key)
            if current is None or int(paper.get("citation_count") or 0) > int(current.get("citation_count") or 0):
                deduped[key] = {
                    "title": title,
                    "authors": paper.get("authors", []),
                    "abstract": (paper.get("abstract") or "").strip(),
                    "url": paper.get("url") or "",
                    "year": paper.get("year"),
                    "citation_count": int(paper.get("citation_count") or 0),
                    "venue": paper.get("venue") or "Unknown",
                }

        papers = sorted(deduped.values(), key=lambda x: x.get("citation_count", 0), reverse=True)[:8]
        for idx, paper in enumerate(papers):
            paper["foundational"] = idx < 2

        agent_log.append(
            {
                "agent": agent,
                "status": "completed",
                "summary": f"Identified {len(papers)} relevant papers and flagged top foundational work.",
                "timestamp": _iso_now(),
            }
        )
        return {"papers": papers, "agent_log": agent_log, "errors": errors}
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
