"""Integration tests for the FastAPI job search endpoints."""

from unittest.mock import patch

from fastapi.testclient import TestClient

from job_agent.api import app
from job_agent.models import (
    BriefRecommendations,
    ClarityAssessment,
    HiringOutlook,
    MarketBrief,
    MarketInsight,
)

client = TestClient(app)


class _FakeStructured:
    def __init__(self, schema):
        self.schema = schema

    def invoke(self, _messages):
        if self.schema is ClarityAssessment:
            return ClarityAssessment(
                is_clear=False,
                questions=["Which developer specialty (backend, frontend, full-stack)?"],
                reason="Broad role",
            )
        return MarketBrief(
            summary="Competitive market for Senior Python Developers.",
            insights=[MarketInsight(finding="Python and FastAPI required.", confidence="Low", posting_count=1)],
            recommendations=BriefRecommendations(
                suggested_title="Senior Python Developer",
                salary_band="$120,000 - $140,000",
                top_skills=["Python", "FastAPI"],
            ),
            hiring_outlook=HiringOutlook(rating="Competitive", reason="Steady demand."),
            run_notes=["Clarified role to Senior Python Developer."],
        )


class _FakeToolBound:
    def invoke(self, _messages):
        class _Msg:
            tool_calls = [
                {
                    "name": "search_remotive_jobs",
                    "args": {"search": "Senior Python Developer", "category": None, "limit": 5},
                    "id": "call_api_1",
                }
            ]

        return _Msg()


class _FakeAPILLM:
    def with_structured_output(self, schema):
        return _FakeStructured(schema)

    def bind_tools(self, _tools):
        return _FakeToolBound()


def _mock_jobs():
    return [
        {
            "id": 501,
            "title": "Senior Python Developer",
            "company_name": "TestCorp",
            "salary": "$120,000 - $140,000",
            "description": "<p>Python, FastAPI, and Docker</p>",
            "tags": ["Python", "FastAPI"],
            "url": "https://remotive.com/remote-jobs/501",
        }
    ]


def test_health_endpoint():
    resp = client.get("/api/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_categories_endpoint():
    with patch(
        "job_agent.api.fetch_categories",
        return_value=[{"id": 19, "name": "Software Development", "slug": "software-dev"}],
    ):
        resp = client.get("/api/categories")
    assert resp.status_code == 200
    data = resp.json()
    assert data["error"] is None
    assert data["categories"][0]["slug"] == "software-dev"


def test_search_and_resume_flow():
    fake_llm = _FakeAPILLM()
    with (
        patch("job_agent.graph.get_groq_llm", return_value=fake_llm),
        patch("job_agent.tools.fetch_jobs", return_value=_mock_jobs()),
    ):
        start_resp = client.post(
            "/api/search",
            json={"search": "Developer", "limit": 5, "thread_id": "api-test-thread"},
        )
        assert start_resp.status_code == 200
        start_data = start_resp.json()
        assert start_data["status"] == "interrupted"
        assert start_data["thread_id"] == "api-test-thread"
        assert start_data["interrupt_payload"]["type"] == "clarify"

        resume_resp = client.post(
            "/api/search/resume",
            json={
                "thread_id": "api-test-thread",
                "action": "clarify",
                "search": "Senior Python Developer",
            },
        )
        assert resume_resp.status_code == 200
        resume_data = resume_resp.json()
        assert resume_data["status"] == "completed"
        assert resume_data["report_model"]["summary"]["total_jobs"] == 1
        assert "Senior Python Developer" in resume_data["report_markdown"]
