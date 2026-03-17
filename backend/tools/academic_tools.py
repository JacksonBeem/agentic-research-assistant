from __future__ import annotations

import os
from typing import Any

import arxiv
import httpx


def search_arxiv(query: str, max_results: int = 8) -> list[dict[str, Any]]:
    papers: list[dict[str, Any]] = []
    try:
        search = arxiv.Search(
            query=query,
            max_results=max_results,
            sort_by=arxiv.SortCriterion.Relevance,
        )
        client = arxiv.Client(page_size=max_results, delay_seconds=0.0, num_retries=2)
        for result in client.results(search):
            papers.append(
                {
                    "title": result.title.strip(),
                    "authors": [author.name for author in result.authors],
                    "abstract": (result.summary or "").replace("\n", " ").strip(),
                    "url": result.entry_id,
                    "year": result.published.year if result.published else None,
                    "citation_count": 0,
                    "venue": "arXiv",
                }
            )
    except Exception:
        return []
    return papers[:max_results]


def search_semantic_scholar(query: str, max_results: int = 8) -> list[dict[str, Any]]:
    endpoint = "https://api.semanticscholar.org/graph/v1/paper/search"
    headers: dict[str, str] = {}
    api_key = os.getenv("SEMANTIC_SCHOLAR_API_KEY")
    if api_key:
        headers["x-api-key"] = api_key

    params = {
        "query": query,
        "limit": max_results,
        "fields": "title,authors,abstract,url,year,citationCount,venue",
    }

    try:
        with httpx.Client(timeout=15.0) as client:
            response = client.get(endpoint, params=params, headers=headers)
            response.raise_for_status()
            payload = response.json()
    except Exception:
        return []

    results = []
    for item in payload.get("data", []):
        results.append(
            {
                "title": (item.get("title") or "").strip(),
                "authors": [author.get("name", "") for author in item.get("authors", []) if author.get("name")],
                "abstract": (item.get("abstract") or "").replace("\n", " ").strip(),
                "url": item.get("url") or "",
                "year": item.get("year"),
                "citation_count": int(item.get("citationCount") or 0),
                "venue": item.get("venue") or "Semantic Scholar",
            }
        )
    return results[:max_results]
