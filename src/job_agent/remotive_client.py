"""Standalone Python client and CLI script for fetching jobs from Remotive."""

from __future__ import annotations

import argparse
import json
from typing import Any

import requests

from job_agent.config import DEFAULT_CONFIG, RemotiveConfig


class RemotiveAPIError(Exception):
    """Raised when the Remotive API returns an error or cannot be reached."""


def fetch_jobs(
    search: str | None = None,
    category: str | None = None,
    limit: int | None = None,
    config: RemotiveConfig = DEFAULT_CONFIG,
) -> list[dict[str, Any]]:
    """Fetch remote job listings from the Remotive public API.

    Args:
        search: Keyword to filter job titles and descriptions.
        category: Optional Remotive category slug (e.g., ``software-dev``).
        limit: Maximum number of jobs to return. Defaults to ``config.default_limit``.
        config: API configuration settings.

    Returns:
        List of raw job dictionaries returned by Remotive.

    Raises:
        RemotiveAPIError: On network failures, rate limits (429), or invalid responses.
    """
    params: dict[str, Any] = {}
    if search and search.strip():
        params["search"] = search.strip()
    if category and category.strip():
        params["category"] = category.strip()
    effective_limit = limit if limit is not None else config.default_limit
    if effective_limit > 0:
        params["limit"] = effective_limit

    try:
        response = requests.get(
            config.base_url,
            params=params,
            timeout=config.timeout_seconds,
        )
    except requests.RequestException as exc:
        raise RemotiveAPIError(f"Network error contacting Remotive API: {exc}") from exc

    if response.status_code == 429:
        raise RemotiveAPIError("Remotive API rate limit exceeded (HTTP 429). Please wait and retry.")
    if response.status_code >= 400:
        raise RemotiveAPIError(f"Remotive API returned HTTP {response.status_code}: {response.text[:200]}")

    try:
        payload = response.json()
    except ValueError as exc:
        raise RemotiveAPIError("Remotive API returned invalid JSON.") from exc

    jobs = payload.get("jobs")
    if not isinstance(jobs, list):
        raise RemotiveAPIError("Unexpected Remotive API response format: missing 'jobs' list.")
    return jobs


def fetch_categories(config: RemotiveConfig = DEFAULT_CONFIG) -> list[dict[str, Any]]:
    """Fetch available Remotive job categories."""
    try:
        response = requests.get(config.categories_url, timeout=config.timeout_seconds)
        response.raise_for_status()
        payload = response.json()
    except (requests.RequestException, ValueError) as exc:
        raise RemotiveAPIError(f"Failed to fetch Remotive categories: {exc}") from exc

    categories = payload.get("jobs", [])
    return categories if isinstance(categories, list) else []


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Fetch remote jobs from Remotive.")
    parser.add_argument("--search", type=str, default=None, help="Search keyword (e.g. python)")
    parser.add_argument("--category", type=str, default=None, help="Category slug (e.g. software-dev)")
    parser.add_argument("--limit", type=int, default=10, help="Max number of jobs to fetch")
    parser.add_argument("--json", action="store_true", help="Output raw JSON")
    return parser.parse_args()


def main() -> None:
    """CLI entrypoint for standalone job fetching."""
    args = _parse_args()
    jobs = fetch_jobs(search=args.search, category=args.category, limit=args.limit)
    if args.json:
        print(json.dumps(jobs, indent=2))
        return

    print(f"Fetched {len(jobs)} job(s) from Remotive:")
    for idx, job in enumerate(jobs, start=1):
        title = job.get("title", "Untitled")
        company = job.get("company_name", "Unknown")
        salary = job.get("salary") or "Not disclosed"
        location = job.get("candidate_required_location") or "Remote"
        print(f"{idx}. {title} | {company} | {location} | Salary: {salary}")


if __name__ == "__main__":
    main()
