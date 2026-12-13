"""LangGraph workflow for fetching, analyzing, and reporting remote jobs."""

from __future__ import annotations

from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from job_agent.tools import search_remotive_jobs


class JobSearchState(TypedDict, total=False):
    """State passed between nodes in the Job Search LangGraph."""

    search: str
    category: str | None
    limit: int
    raw_jobs: list[dict[str, Any]]
    analysis: dict[str, Any]
    report: str
    error: str | None


def fetch_jobs_node(state: JobSearchState) -> dict[str, Any]:
    """Node 1: Fetch job listings using the Remotive LangChain tool."""
    result = search_remotive_jobs.invoke(
        {
            "search": state.get("search", "python"),
            "category": state.get("category"),
            "limit": state.get("limit", 20),
        }
    )
    return {
        "raw_jobs": result.get("jobs", []),
        "error": result.get("error"),
    }


def analyze_jobs_node(state: JobSearchState) -> dict[str, Any]:
    """Node 2: Summarize fetched job listings."""
    jobs = state.get("raw_jobs", [])
    companies = sorted({j.get("company_name", "Unknown") for j in jobs if j.get("company_name")})
    return {
        "analysis": {
            "total_jobs": len(jobs),
            "unique_companies": len(companies),
            "sample_titles": [j.get("title", "Untitled") for j in jobs[:5]],
        }
    }


def generate_report_node(state: JobSearchState) -> dict[str, Any]:
    """Node 3: Generate a readable report from the analysis."""
    if state.get("error"):
        return {"report": f"# Job Search Report\n\nFailed to fetch jobs: {state['error']}"}

    analysis = state.get("analysis", {})
    lines = [
        f"# Job Search Report: {state.get('search', 'python')}",
        f"- Total jobs found: {analysis.get('total_jobs', 0)}",
        f"- Unique companies: {analysis.get('unique_companies', 0)}",
        "",
        "## Sample Roles",
    ]
    for title in analysis.get("sample_titles", []):
        lines.append(f"- {title}")
    return {"report": "\n".join(lines)}


def build_graph():
    """Build and compile the basic three-node Job Search LangGraph."""
    builder = StateGraph(JobSearchState)
    builder.add_node("fetch_jobs", fetch_jobs_node)
    builder.add_node("analyze_jobs", analyze_jobs_node)
    builder.add_node("generate_report", generate_report_node)

    builder.add_edge(START, "fetch_jobs")
    builder.add_edge("fetch_jobs", "analyze_jobs")
    builder.add_edge("analyze_jobs", "generate_report")
    builder.add_edge("generate_report", END)

    return builder.compile()
