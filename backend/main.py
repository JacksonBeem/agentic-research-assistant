from __future__ import annotations

import logging
import os
from pathlib import Path

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from dotenv import load_dotenv

from backend.api.routes import router

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("tech-research-assistant")

ROOT_DIR = Path(__file__).resolve().parents[1]
FRONTEND_DIR = ROOT_DIR / "frontend"
load_dotenv(ROOT_DIR / ".env")

app = FastAPI(title="Tech Research Assistant API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(router, prefix="/api")
app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")


@app.on_event("startup")
def on_startup() -> None:
    required_env = ["OPENROUTER_API_KEY", "TAVILY_API_KEY"]
    missing = [key for key in required_env if not os.getenv(key)]
    if missing:
        raise ValueError(f"Missing required environment variables: {', '.join(missing)}")

    reports_dir = Path(os.getenv("REPORTS_DIR", "./reports"))
    if not reports_dir.is_absolute():
        reports_dir = ROOT_DIR / reports_dir
    reports_dir.mkdir(parents=True, exist_ok=True)
    os.environ["REPORTS_DIR"] = str(reports_dir)
    logger.info("Tech Research Assistant ready")


if __name__ == "__main__":
    port = int(os.getenv("PORT", "8000"))
    uvicorn.run("backend.main:app", host="0.0.0.0", port=port, reload=False)
