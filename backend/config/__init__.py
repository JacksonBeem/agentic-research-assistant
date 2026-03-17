from .models import analysis_model, discovery_model, output_model, supervisor_model
from .prompts import (
    ACADEMIC_FINDER_PROMPT,
    CITATION_MANAGER_PROMPT,
    COMPETITIVE_MAPPER_PROMPT,
    DEEP_READER_PROMPT,
    FACT_CHECKER_PROMPT,
    REPORT_WRITER_PROMPT,
    SUPERVISOR_PROMPT,
    TECH_ANALYST_PROMPT,
    TREND_SPOTTER_PROMPT,
    WEB_SCOUT_PROMPT,
)

__all__ = [
    "supervisor_model",
    "discovery_model",
    "analysis_model",
    "output_model",
    "SUPERVISOR_PROMPT",
    "WEB_SCOUT_PROMPT",
    "DEEP_READER_PROMPT",
    "ACADEMIC_FINDER_PROMPT",
    "TECH_ANALYST_PROMPT",
    "FACT_CHECKER_PROMPT",
    "TREND_SPOTTER_PROMPT",
    "COMPETITIVE_MAPPER_PROMPT",
    "REPORT_WRITER_PROMPT",
    "CITATION_MANAGER_PROMPT",
]
