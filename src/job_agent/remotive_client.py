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
    return filter_and_rank_jobs(
        jobs,
        search=search,
        category=category,
        limit=effective_limit,
    )


def _normalize_slug(text: str) -> str:
    return "".join(ch for ch in text.lower() if ch.isalnum())


def filter_and_rank_jobs(
    jobs: list[dict[str, Any]],
    search: str | None = None,
    category: str | None = None,
    limit: int | None = None,
) -> list[dict[str, Any]]:
    """Filter jobs locally by search keywords and category, ranking title matches first.

    Remotive's public API may ignore ``search``, ``category``, or ``limit`` query
    parameters, so client-side filtering ensures only relevant jobs are returned.
    """
    filtered = jobs

    if category and category.strip():
        cat_norm = _normalize_slug(category)
        filtered = [
            j
            for j in filtered
            if cat_norm in _normalize_slug(str(j.get("category") or ""))
            or _normalize_slug(str(j.get("category") or "")) in cat_norm
        ]

    if search and search.strip():
        tokens = [t.lower() for t in search.strip().split() if t.strip()]
        scored: list[tuple[int, dict[str, Any]]] = []
        for job in filtered:
            title = str(job.get("title") or "").lower()
            tags = " ".join(str(t) for t in (job.get("tags") or [])).lower()
            cat_text = str(job.get("category") or "").lower()
            company = str(job.get("company_name") or "").lower()
            desc = str(job.get("description") or "").lower()

            primary_text = f"{title} {tags} {cat_text}"
            full_text = f"{primary_text} {company} {desc}"

            if all(tok in full_text for tok in tokens):
                # Rank title matches highest, then tag/category matches, then description-only.
                if all(tok in title for tok in tokens):
                    score = 3
                elif all(tok in primary_text for tok in tokens):
                    score = 2
                else:
                    score = 1
                scored.append((score, job))

        scored.sort(key=lambda item: item[0], reverse=True)
        filtered = [job for _, job in scored]

    if limit is not None and limit > 0:
        return filtered[:limit]
    return filtered


def fetch_arbeitnow_jobs(
    search: str | None = None,
    limit: int | None = None,
    config: RemotiveConfig = DEFAULT_CONFIG,
) -> list[dict[str, Any]]:
    """Fetch and normalize jobs from the free, no-key Arbeitnow public API."""
    try:
        response = requests.get(
            "https://www.arbeitnow.com/api/job-board-api",
            timeout=config.timeout_seconds,
        )
        response.raise_for_status()
        payload = response.json()
    except (requests.RequestException, ValueError) as exc:
        raise RemotiveAPIError(f"Failed to fetch Arbeitnow jobs: {exc}") from exc

    raw_jobs = payload.get("data")
    if not isinstance(raw_jobs, list):
        return []

    normalized: list[dict[str, Any]] = []
    for item in raw_jobs:
        if not isinstance(item, dict):
            continue
        normalized.append(
            {
                "id": item.get("slug") or item.get("url") or item.get("title"),
                "title": item.get("title") or "Untitled",
                "company_name": item.get("company_name") or "Unknown",
                "category": ", ".join(item.get("job_types") or []),
                "job_type": ", ".join(item.get("job_types") or []),
                "candidate_required_location": (
                    "Remote" if item.get("remote") else (item.get("location") or "Onsite/Hybrid")
                ),
                "salary": "",
                "tags": item.get("tags") or [],
                "url": item.get("url") or "",
                "description": item.get("description") or "",
            }
        )

    effective_limit = limit if limit is not None else config.default_limit
    return filter_and_rank_jobs(normalized, search=search, limit=effective_limit)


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
