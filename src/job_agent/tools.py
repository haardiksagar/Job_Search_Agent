"""LangChain tools wrapping the Remotive job fetcher."""

from __future__ import annotations

from typing import Any

from langchain_core.tools import tool
from pydantic import BaseModel, Field

from job_agent.remotive_client import (
    RemotiveAPIError,
    fetch_arbeitnow_jobs,
    fetch_jobs,
)


class SearchRemotiveJobsInput(BaseModel):
    """Input schema for the Remotive job search tool."""

    search: str = Field(
        default="python",#if the user doesn't type anything so python be default will type "python"(this could be anything like "Java") in the search bar
        description="Keyword to search in job titles and descriptions (e.g. 'python', 'langgraph').",
    )
    category: str | None = Field(
        default=None,
        description="Optional Remotive category slug (e.g. 'software-dev', 'data').",
    )
    limit: int = Field(
        default=20,
        ge=1,
        le=100,
        description="Maximum number of job listings to return (1-100).",
    )


@tool("search_remotive_jobs", args_schema=SearchRemotiveJobsInput)
def search_remotive_jobs(
    search: str = "python",
    category: str | None = None,
    limit: int = 20,
) -> dict[str, Any]:
    """Search remote job listings from the Remotive public API without an API key."""
    try:
        jobs = fetch_jobs(search=search, category=category, limit=limit)
        if not jobs and search and search.strip():
            # Remotive's public API returns a small fixed sample; supplement from Arbeitnow.
            jobs = fetch_arbeitnow_jobs(search=search, limit=limit)
        return {
            "ok": True,
            "count": len(jobs),
            "jobs": jobs,
            "error": None,
        }
    except RemotiveAPIError as exc:
        return {
            "ok": False,
            "count": 0,
            "jobs": [],
            "error": str(exc),
        }
