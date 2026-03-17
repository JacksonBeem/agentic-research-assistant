from __future__ import annotations

import asyncio
import csv
import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, StreamingResponse

from backend.api.models import AgentEvent, ResearchJobResponse, ResearchRequest
from backend.graph.builder import get_graph
from backend.output.docx_writer import generate_docx_reports
from backend.output.markdown_writer import save_markdown_reports

router = APIRouter()

jobs: dict[str, dict] = {}
jobs_lock = threading.Lock()
executor = ThreadPoolExecutor(max_workers=4)


def _iso_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _reports_dir() -> Path:
    reports_dir = Path(os.getenv("REPORTS_DIR", "./reports"))
    if not reports_dir.is_absolute():
        reports_dir = (Path(__file__).resolve().parents[2] / reports_dir).resolve()
    reports_dir.mkdir(parents=True, exist_ok=True)
    return reports_dir


def _init_events_csv(job_id: str, topic: str, audience: str, created_at: str) -> str:
    job_dir = _reports_dir() / job_id
    job_dir.mkdir(parents=True, exist_ok=True)
    csv_path = job_dir / "agent_events.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as csv_file:
        writer = csv.writer(csv_file)
        writer.writerow(["job_id", "timestamp", "agent", "status", "summary", "topic", "audience"])
        writer.writerow([job_id, created_at, "system", "created", "Job queued for execution.", topic, audience])
    return str(csv_path)


def _append_event_csv(csv_path: str, event_payload: dict, topic: str, audience: str) -> None:
    if not csv_path:
        return
    with open(csv_path, "a", newline="", encoding="utf-8") as csv_file:
        writer = csv.writer(csv_file)
        writer.writerow(
            [
                event_payload.get("job_id", ""),
                event_payload.get("timestamp", ""),
                event_payload.get("agent", ""),
                event_payload.get("status", ""),
                event_payload.get("summary", ""),
                topic,
                audience,
            ]
        )


def _initial_state(job_id: str, topic: str, audience: str) -> dict:
    return {
        "job_id": job_id,
        "topic": topic,
        "audience": audience,
        "messages": [],
        "next_agent": "",
        "search_results": [],
        "page_content": {},
        "papers": [],
        "technical_analysis": "",
        "fact_check_results": {},
        "trend_analysis": "",
        "competitive_landscape": [],
        "needs_more_research": False,
        "report_technical": "",
        "report_executive": "",
        "report_technical_cited": "",
        "report_executive_cited": "",
        "iterations": 0,
        "errors": [],
        "agent_log": [],
        "completed_at": "",
    }


def _append_event(job_id: str, event: AgentEvent) -> None:
    payload = event.model_dump()
    csv_path = ""
    topic = ""
    audience = ""

    with jobs_lock:
        job = jobs.get(job_id)
        if not job:
            return
        job["events"].append(payload)
        csv_path = job.get("events_csv", "")
        topic = job.get("topic", "")
        audience = job.get("audience", "")

    try:
        _append_event_csv(csv_path, payload, topic, audience)
    except Exception:
        pass


def _run_job(job_id: str, topic: str, audience: str) -> None:
    with jobs_lock:
        if job_id not in jobs:
            return
        jobs[job_id]["status"] = "running"

    _append_event(
        job_id,
        AgentEvent(
            job_id=job_id,
            agent="system",
            status="started",
            summary="Background research execution started.",
            timestamp=_iso_now(),
        ),
    )

    try:
        graph = get_graph()
        initial_state = _initial_state(job_id, topic, audience)
        config = {"configurable": {"thread_id": job_id}}
        final_state = initial_state
        log_index = 0

        for chunk in graph.stream(initial_state, config=config, stream_mode="values"):
            if not isinstance(chunk, dict):
                continue
            final_state = chunk
            agent_log = chunk.get("agent_log", [])
            while log_index < len(agent_log):
                log = agent_log[log_index]
                log_index += 1
                event = AgentEvent(
                    job_id=job_id,
                    agent=str(log.get("agent", "unknown")),
                    status=str(log.get("status", "completed")),
                    summary=str(log.get("summary", "")),
                    timestamp=str(log.get("timestamp", _iso_now())),
                )
                _append_event(job_id, event)

        if not final_state.get("completed_at"):
            final_state["completed_at"] = _iso_now()

        reports_dir = os.getenv("REPORTS_DIR", "./reports")
        md_paths = save_markdown_reports(final_state, reports_dir)
        docx_paths = generate_docx_reports(final_state, reports_dir)

        events_csv = ""
        with jobs_lock:
            if job_id not in jobs:
                return
            events_csv = jobs[job_id].get("events_csv", "")
            jobs[job_id]["status"] = "completed"
            jobs[job_id]["completed"] = True
            jobs[job_id]["completed_at"] = final_state.get("completed_at")
            jobs[job_id]["state"] = final_state
            jobs[job_id]["files"] = {"md": md_paths, "docx": docx_paths, "csv": {"events": events_csv}}
            jobs[job_id]["reports"] = {
                "technical": final_state.get("report_technical_cited", ""),
                "executive": final_state.get("report_executive_cited", ""),
            }

        _append_event(
            job_id,
            AgentEvent(
                job_id=job_id,
                agent="system",
                status="completed",
                summary="Research job completed and files saved.",
                timestamp=_iso_now(),
            ),
        )
    except Exception as exc:
        timestamp = _iso_now()
        error_text = str(exc)
        event = AgentEvent(
            job_id=job_id,
            agent="system",
            status="error",
            summary=error_text[:300],
            timestamp=timestamp,
        )
        _append_event(job_id, event)
        with jobs_lock:
            if job_id in jobs:
                jobs[job_id]["status"] = "error"
                jobs[job_id]["completed"] = True
                jobs[job_id]["completed_at"] = timestamp
                jobs[job_id]["error"] = error_text


@router.post("/research", response_model=ResearchJobResponse)
def create_research_job(request: ResearchRequest) -> ResearchJobResponse:
    job_id = str(uuid4())
    created_at = _iso_now()
    events_csv = ""
    try:
        events_csv = _init_events_csv(job_id, request.topic, request.audience, created_at)
    except Exception:
        events_csv = ""

    with jobs_lock:
        jobs[job_id] = {
            "job_id": job_id,
            "status": "queued",
            "topic": request.topic,
            "audience": request.audience,
            "created_at": created_at,
            "completed": False,
            "completed_at": None,
            "error": None,
            "events": [],
            "state": None,
            "files": {"md": {}, "docx": {}, "csv": {"events": events_csv}},
            "reports": {"technical": "", "executive": ""},
            "events_csv": events_csv,
        }

    executor.submit(_run_job, job_id, request.topic, request.audience)
    return ResearchJobResponse(job_id=job_id, status="running", topic=request.topic, created_at=created_at)


@router.get("/research/{job_id}")
def get_research_job(job_id: str):
    with jobs_lock:
        job = jobs.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")
        response = {
            "job_id": job["job_id"],
            "status": job["status"],
            "topic": job["topic"],
            "audience": job["audience"],
            "created_at": job["created_at"],
            "completed": bool(job["completed"]),
            "completed_at": job.get("completed_at"),
            "error": job.get("error"),
        }
        if job.get("completed"):
            response["reports"] = job.get("reports", {})
            response["files"] = job.get("files", {})
    return response


@router.get("/research/{job_id}/stream")
async def stream_research_events(job_id: str, request: Request):
    with jobs_lock:
        if job_id not in jobs:
            raise HTTPException(status_code=404, detail="Job not found")

    async def event_generator():
        event_index = 0
        last_heartbeat = time.monotonic()
        try:
            while True:
                with jobs_lock:
                    job = jobs.get(job_id)
                    if not job:
                        break
                    snapshot_events = list(job.get("events", []))
                    completed = bool(job.get("completed"))

                while event_index < len(snapshot_events):
                    event = snapshot_events[event_index]
                    event_index += 1
                    payload = {
                        "agent": event.get("agent", ""),
                        "status": event.get("status", ""),
                        "summary": event.get("summary", ""),
                        "timestamp": event.get("timestamp", ""),
                    }
                    yield f"data: {json.dumps(payload)}\n\n"
                    last_heartbeat = time.monotonic()

                if completed and event_index >= len(snapshot_events):
                    break

                if time.monotonic() - last_heartbeat >= 15:
                    yield "data: ping\n\n"
                    last_heartbeat = time.monotonic()

                if await request.is_disconnected():
                    break

                await asyncio.sleep(0.5)
        except GeneratorExit:
            return
        except asyncio.CancelledError:
            return

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "Connection": "keep-alive"},
    )


@router.get("/research/{job_id}/report/{audience}")
def get_report_markdown(job_id: str, audience: str):
    if audience not in {"technical", "executive"}:
        raise HTTPException(status_code=404, detail="Audience not found")

    with jobs_lock:
        job = jobs.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")
        if not job.get("completed"):
            return JSONResponse(status_code=202, content={"status": "in_progress"})
        report_text = job.get("reports", {}).get(audience, "")

    if not report_text:
        raise HTTPException(status_code=404, detail="Report not available")
    return PlainTextResponse(report_text)


@router.get("/research/{job_id}/download/{format}/{audience}")
def download_report(job_id: str, format: str, audience: str):
    if format not in {"md", "docx", "csv"}:
        raise HTTPException(status_code=404, detail="Unsupported format")
    if format == "csv":
        if audience != "events":
            raise HTTPException(status_code=404, detail="Unsupported audience")
    elif audience not in {"technical", "executive"}:
        raise HTTPException(status_code=404, detail="Unsupported audience")

    with jobs_lock:
        job = jobs.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")
        if not job.get("completed"):
            return JSONResponse(status_code=202, content={"status": "in_progress"})
        if format == "csv":
            file_path = job.get("files", {}).get("csv", {}).get("events")
        else:
            file_path = job.get("files", {}).get(format, {}).get(audience)

    if not file_path:
        raise HTTPException(status_code=404, detail="File not found")

    path = Path(file_path)
    if not path.exists():
        raise HTTPException(status_code=404, detail="File not found")

    if format == "docx":
        media_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        filename = f"{audience}_report.docx"
    elif format == "md":
        media_type = "text/markdown"
        filename = f"{audience}_report.md"
    else:
        media_type = "text/csv"
        filename = "agent_events.csv"
    return FileResponse(path=path, media_type=media_type, filename=filename)


@router.get("/health")
def health():
    return {"status": "ok", "version": "1.0.0"}
