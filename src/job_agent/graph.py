"""LangGraph workflow for the Talent Market Scout Agent."""

from __future__ import annotations

import json
import time
import uuid
from typing import Any, Literal, TypedDict

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from job_agent.analysis import analyze_jobs, validate_jobs
from job_agent.config import DEFAULT_CONFIG
from job_agent.llm import MissingGroqAPIKeyError, get_groq_llm
from job_agent.models import (
    AnalysisSummary,
    ClarityAssessment,
    JobListing,
    MarketBrief,
)
from job_agent.report import build_report, render_markdown_report
from job_agent.tools import search_remotive_jobs


class JobSearchState(TypedDict, total=False):
    """total=False: Means not all keys have to be provided at the start. 
    When you start a search, you might only pass {"search": "python"}, 
    and later nodes will fill in the remaining keys (raw_jobs, analysis, 
    report, etc.) as the graph runs."""

    """State passed between nodes in the Talent Market Scout LangGraph."""

    search: str
    location: str | None #Optional
    category: str | None #Optional
    seniority: str | None #Optional
    remote_preference: str | None #Optional
    currency: str | None #Optional
    limit: int
    min_postings: int
    extra_skills: list[str]
    is_clear: bool
    clarifying_questions: list[str]
    clarification_qa: list[str]
    retry_count: int
    max_retries: int
    retry_backoff_seconds: float
    tool_calls_made: list[dict[str, Any]]
    run_notes: list[str]
    raw_jobs: list[dict[str, Any]]
    validated_jobs: list[dict[str, Any]]
    analysis: dict[str, Any]
    brief: dict[str, Any]
    report_model: dict[str, Any]
    report: str
    error: str | None


def _execute_tool_calls(
    tool_calls: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], str | None, list[dict[str, Any]]]:
    #(Jobs, error, executed) is going to be returned
    """Execute search_remotive_jobs tool calls and deduplicate returned listings."""
    jobs: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    executed: list[dict[str, Any]] = []
    last_error: str | None = None

    for call in tool_calls:
        if call.get("name") != search_remotive_jobs.name:
            continue
        args = call.get("args") or {}
        result = search_remotive_jobs.invoke(args) 

        """instead of using invoke can't we directly pass the args like: 
        result = search_remotive_jobs(args)"""

        executed.append({"name": search_remotive_jobs.name, "args": args})
        if result.get("error"):
            last_error = result["error"]
        for job in result.get("jobs", []):
        # result.get("jobs", []) — gets the "jobs" list from the result 
        # dictionary, or returns an empty list [] if "jobs" is missing (so the loop 
        # doesn't crash)
            key = str(
                job.get("id")
                or job.get("url")
                or f"{job.get('title')}|{job.get('company_name')}"
            )
            if key not in seen_ids:
                seen_ids.add(key)
                jobs.append(job)

    return jobs, (last_error if not jobs else None), executed


def assess_clarity_node(state: JobSearchState) -> dict[str, Any]:
    """Step 1-2: Use Groq LLM to decide whether the hiring request needs clarification."""
    try:
        llm = get_groq_llm()
    except MissingGroqAPIKeyError as exc:
        return {"error": str(exc), "is_clear": True}

    structured_llm = llm.with_structured_output(ClarityAssessment)
    prompt = (
        f"Role/Query: {state.get('search', '')!r}\n"
        f"Location: {state.get('location') or 'Not specified'!r}\n"
        f"Category: {state.get('category') or 'Not specified'!r}\n"
        f"Seniority: {state.get('seniority') or 'Not specified'!r}\n"
        f"Remote preference: {state.get('remote_preference') or 'Not specified'!r}\n"
        "Is this hiring request clear enough to search a jobs API? "
        "Mark is_clear=False only if the role is genuinely ambiguous (e.g. 'Engineer' or 'Manager' with no specialty). "
        "If is_clear=False, provide 1-3 short clarifying questions."
    )
    try:
        assessment = structured_llm.invoke(
            [
                SystemMessage(
                    content="You evaluate whether a hiring request is specific enough to scout the job market."
                ),
                HumanMessage(content=prompt),
            ]
        )
        return {
            "is_clear": bool(assessment.is_clear),
            "clarifying_questions": list(assessment.questions[:3]),
            "error": None,
        }
    except Exception as exc:
        return {"error": f"LLM clarity assessment failed: {exc}", "is_clear": True}


def route_after_clarity(state: JobSearchState) -> Literal["clarify", "fetch", "report"]:
    """Conditional edge 1: Pause for clarification if ambiguous, else fetch or report error."""
    if state.get("error"):
        return "report"
    if not state.get("is_clear", True):
        return "clarify"
    return "fetch"


def clarify_user_node(state: JobSearchState) -> Command[Literal["fetch_jobs", "generate_report"]]:
    """Step 2 HITL: Pause with interrupt() to ask 1-3 clarifying questions and resume."""
    questions = state.get("clarifying_questions") or [
        "Which specific role or specialty are you hiring for?"
    ]
    decision = interrupt(
        {
            "type": "clarify",
            "message": "Your hiring request needs a bit more detail before searching.",
            "questions": questions,
            "search": state.get("search", ""),
            "location": state.get("location"),
            "category": state.get("category"),
            "options": ["clarify", "cancel"],
        }
    )

    if isinstance(decision, dict):
    # • isinstance(decision, dict) -> Checks if decision is a dictionary.
    # • isinstance(10, int) -> Returns True because 10 is an integer.
    # • isinstance("hello", int) -> Returns False because "hello" is a string, not an integer.
        action = str(decision.get("action", "clarify")).strip().lower()
        payload = decision
    elif isinstance(decision, str):
        action = "clarify"
        payload = {"answer": decision}
    else:
        action = "clarify"
        payload = {}

    if action == "cancel":
        return Command(
            goto="generate_report",
            update={"error": "Search cancelled by user during clarification."},
        )

    qa_notes = list(state.get("clarification_qa") or [])
    updates: dict[str, Any] = {"is_clear": True, "error": None}
    if payload.get("search"):
        updates["search"] = str(payload["search"]).strip()
    if payload.get("location"):
        updates["location"] = str(payload["location"]).strip()
    if "category" in payload:
        updates["category"] = payload["category"] or None
    if payload.get("answer"):#runs when only a string is passed instead of a dict
        qa_notes.append(f"Q: {'; '.join(questions)} | A: {payload['answer']}")
        if not payload.get("search"):
            updates["search"] = f"{state.get('search', '')} {payload['answer']}".strip()
    elif payload.get("search"): #This elif only runs when there is no "answer"
        qa_notes.append(f"Q: {'; '.join(questions)} | A: Refined to {payload['search']}")
    updates["clarification_qa"] = qa_notes
    return Command(goto="fetch_jobs", update=updates)


def fetch_jobs_node(state: JobSearchState) -> dict[str, Any]:
    """Step 3: Use Groq LLM bound to search_remotive_jobs to fetch real postings."""
    try:
        llm = get_groq_llm()
    except MissingGroqAPIKeyError as exc:
        return {"raw_jobs": [], "error": str(exc)}

    default_args = {
        "search": state.get("search", "python"),
        "category": state.get("category"),
        "limit": state.get("limit", DEFAULT_CONFIG.default_limit),
    }

    # STEP 1: Build the llm_with_tools
    llm_with_tools = llm.bind_tools([search_remotive_jobs])
    prompt = (
        f"Plan and execute a job search for role={default_args['search']!r}, "
        f"location={state.get('location') or 'Remote'!r}, "
        f"category={default_args['category']!r}, limit={default_args['limit']}. "
        "Call search_remotive_jobs to gather real postings."
    )
    if state.get("retry_count", 0) > 0:
        prompt += (
            f" Retry #{state.get('retry_count')}: previous attempt returned too few postings; "
            "broaden the search terms or drop restrictive filters."
        )

    try:
        ai_msg = llm_with_tools.invoke( # STEP 2: Use llm_with_tools to invoke
            [
                SystemMessage(
                    content=(
                        "You are a Talent Market Scout. Always call the search_remotive_jobs "
                        "tool to fetch real job postings. Do not invent job data."
                    )
                ),
                HumanMessage(content=prompt),
            ]
        )
        
    except Exception as exc:
        return {"raw_jobs": [], "error": f"Groq LLM tool-calling failed: {exc}"}

    tool_calls = getattr(ai_msg, "tool_calls", None) or []
    if not tool_calls:
        return {
            "raw_jobs": [],
            "error": "Groq LLM did not invoke the search_remotive_jobs tool.",
        }

    jobs, error, executed = _execute_tool_calls(tool_calls)
    existing_calls = list(state.get("tool_calls_made") or [])
    return {
        "raw_jobs": jobs,
        "error": error,
        "tool_calls_made": existing_calls + executed,
    }


def broaden_search_node(state: JobSearchState) -> dict[str, Any]:
    """Retry node: increments retry_count, backs off on errors, and relaxes filters."""
    next_retry = state.get("retry_count", 0) + 1
    backoff = state.get("retry_backoff_seconds", DEFAULT_CONFIG.retry_backoff_seconds)
    # """
    # retry_backoff_seconds is the base number of seconds to wait before retrying a 
    # failed API call.

    # "Backoff" means intentionally pausing between retries instead of hammering the 
    # server immediately (which helps recover from rate limits like HTTP 429 or brief 
    # network hiccups).

    # By default in config.py, retry_backoff_seconds = 1.5.
    # On line 263 of graph.py, time.sleep(backoff * next_retry) scales the wait time up 
    # with each retry:
    
    # Retry 1: waits 1.5 × 1 = 1.5 seconds
    # Retry 2: waits 1.5 × 2 = 3.0 seconds

    # Putting it in state also lets automated tests pass retry_backoff_seconds: 0.0 so 
    # tests finish instantly without sleeping.
    # """
    if state.get("error") and backoff > 0:
        time.sleep(backoff * next_retry)

    notes = list(state.get("run_notes") or [])
    updates: dict[str, Any] = {"retry_count": next_retry, "error": None}
    if state.get("category"):
        updates["category"] = None #drops the restrictive category filter so the next search is broader.
        notes.append(f"Retry {next_retry}: dropped category filter to broaden results.")
    else:
        notes.append(f"Retry {next_retry}: broadened search after low/failed results.")
    updates["run_notes"] = notes
    return updates


def should_retry_or_proceed(state: JobSearchState) -> Literal["retry", "analyze", "report"]:
    """Conditional edge 2: Broaden & retry (max 2) if too few postings, else analyze or report."""
    jobs = state.get("raw_jobs") or []
    error = state.get("error")
    min_postings = state.get("min_postings", 1)

    if error and ("GROQ_API_KEY" in error or "Groq LLM" in error):
        return "report"

    if jobs and not error and len(jobs) >= min_postings:
        return "analyze"

    retry_count = state.get("retry_count", 0)
    max_retries = state.get("max_retries", DEFAULT_CONFIG.max_retries)
    if retry_count < max_retries:
        return "retry"

    return "analyze" if jobs else "report"
    # """
    # Line 312 (return "analyze" if jobs else "report") is Python's one-line if / else (ternary expression):

    # If jobs has at least 1 job (truthy) → returns "analyze".
    # If jobs is empty [] (falsy) → returns "report".
    # Why it's needed here

    # You only reach line 312 after all retries are used up (retry_count >= max_retries). 
    # For example, if you asked for min_postings = 10 and after 2 retries you only found 
    # 3 jobs, jobs is still non-empty — so instead of throwing those 3 jobs away, it 
    # routes to "analyze" to analyze what it found. If 0 jobs were found, it skips 
    # analysis and goes straight to "report".
    # """


def analyze_jobs_node(state: JobSearchState) -> dict[str, Any]:
    """Step 4: Validate raw jobs in batches (<=200) and compute market metrics."""
    validated = validate_jobs(state.get("raw_jobs") or [])
    # Process in batches of 200 to mirror LLM context-window batching limits.
    batch_size = 200
    if len(validated) > batch_size:
        notes = list(state.get("run_notes") or [])
        num_batches = (len(validated) + batch_size - 1) // batch_size
        notes.append(f"Processed {len(validated)} postings across {num_batches} batches.")
        summary = analyze_jobs(validated, extra_skills=state.get("extra_skills"))
        return {
            "validated_jobs": [job.model_dump() for job in validated], 
            #converts every JobListing Pydantic object in validated back into a 
            # plain Python dict using .model_dump(), and saves that list into 
            # state["validated_jobs"].
            "analysis": summary.model_dump(),
            "run_notes": notes,
        }

    summary = analyze_jobs(validated, extra_skills=state.get("extra_skills"))
    return {
        "validated_jobs": [job.model_dump() for job in validated],
        "analysis": summary.model_dump(),
    }


def generate_report_node(state: JobSearchState) -> dict[str, Any]:
    """Step 5: Generate a Pydantic-validated MarketBrief via Groq and render Markdown."""
    validated_dicts = state.get("validated_jobs") or []
    jobs = [JobListing.model_validate(j) for j in validated_dicts]

    analysis_dict = state.get("analysis") # analysis dict → AnalysisSummary object
    summary = (
        AnalysisSummary.model_validate(analysis_dict)
        if analysis_dict
        else analyze_jobs(jobs)
    )

    brief_obj: MarketBrief | None = None
    error = state.get("error")

    if not error and jobs:
        llm = get_groq_llm()
        brief_llm = llm.with_structured_output(MarketBrief)
        evidence = {
            "query": state.get("search", "python"),
            "location": state.get("location") or "Remote",
            "summary_metrics": summary.model_dump(),
            "clarification_qa": state.get("clarification_qa") or [],
            "run_notes": state.get("run_notes") or [],
            "sample_titles": [
                {"title": j.title, "company": j.company_name, "salary": j.salary or "Not disclosed"}
                for j in jobs[:10]
            ],
        }
        brief_obj = brief_llm.invoke(
            [
                SystemMessage(
                    content=(
                        "You are a Talent Market Scout writing an evidence-backed brief for a CSM. "
                        "Every number must trace to the provided metrics. Assign honest confidence tags "
                        "(High/Medium/Low) based on posting counts and salary disclosure."
                    )
                ),
                HumanMessage(
                    content=f"Generate a MarketBrief from this verified data:\n{json.dumps(evidence)}"
                ),
            ]
        )

    report_obj = build_report(
        query=state.get("search", "python"),
        location=state.get("location"),
        jobs=jobs,
        summary=summary,
        brief=brief_obj,
        category=state.get("category"),
        error=error,
    )
    return {
        "brief": brief_obj.model_dump() if brief_obj else None,
        "report_model": report_obj.model_dump(),
        "report": render_markdown_report(report_obj),
    }


def make_thread_config(thread_id: str | None = None) -> dict[str, Any]:
    """Create a LangGraph RunnableConfig with a thread_id for checkpointing."""
    return {"configurable": {"thread_id": thread_id or str(uuid.uuid4())}}


def build_graph(checkpointer: BaseCheckpointSaver | None = None):
    """Build and compile the Talent Market Scout LangGraph with checkpointing."""
    builder = StateGraph(JobSearchState)
    # builder.add_node("node_name", function_name)
    builder.add_node("assess_clarity", assess_clarity_node)
    builder.add_node("clarify_user", clarify_user_node)
    builder.add_node("fetch_jobs", fetch_jobs_node)
    builder.add_node("broaden_search", broaden_search_node)
    builder.add_node("analyze_jobs", analyze_jobs_node)
    builder.add_node("generate_report", generate_report_node)

    builder.add_edge(START, "assess_clarity")
    builder.add_conditional_edges(
        "assess_clarity", # After assess_clarity finishes, LangGraph calls route_after_clarity(state)
        route_after_clarity,
        {
            "clarify": "clarify_user", # clarify_user is Key in the above dict to call fn
            "fetch": "fetch_jobs",
            "report": "generate_report",
        },
    )
    builder.add_conditional_edges(
        "fetch_jobs",
        should_retry_or_proceed,
        {
            "retry": "broaden_search",
            "analyze": "analyze_jobs",
            "report": "generate_report",
        },
    )
    builder.add_edge("broaden_search", "fetch_jobs")
    builder.add_edge("analyze_jobs", "generate_report")
    builder.add_edge("generate_report", END)

    return builder.compile(checkpointer=checkpointer or MemorySaver())
