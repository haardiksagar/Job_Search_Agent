"""Integration tests for LangGraph routing, retries, interrupt, and checkpointing."""

from unittest.mock import patch

from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command

from job_agent.graph import build_graph, make_thread_config
from job_agent.remotive_client import RemotiveAPIError


def _sample_jobs(title: str = "Python AI Engineer"):
    return [
        {
            "id": 101,
            "title": title,
            "company_name": "Acme AI",
            "salary": "$130,000 - $150,000",
            "description": "<p>Python, LangGraph, and Docker</p>",
            "tags": ["Python", "LangGraph"],
            "url": "https://remotive.com/remote-jobs/101",
        }
    ]


def test_graph_interrupt_approve_and_checkpointing():
    checkpointer = MemorySaver()
    graph = build_graph(checkpointer=checkpointer)
    config = make_thread_config("test-thread-approve")

    with patch("job_agent.tools.fetch_jobs", return_value=_sample_jobs()):
        interrupted = graph.invoke(
            {"search": "python", "limit": 5, "retry_backoff_seconds": 0.0},
            config=config,
        )

        assert "__interrupt__" in interrupted
        snapshot = graph.get_state(config)
        assert snapshot.values["search"] == "python"
        assert len(snapshot.values["raw_jobs"]) == 1

        final_state = graph.invoke(Command(resume={"action": "approve"}), config=config)

    assert "report" in final_state
    assert "Python AI Engineer" in final_state["report"]
    assert final_state["analysis"]["salary_stats"]["disclosed_count"] == 1
    assert final_state["report_model"]["query"] == "python"


def test_graph_interrupt_refine_updates_query_and_refetches():
    graph = build_graph()
    config = make_thread_config("test-thread-refine")

    with patch(
        "job_agent.tools.fetch_jobs",
        side_effect=[_sample_jobs("Junior Python"), _sample_jobs("LangGraph Architect")],
    ) as mock_fetch:
        first_pause = graph.invoke(
            {"search": "python", "limit": 5, "retry_backoff_seconds": 0.0},
            config=config,
        )
        assert "__interrupt__" in first_pause

        second_pause = graph.invoke(
            Command(resume={"action": "refine", "search": "langgraph"}),
            config=config,
        )
        assert "__interrupt__" in second_pause

        final_state = graph.invoke(Command(resume={"action": "approve"}), config=config)

    assert mock_fetch.call_count == 2
    assert "LangGraph Architect" in final_state["report"]


def test_graph_conditional_retry_relaxes_category_on_empty_results():
    graph = build_graph()
    config = make_thread_config("test-thread-retry")

    with patch(
        "job_agent.tools.fetch_jobs",
        side_effect=[[], _sample_jobs("Relaxed Search Role")],
    ) as mock_fetch:
        paused = graph.invoke(
            {
                "search": "python",
                "category": "niche-category",
                "max_retries": 2,
                "retry_backoff_seconds": 0.0,
            },
            config=config,
        )
        assert "__interrupt__" in paused
        final_state = graph.invoke(Command(resume={"action": "approve"}), config=config)

    assert mock_fetch.call_count == 2
    assert final_state["retry_count"] == 1
    assert final_state["category"] is None
    assert "Relaxed Search Role" in final_state["report"]


def test_graph_max_retries_exhausted_on_error():
    graph = build_graph()
    config = make_thread_config("test-thread-error")

    with patch(
        "job_agent.tools.fetch_jobs",
        side_effect=RemotiveAPIError("HTTP 429 rate limit"),
    ) as mock_fetch:
        final_state = graph.invoke(
            {
                "search": "python",
                "max_retries": 1,
                "retry_backoff_seconds": 0.0,
            },
            config=config,
        )

    assert mock_fetch.call_count == 2
    assert final_state["retry_count"] == 1
    assert "HTTP 429 rate limit" in final_state["report"]
