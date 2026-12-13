"""LangGraph workflow for fetching, analyzing, and reporting remote jobs."""

from __future__ import annotations

import time
import uuid
from typing import Any, Literal, TypedDict

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from job_agent.analysis import analyze_jobs, validate_jobs
from job_agent.config import DEFAULT_CONFIG
from job_agent.models import AnalysisSummary, JobListing
from job_agent.report import build_report, render_markdown_report
from job_agent.tools import search_remotive_jobs


class JobSearchState(TypedDict, total=False):
    """State passed between nodes in the Job Search LangGraph."""

    search: str
    category: str | None
    limit: int
    extra_skills: list[str]
    retry_count: int
    max_retries: int
    retry_backoff_seconds: float
    raw_jobs: list[dict[str, Any]]
    validated_jobs: list[dict[str, Any]]
    analysis: dict[str, Any]
    report_model: dict[str, Any]
    report: str
    error: str | None


def fetch_jobs_node(state: JobSearchState) -> dict[str, Any]:
    """Node 1: Fetch job listings using the Remotive LangChain tool."""
    result = search_remotive_jobs.invoke(
        {
            "search": state.get("search", "python"),
            "category": state.get("category"),
            "limit": state.get("limit", DEFAULT_CONFIG.default_limit),
        }
    )
    return {
        "raw_jobs": result.get("jobs", []),
        "error": result.get("error"),
    }


def retry_or_relax_node(state: JobSearchState) -> dict[str, Any]:
    """Retry node: increments retry_count, backs off on errors, or relaxes category filter."""
    next_retry = state.get("retry_count", 0) + 1
    backoff = state.get("retry_backoff_seconds", DEFAULT_CONFIG.retry_backoff_seconds)
    if state.get("error") and backoff > 0:
        time.sleep(backoff * next_retry)

    updates: dict[str, Any] = {"retry_count": next_retry, "error": None}
    # If zero jobs were returned with a category filter, broaden the search by dropping category.
    if not state.get("raw_jobs") and state.get("category"):
        updates["category"] = None
    return updates


def should_retry_or_proceed(state: JobSearchState) -> Literal["retry", "human_review", "report"]:
    """Conditional edge router after fetch_jobs."""
    jobs = state.get("raw_jobs") or []
    error = state.get("error")
    if jobs and not error:
        return "human_review"

    retry_count = state.get("retry_count", 0)
    max_retries = state.get("max_retries", DEFAULT_CONFIG.max_retries)
    if retry_count < max_retries:
        return "retry"
    return "report"


def human_review_node(state: JobSearchState) -> Command[Literal["analyze_jobs", "fetch_jobs", "generate_report"]]:
    """Pause execution with interrupt() so the user can approve or refine the search."""
    jobs = state.get("raw_jobs") or []
    decision = interrupt(
        {
            "message": f"Found {len(jobs)} jobs for '{state.get('search', 'python')}'. Approve or refine?",
            "search": state.get("search", "python"),
            "category": state.get("category"),
            "jobs_found": len(jobs),
            "sample_titles": [
                f"{j.get('title', 'Untitled')} @ {j.get('company_name', 'Unknown')}"
                for j in jobs[:5]
            ],
            "options": ["approve", "refine", "cancel"],
        }
    )

    if isinstance(decision, str):
        action = decision.strip().lower()
        payload: dict[str, Any] = {}
    elif isinstance(decision, dict):
        action = str(decision.get("action", "approve")).strip().lower()
        payload = decision
    else:
        action = "approve"
        payload = {}

    if action == "refine":
        updates: dict[str, Any] = {"retry_count": 0, "error": None}
        if "search" in payload and payload["search"]:
            updates["search"] = str(payload["search"])
        if "category" in payload:
            updates["category"] = payload["category"]
        if "limit" in payload and payload["limit"]:
            updates["limit"] = int(payload["limit"])
        return Command(goto="fetch_jobs", update=updates)

    if action == "cancel":
        return Command(
            goto="generate_report",
            update={"error": "Search cancelled by user during review."},
        )

    return Command(goto="analyze_jobs")


def analyze_jobs_node(state: JobSearchState) -> dict[str, Any]:
    """Node 2: Validate raw jobs with Pydantic and run salary & skill analysis."""
    validated = validate_jobs(state.get("raw_jobs") or [])
    summary = analyze_jobs(validated, extra_skills=state.get("extra_skills"))
    return {
        "validated_jobs": [job.model_dump() for job in validated],
        "analysis": summary.model_dump(),
    }


def generate_report_node(state: JobSearchState) -> dict[str, Any]:
    """Node 3: Build a Pydantic-validated JobSearchReport and render Markdown."""
    validated_dicts = state.get("validated_jobs") or []
    jobs = [JobListing.model_validate(j) for j in validated_dicts]

    analysis_dict = state.get("analysis")
    if analysis_dict:
        summary = AnalysisSummary.model_validate(analysis_dict)
    else:
        summary = analyze_jobs(jobs)

    report_obj = build_report(
        query=state.get("search", "python"),
        jobs=jobs,
        summary=summary,
        category=state.get("category"),
        error=state.get("error"),
    )
    return {
        "report_model": report_obj.model_dump(),
        "report": render_markdown_report(report_obj),
    }


def make_thread_config(thread_id: str | None = None) -> dict[str, Any]:
    """Create a LangGraph RunnableConfig with a thread_id for checkpointing."""
    return {"configurable": {"thread_id": thread_id or str(uuid.uuid4())}}


def build_graph(checkpointer: BaseCheckpointSaver | None = None):
    """Build and compile the Job Search LangGraph with checkpointing.

    Args:
        checkpointer: Optional LangGraph checkpointer. Defaults to an in-memory ``MemorySaver``.
    """
    builder = StateGraph(JobSearchState)
    builder.add_node("fetch_jobs", fetch_jobs_node)
    builder.add_node("retry_or_relax", retry_or_relax_node)
    builder.add_node("human_review", human_review_node)
    builder.add_node("analyze_jobs", analyze_jobs_node)
    builder.add_node("generate_report", generate_report_node)

    builder.add_edge(START, "fetch_jobs")
    builder.add_conditional_edges(
        "fetch_jobs",
        should_retry_or_proceed,
        {
            "retry": "retry_or_relax",
            "human_review": "human_review",
            "report": "generate_report",
        },
    )
    builder.add_edge("retry_or_relax", "fetch_jobs")
    builder.add_edge("analyze_jobs", "generate_report")
    builder.add_edge("generate_report", END)

    return builder.compile(checkpointer=checkpointer or MemorySaver())
