"""Unit tests for the LangChain Remotive tool wrapper."""

from unittest.mock import patch

from job_agent.remotive_client import RemotiveAPIError
from job_agent.tools import search_remotive_jobs


def test_tool_metadata():
    assert search_remotive_jobs.name == "search_remotive_jobs"
    assert "Remotive" in search_remotive_jobs.description


def test_tool_invoke_success():
    sample = [{"id": 10, "title": "LangGraph Engineer", "company_name": "AI Corp"}]
    with patch("job_agent.tools.fetch_jobs", return_value=sample) as mock_fetch:
        result = search_remotive_jobs.invoke({"search": "langgraph", "limit": 10})

    assert result["ok"] is True
    assert result["count"] == 1
    assert result["jobs"] == sample
    assert result["error"] is None
    mock_fetch.assert_called_once_with(search="langgraph", category=None, limit=10)


def test_tool_invoke_handles_api_error():
    with patch("job_agent.tools.fetch_jobs", side_effect=RemotiveAPIError("rate limited")):
        result = search_remotive_jobs.invoke({"search": "python"})

    assert result["ok"] is False
    assert result["count"] == 0
    assert result["jobs"] == []
    assert "rate limited" in result["error"]


def test_tool_falls_back_to_arbeitnow_when_remotive_empty():
    fallback_jobs = [{"id": "se-1", "title": "Software Engineer", "company_name": "EuroTech"}]
    with (
        patch("job_agent.tools.fetch_jobs", return_value=[]),
        patch("job_agent.tools.fetch_arbeitnow_jobs", return_value=fallback_jobs) as mock_fb,
    ):
        result = search_remotive_jobs.invoke({"search": "Software Engineer", "limit": 5})

    assert result["ok"] is True
    assert result["count"] == 1
    assert result["jobs"] == fallback_jobs
    mock_fb.assert_called_once_with(search="Software Engineer", limit=5)
