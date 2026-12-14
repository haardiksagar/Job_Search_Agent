"""Salary and skill analysis for validated Remotive job listings."""

from __future__ import annotations

import re
import statistics
from collections import Counter
from typing import Any

from pydantic import ValidationError

from job_agent.models import (
    AnalysisSummary,
    JobListing,
    SalaryStats,
    SkillFrequency,
)

DEFAULT_SKILLS: tuple[str, ...] = (
    "Python",
    "TypeScript",
    "JavaScript",
    "SQL",
    "PostgreSQL",
    "React",
    "FastAPI",
    "Django",
    "Flask",
    "LangChain",
    "LangGraph",
    "Docker",
    "Kubernetes",
    "AWS",
    "GCP",
    "Azure",
    "Go",
    "Rust",
    "Java",
    "PyTorch",
    "TensorFlow",
    "LLM",
    "Git",
    "GraphQL",
    "Redis",
    "Linux",
)


def validate_jobs(raw_jobs: list[dict[str, Any]]) -> list[JobListing]:
    """Validate raw Remotive job dictionaries into Pydantic JobListing models."""
    validated: list[JobListing] = []
    for raw in raw_jobs:
        try:
            validated.append(JobListing.model_validate(raw))
        except ValidationError:
            continue
    return validated


SKILL_ALIASES: dict[str, str] = {
    "postgres": "PostgreSQL",
    "postgresql": "PostgreSQL",
    "js": "JavaScript",
    "ts": "TypeScript",
    "k8s": "Kubernetes",
    "py": "Python",
    "node": "Node.js",
    "nodejs": "Node.js",
}


def _canonical_skill(name: str) -> str:
    cleaned = name.strip()
    return SKILL_ALIASES.get(cleaned.lower(), cleaned)


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    idx = (len(sorted_vals) - 1) * pct
    low = int(idx)
    high = min(low + 1, len(sorted_vals) - 1)
    frac = idx - low
    return sorted_vals[low] + (sorted_vals[high] - sorted_vals[low]) * frac


def analyze_salaries(jobs: list[JobListing]) -> SalaryStats:
    """Compute salary statistics (including middle 50% IQR) across jobs with disclosed annual salaries."""
    mins: list[float] = []
    maxs: list[float] = []
    midpoints: list[float] = []

    for job in jobs:
        if job.salary_min is not None and job.salary_max is not None:
            mins.append(job.salary_min)
            maxs.append(job.salary_max)
            midpoints.append((job.salary_min + job.salary_max) / 2.0)

    if not midpoints:
        return SalaryStats(disclosed_count=0, disclosed_share=0.0)

    sorted_mids = sorted(midpoints)
    total = len(jobs) or 1
    return SalaryStats(
        disclosed_count=len(midpoints),
        disclosed_share=round((len(midpoints) / total) * 100.0, 1),
        min_salary=round(min(mins), 2),
        max_salary=round(max(maxs), 2),
        mean_salary=round(statistics.mean(midpoints), 2),
        median_salary=round(statistics.median(midpoints), 2),
        p25_salary=round(_percentile(sorted_mids, 0.25), 2),
        p75_salary=round(_percentile(sorted_mids, 0.75), 2),
    )


def _skill_pattern(skill: str) -> re.Pattern[str]:
    escaped = re.escape(skill)
    return re.compile(rf"(?<!\w){escaped}(?!\w)", re.IGNORECASE)


def analyze_skills(
    jobs: list[JobListing],
    extra_skills: list[str] | None = None,
    top_n: int = 10,
) -> list[SkillFrequency]:
    """Extract and rank skill frequencies across Remotive tags, titles, and descriptions."""
    if not jobs:
        return []

    skills_to_check = list(DEFAULT_SKILLS)
    if extra_skills:
        seen_lower = {s.lower() for s in skills_to_check}
        for s in extra_skills:
            if s.strip() and s.strip().lower() not in seen_lower:
                skills_to_check.append(s.strip())
                seen_lower.add(s.strip().lower())

    patterns = [(skill, _skill_pattern(skill)) for skill in skills_to_check]
    counts: Counter[str] = Counter()

    for job in jobs:
        matched_in_job: set[str] = set()
        haystack = f"{job.title}\n{job.description}"
        for skill, pattern in patterns:
            if pattern.search(haystack):
                matched_in_job.add(skill)

        # Also count Remotive-provided tags not already matched by canonical skill names.
        matched_lower = {m.lower() for m in matched_in_job}
        for tag in job.tags:
            tag_clean = _canonical_skill(tag)
            if tag_clean and tag_clean.lower() not in matched_lower:
                matched_in_job.add(tag_clean)
                matched_lower.add(tag_clean.lower())

        for skill in matched_in_job:
            counts[_canonical_skill(skill)] += 1

    total = len(jobs)
    return [
        SkillFrequency(
            skill=skill,
            count=count,
            percentage=round((count / total) * 100.0, 1),
        )
        for skill, count in counts.most_common(top_n)
    ]


def analyze_jobs(
    jobs: list[JobListing],
    extra_skills: list[str] | None = None,
    top_n: int = 10,
) -> AnalysisSummary:
    """Run full salary, employer, and skill analysis on validated job listings."""
    company_counts = Counter(j.company_name for j in jobs if j.company_name and j.company_name != "Unknown")
    top_employers = [f"{name} ({count})" for name, count in company_counts.most_common(5)]
    return AnalysisSummary(
        total_jobs=len(jobs),
        unique_companies=len(company_counts) if company_counts else len({j.company_name for j in jobs if j.company_name}),
        top_employers=top_employers,
        salary_stats=analyze_salaries(jobs),
        top_skills=analyze_skills(jobs, extra_skills=extra_skills, top_n=top_n),
    )
