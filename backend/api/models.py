from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class ResearchRequest(BaseModel):
    topic: str = Field(min_length=10, max_length=500)
    audience: Literal["technical", "executive", "both"] = "both"


class ResearchJobResponse(BaseModel):
    job_id: str
    status: str
    topic: str
    created_at: str


class AgentEvent(BaseModel):
    job_id: str
    agent: str
    status: Literal["started", "completed", "error"]
    summary: str
    timestamp: str
