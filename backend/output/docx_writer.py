from __future__ import annotations

import subprocess
from pathlib import Path

from backend.graph.state import ResearchState


def _run_docx_script(input_md: Path, output_docx: Path, audience: str, root_dir: Path) -> None:
    script_path = root_dir / "scripts" / "generate_docx.js"
    command = ["node", str(script_path), str(input_md), str(output_docx), audience]
    result = subprocess.run(command, capture_output=True, text=True, cwd=str(root_dir), check=False)
    if result.returncode != 0:
        error_msg = result.stderr.strip() or result.stdout.strip() or "Unknown DOCX generation error."
        raise RuntimeError(error_msg)


def generate_docx_reports(state: ResearchState, reports_dir: str) -> dict[str, str]:
    root_dir = Path(__file__).resolve().parents[2]
    job_id = state.get("job_id", "unknown-job")
    job_dir = Path(reports_dir) / job_id
    job_dir.mkdir(parents=True, exist_ok=True)

    technical_md = job_dir / "report_technical.md"
    executive_md = job_dir / "report_executive.md"
    technical_docx = job_dir / "report_technical.docx"
    executive_docx = job_dir / "report_executive.docx"

    technical_md.write_text(
        state.get("report_technical_cited") or state.get("report_technical", ""),
        encoding="utf-8",
    )
    executive_md.write_text(
        state.get("report_executive_cited") or state.get("report_executive", ""),
        encoding="utf-8",
    )

    _run_docx_script(technical_md, technical_docx, "technical", root_dir)
    _run_docx_script(executive_md, executive_docx, "executive", root_dir)

    return {"technical": str(technical_docx), "executive": str(executive_docx)}
