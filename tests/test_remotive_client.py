"""Unit tests for the standalone Remotive API client."""

from unittest.mock import MagicMock, patch

import pytest
import requests

from job_agent.remotive_client import RemotiveAPIError, fetch_jobs


def test_fetch_jobs_success():
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "jobs": [
            {"id": 1, "title": "Python Engineer", "company_name": "Acme"},
            {"id": 2, "title": "Backend Dev", "company_name": "Beta"},
        ]
    }

    with patch("job_agent.remotive_client.requests.get", return_value=mock_resp) as mock_get:
        jobs = fetch_jobs(search="python", category="software-dev", limit=5)

    assert len(jobs) == 2
    assert jobs[0]["title"] == "Python Engineer"
    mock_get.assert_called_once()
    _, kwargs = mock_get.call_args
    assert kwargs["params"] == {"search": "python", "category": "software-dev", "limit": 5}


def test_fetch_jobs_rate_limit():
    mock_resp = MagicMock()
    mock_resp.status_code = 429
    mock_resp.text = "Too Many Requests"

    with patch("job_agent.remotive_client.requests.get", return_value=mock_resp):
        with pytest.raises(RemotiveAPIError, match="429"):
            fetch_jobs(search="python")


def test_fetch_jobs_network_error():
    with patch(
        "job_agent.remotive_client.requests.get",
        side_effect=requests.Timeout("timed out"),
    ):
        with pytest.raises(RemotiveAPIError, match="Network error"):
            fetch_jobs(search="python")


def test_fetch_jobs_invalid_payload():
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {"unexpected": []}

    with patch("job_agent.remotive_client.requests.get", return_value=mock_resp):
        with pytest.raises(RemotiveAPIError, match="missing 'jobs'"):
            fetch_jobs(search="python")
