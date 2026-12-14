"""Integration tests for the Talent Market Scout LangGraph workflow."""

from unittest.mock import patch

from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command

from job_agent.graph import build_graph, make_thread_config
from job_agent.models import (
    BriefRecommendations,
    ClarityAssessment,
    HiringOutlook,
    MarketBrief,
    MarketInsight,
)
from job_agent.remotive_client import RemotiveAPIError


def _sample_jobs(title: str = "Python AI Engineer"):
    return [
        {
            "id": 101,
            "title": title,
            "company_name": "Acme AI",
            "salary": "$130,000 - $150,000",
            "description": "<p>Python, LangGraph, Postgres, and Docker</p>",
            "tags": ["Python", "LangGraph"],
            "url": "https://remotive.com/remote-jobs/101",
        }
    ]


class _FakeAIMessage:
    def __init__(self, search: str = "python", category: str | None = None):
        self.tool_calls = [
            {
                "name": "search_remotive_jobs",
                "args": {"search": search, "category": category, "limit": 5},
                "id": "call_1",
            }
        ]


class _FakeStructuredLLM:
    def __init__(self, schema, is_clear: bool = True, questions=None):
        self.schema = schema
        self.is_clear = is_clear
        self.questions = questions or ["Which engineering discipline (software, civil, mechanical)?"]

    def invoke(self, _messages):
        if self.schema is ClarityAssessment:
            return ClarityAssessment(
                is_clear=self.is_clear,
                questions=[] if self.is_clear else self.questions,
                reason="Test clarity assessment",
            )
        if self.schema is MarketBrief:
            return MarketBrief(
                summary="Strong demand for Python AI Engineers with competitive remote pay.",
                insights=[
                    MarketInsight(
                        finding="Python and LangGraph appear in 100% of sampled postings.",
                        confidence="Low",
                        posting_count=1,
                    )
                ],
                recommendations=BriefRecommendations(
                    suggested_title="Senior Python AI Engineer",
                    salary_band="$130,000 - $150,000",
                    top_skills=["Python", "LangGraph", "PostgreSQL"],
                ),
                hiring_outlook=HiringOutlook(
                    rating="Competitive",
                    reason="High demand for AI engineering skills.",
                ),
                run_notes=["Analyzed 1 validated posting."],
            )
        raise ValueError(f"Unexpected schema: {self.schema}")


class _FakeToolBoundLLM:
    def __init__(self, search: str = "python", category: str | None = None):
        self.search = search
        self.category = category

    def invoke(self, _messages):
        return _FakeAIMessage(search=self.search, category=self.category)


class _FakeGroqLLM:
    def __init__(self, is_clear: bool = True, search: str = "python", category: str | None = None):
        self.is_clear = is_clear
        self.search = search
        self.category = category
        self.bound_tools = None

    def with_structured_output(self, schema):
        return _FakeStructuredLLM(schema, is_clear=self.is_clear)

    def bind_tools(self, tools):
        self.bound_tools = tools
        return _FakeToolBoundLLM(search=self.search, category=self.category)


def test_missing_groq_api_key_blocks_remotive_fetch(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    graph = build_graph()
    config = make_thread_config("test-no-key")

    with patch("job_agent.tools.fetch_jobs") as mock_fetch:
        final_state = graph.invoke(
            {"search": "python", "limit": 5, "retry_backoff_seconds": 0.0},
            config=config,
        )

    mock_fetch.assert_not_called()
    assert "GROQ_API_KEY" in final_state["error"]
    assert "GROQ_API_KEY" in final_state["report"]


def test_clear_request_skips_clarify_and_generates_market_brief():
    fake_llm = _FakeGroqLLM(is_clear=True, search="python")
    graph = build_graph(checkpointer=MemorySaver())
    config = make_thread_config("test-clear-run")

    with (
        patch("job_agent.graph.get_groq_llm", return_value=fake_llm),
        patch("job_agent.tools.fetch_jobs", return_value=_sample_jobs("Python AI Engineer")),
    ):
        final_state = graph.invoke(
            {"search": "Python AI Engineer", "limit": 5, "retry_backoff_seconds": 0.0},
            config=config,
        )

    assert "__interrupt__" not in final_state
    assert fake_llm.bound_tools[0].name == "search_remotive_jobs"
    assert final_state["brief"]["hiring_outlook"]["rating"] == "Competitive"
    assert "Market Brief" in final_state["report"]
    assert "Python AI Engineer" in final_state["report"]


def test_ambiguous_request_pauses_and_resumes_with_command():
    fake_llm = _FakeGroqLLM(is_clear=False, search="Software Engineer")
    graph = build_graph(checkpointer=MemorySaver())
    config = make_thread_config("test-ambiguous-run")

    with (
        patch("job_agent.graph.get_groq_llm", return_value=fake_llm),
        patch("job_agent.tools.fetch_jobs", return_value=_sample_jobs("Software Engineer")),
    ):
        paused = graph.invoke(
            {"search": "Engineer", "location": "Texas", "limit": 5, "retry_backoff_seconds": 0.0},
            config=config,
        )
        assert "__interrupt__" in paused
        payload = paused["__interrupt__"][0].value
        assert payload["type"] == "clarify"
        assert len(payload["questions"]) >= 1

        final_state = graph.invoke(
            Command(resume={"action": "clarify", "search": "Software Engineer"}),
            config=config,
        )

    assert final_state["search"] == "Software Engineer"
    assert "Software Engineer" in final_state["report"]
    assert final_state["brief"]["recommendations"]["suggested_title"] == "Senior Python AI Engineer"


def test_graph_conditional_retry_relaxes_category_on_empty_results():
    fake_llm = _FakeGroqLLM(is_clear=True, search="python", category="niche-category")
    graph = build_graph()
    config = make_thread_config("test-thread-retry")

    with (
        patch("job_agent.graph.get_groq_llm", return_value=fake_llm),
        patch("job_agent.tools.fetch_jobs", side_effect=[[], _sample_jobs("Relaxed Search Role")]) as mock_fetch,
    ):
        final_state = graph.invoke(
            {
                "search": "python",
                "category": "niche-category",
                "max_retries": 2,
                "retry_backoff_seconds": 0.0,
            },
            config=config,
        )

    assert mock_fetch.call_count == 2
    assert final_state["retry_count"] == 1
    assert final_state["category"] is None
    assert "Relaxed Search Role" in final_state["report"]


def test_graph_max_retries_exhausted_on_error():
    fake_llm = _FakeGroqLLM(is_clear=True, search="python")
    graph = build_graph()
    config = make_thread_config("test-thread-error")

    with (
        patch("job_agent.graph.get_groq_llm", return_value=fake_llm),
        patch("job_agent.tools.fetch_jobs", side_effect=RemotiveAPIError("HTTP 429 rate limit")) as mock_fetch,
    ):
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
