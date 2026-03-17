from __future__ import annotations

import os

from langchain_community.tools.tavily_search import TavilySearchResults


def _build_tavily_tool() -> TavilySearchResults:
    tavily_api_key = os.getenv("TAVILY_API_KEY")
    if not tavily_api_key:
        raise ValueError("Missing required environment variable: TAVILY_API_KEY")
    return TavilySearchResults(max_results=8, tavily_api_key=tavily_api_key)


class LazyTavilySearchTool:
    def __init__(self) -> None:
        self._tool: TavilySearchResults | None = None

    def _resolve(self) -> TavilySearchResults:
        if self._tool is None:
            self._tool = _build_tavily_tool()
        return self._tool

    def invoke(self, *args, **kwargs):
        return self._resolve().invoke(*args, **kwargs)

    def __getattr__(self, item):
        return getattr(self._resolve(), item)


tavily_search_tool = LazyTavilySearchTool()
