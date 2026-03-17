from __future__ import annotations

from pathlib import Path

from backend.graph.state import ResearchState


def save_markdown_reports(state: ResearchState, reports_dir: str) -> dict[str, str]:
    job_id = state.get("job_id", "unknown-job")
    job_dir = Path(reports_dir) / job_id
    job_dir.mkdir(parents=True, exist_ok=True)

    technical_path = job_dir / "report_technical.md"
    executive_path = job_dir / "report_executive.md"

    technical_path.write_text(state.get("report_technical_cited", ""), encoding="utf-8")
    executive_path.write_text(state.get("report_executive_cited", ""), encoding="utf-8")

    return {"technical": str(technical_path), "executive": str(executive_path)}
