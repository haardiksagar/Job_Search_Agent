# Job Search Agent (Remotive + LangGraph)

A modular Job Search Agent built with **Python**, **LangChain**, **LangGraph**, and **Pydantic**, powered by the free, no-API-key **Remotive Public Jobs API**.

## Features

- **Zero-config job fetching** (`src/job_agent/remotive_client.py`): Standalone Python script & CLI querying `https://remotive.com/api/remote-jobs` with no API key required.
- **LangChain Tool** (`src/job_agent/tools.py`): `@tool("search_remotive_jobs")` wrapping the Remotive client with Pydantic input validation.
- **LangGraph Workflow** (`src/job_agent/graph.py`):
  - Core 3-node pipeline (`fetch_jobs` -> `analyze_jobs` -> `generate_report`).
  - Conditional routing & retry logic (`retry_or_relax` node drops restrictive category filters or backs off on transient errors).
  - Human-in-the-loop review via `interrupt()` and `Command(resume=...)` (`approve`, `refine`, `cancel`).
  - Checkpointing via `MemorySaver` and `thread_id` configuration.
- **Salary & Skill Analysis** (`src/job_agent/analysis.py`): Parses free-text salary ranges into min/max/mean/median stats and extracts skill frequencies across tags, titles, and descriptions.
- **Pydantic Validation & Reporting** (`src/job_agent/models.py`, `src/job_agent/report.py`): Strict Pydantic v2 schemas and Markdown report generation with Remotive attribution links.

## Workflow

```mermaid
flowchart TD
    A["User Request (React UI / CLI)"] --> B["START -> assess_clarity_node"]
    B --> C{"route_after_clarity"}

    C -- "GROQ_API_KEY missing / error" --> H["generate_report_node"]
    C -- "is_clear = False (ambiguous)" --> D["clarify_user_node: interrupt()"]
    D -- "Command(resume=answer)" --> E["fetch_jobs_node (Groq bind_tools)"]
    D -- "action = cancel" --> H

    C -- "is_clear = True (clear)" --> E
    E --> F{"should_retry_or_proceed"}

    F -- "Too few jobs or error (retry < 2)" --> G["broaden_search_node (relax category)"]
    G --> E

    F -- "Enough jobs (or retries exhausted)" --> I["analyze_jobs_node (Pydantic + stats)"]
    F -- "0 jobs after retries / fatal error" --> H

    I --> H["generate_report_node (Groq MarketBrief + Markdown)"]
    H --> J["END -> JSON & Markdown Output"]
```

## Setup

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Usage

Run the standalone Remotive fetcher:

```powershell
.\.venv\Scripts\python.exe -m job_agent.remotive_client --search python --limit 5
```

Run the interactive LangGraph agent:

```powershell
$env:PYTHONPATH = "src"
.\.venv\Scripts\python.exe -m job_agent.main --search python --limit 10
```

Auto-approve the human review step and save the report:

```powershell
$env:PYTHONPATH = "src"
.\.venv\Scripts\python.exe -m job_agent.main --search python --limit 10 --yes --out report.md
```

## Running Tests

```powershell
.\.venv\Scripts\pytest.exe -v
```

## Web UI (FastAPI + TypeScript Frontend)

1. Start the FastAPI backend (port `8000`):

```powershell
$env:PYTHONPATH = "src"
.\.venv\Scripts\uvicorn.exe job_agent.api:app --reload --port 8000
```

2. In a second terminal, install frontend dependencies (first time only) and start the Vite TypeScript dev server (port `5173`):

```powershell
cd frontend
npm install
npm run dev
```

3. Open `http://localhost:5173` in your browser.
