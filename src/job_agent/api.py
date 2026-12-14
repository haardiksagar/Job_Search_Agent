"""FastAPI server exposing the Remotive LangGraph Job Search Agent."""

from __future__ import annotations

import uuid
from typing import Any, Literal

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command
from pydantic import BaseModel, Field

from job_agent.graph import build_graph, make_thread_config
from job_agent.remotive_client import RemotiveAPIError, fetch_categories

app = FastAPI(title="Job Search Agent API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Shared checkpointer so interrupted threads can be resumed across HTTP requests.
_CHECKPOINTER = MemorySaver()
_GRAPH = build_graph(checkpointer=_CHECKPOINTER)


class SearchRequest(BaseModel):
    """Request payload to start a new job search graph run."""

    search: str = Field(default="python", min_length=1)
    location: str | None = None
    category: str | None = None
    limit: int = Field(default=20, ge=1, le=100)
    thread_id: str | None = None


class ResumeRequest(BaseModel):
    """Request payload to resume an interrupted job search thread."""

    thread_id: str = Field(..., min_length=1)
    action: Literal["clarify", "approve", "refine", "cancel"] = "clarify"
    answer: str | None = None
    search: str | None = None
    location: str | None = None
    category: str | None = None
    limit: int | None = Field(default=None, ge=1, le=100)


class SearchResponse(BaseModel):
    """Response returned from /api/search and /api/search/resume."""

    status: Literal["interrupted", "completed"]
    thread_id: str
    interrupt_payload: dict[str, Any] | None = None
    report_model: dict[str, Any] | None = None
    report_markdown: str | None = None


def _format_graph_result(thread_id: str, result: dict[str, Any]) -> SearchResponse:
    interrupts = result.get("__interrupt__")
    if interrupts:
        first = interrupts[0]
        payload = getattr(first, "value", first)
        return SearchResponse(
            status="interrupted",
            thread_id=thread_id,
            interrupt_payload=payload if isinstance(payload, dict) else {"message": str(payload)},
        )

    return SearchResponse(
        status="completed",
        thread_id=thread_id,
        report_model=result.get("report_model"),
        report_markdown=result.get("report"),
    )


@app.get("/api/health")
def health_check() -> dict[str, str]:
    """Simple health check endpoint."""
    return {"status": "ok"}


@app.get("/api/categories")
def list_categories() -> dict[str, Any]:
    """Return available Remotive job categories."""
    try:
        categories = fetch_categories()
        return {"categories": categories, "error": None}
    except RemotiveAPIError as exc:
        return {"categories": [], "error": str(exc)}


@app.post("/api/search", response_model=SearchResponse)
def start_search(req: SearchRequest) -> SearchResponse:
    """Start a new LangGraph job search run."""
    thread_id = req.thread_id or str(uuid.uuid4())
    config = make_thread_config(thread_id)
    initial_state: dict[str, Any] = {
        "search": req.search.strip(),
        "location": req.location.strip() if req.location else None,
        "category": req.category.strip() if req.category else None,
        "limit": req.limit,
        "retry_count": 0,
    }
    result = _GRAPH.invoke(initial_state, config=config)
    return _format_graph_result(thread_id, result)


@app.post("/api/search/resume", response_model=SearchResponse)
def resume_search(req: ResumeRequest) -> SearchResponse:
    """Resume an interrupted LangGraph thread via Command(resume=...)."""
    config = make_thread_config(req.thread_id)
    resume_payload: dict[str, Any] = {"action": req.action}
    if req.answer:
        resume_payload["answer"] = req.answer.strip()
    if req.search:
        resume_payload["search"] = req.search.strip()
    if req.location:
        resume_payload["location"] = req.location.strip()
    if req.category is not None:
        resume_payload["category"] = req.category.strip() or None
    if req.limit is not None:
        resume_payload["limit"] = req.limit

    result = _GRAPH.invoke(Command(resume=resume_payload), config=config)
    return _format_graph_result(req.thread_id, result)
