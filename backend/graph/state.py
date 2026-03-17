from __future__ import annotations

from typing import Annotated, TypedDict

from langgraph.graph.message import add_messages


class ResearchState(TypedDict, total=False):
    job_id: str
    topic: str
    audience: str
    messages: Annotated[list, add_messages]
    next_agent: str

    search_results: list
    page_content: dict
    papers: list

    technical_analysis: str
    fact_check_results: dict
    trend_analysis: str
    competitive_landscape: list
    needs_more_research: bool

    report_technical: str
    report_executive: str
    report_technical_cited: str
    report_executive_cited: str

    iterations: int
    errors: list
    agent_log: list
    completed_at: str
