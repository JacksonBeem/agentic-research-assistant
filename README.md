# Tech Research Assistant

Production-ready full-stack research system with a LangGraph multi-agent backend, FastAPI API, and a polished single-page web UI.

## Setup
1. `cp .env.example .env` and fill in keys
2. `pip install -r requirements.txt`
3. `npm install`
4. `python backend/main.py`

## Usage
Open `http://localhost:8000` in your browser.  
Enter a research topic and click **Run Research**.  
Watch the 9 agents work in real time.  
Download markdown and DOCX reports after completion.
Each run also writes a CSV event log at `reports/{job_id}/agent_events.csv`.

## Architecture
The system runs a three-layer agent pipeline:

- Discovery layer: gathers web sources, page content, and academic papers.
- Analysis layer: builds technical analysis, verifies claims, maps trends, and maps competition.
- Output layer: writes dual-audience reports and applies inline citations.

LangSmith tracing is automatic when `LANGSMITH_TRACING=true` and `LANGSMITH_API_KEY` is set.

## Agent Reference

| Agent Name | Layer | Model | What it does |
|---|---|---|---|
| `supervisor` | Orchestration | `anthropic/claude-opus-4-5` | Decomposes work, routes agents, quality-gates completion |
| `web_scout` | Discovery | `anthropic/claude-sonnet-4-6` | Runs multi-angle Tavily web search and ranks sources |
| `deep_reader` | Discovery | `anthropic/claude-sonnet-4-6` | Fetches and cleans top source page content |
| `academic_finder` | Discovery | `anthropic/claude-sonnet-4-6` | Finds and ranks relevant papers from arXiv/Semantic Scholar |
| `tech_analyst` | Analysis | `anthropic/claude-sonnet-4-6` | Produces detailed technical architecture/performance analysis |
| `fact_checker` | Analysis | `anthropic/claude-sonnet-4-6` | Verifies major claims and flags weak evidence |
| `trend_spotter` | Analysis | `anthropic/claude-sonnet-4-6` | Identifies directional trends and temporal momentum |
| `competitive_mapper` | Analysis | `anthropic/claude-sonnet-4-6` | Maps ecosystem entities and relationships |
| `report_writer` | Output | `anthropic/claude-sonnet-4-6` | Writes technical + executive markdown reports |
| `citation_manager` | Output | `anthropic/claude-sonnet-4-6` | Adds inline citations and final references |

## Example Topics
- `Current state of WebAssembly runtimes in 2025`
- `LangGraph vs CrewAI vs AutoGen: a technical comparison`
- `How are frontier AI labs approaching test-time compute?`
- `Rust adoption in production systems: trends and tradeoffs`
