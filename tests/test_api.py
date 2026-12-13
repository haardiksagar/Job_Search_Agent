"""Integration tests for the FastAPI job search endpoints."""

from unittest.mock import patch

from fastapi.testclient import TestClient

from job_agent.api import app

client = TestClient(app)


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
    with patch("job_agent.tools.fetch_jobs", return_value=_mock_jobs()):
        start_resp = client.post(
            "/api/search",
            json={"search": "python", "limit": 5, "thread_id": "api-test-thread"},
        )
        assert start_resp.status_code == 200
        start_data = start_resp.json()
        assert start_data["status"] == "interrupted"
        assert start_data["thread_id"] == "api-test-thread"
        assert start_data["interrupt_payload"]["jobs_found"] == 1

        resume_resp = client.post(
            "/api/search/resume",
            json={"thread_id": "api-test-thread", "action": "approve"},
        )
        assert resume_resp.status_code == 200
        resume_data = resume_resp.json()
        assert resume_data["status"] == "completed"
        assert resume_data["report_model"]["summary"]["total_jobs"] == 1
        assert "Senior Python Developer" in resume_data["report_markdown"]
