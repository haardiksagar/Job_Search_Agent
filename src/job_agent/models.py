"""Pydantic models and parsing helpers for Remotive job listings and reports."""

from __future__ import annotations

import html
import re
from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

_HTML_TAG_RE = re.compile(r"<[^>]+>")
_WHITESPACE_RE = re.compile(r"\s+")
_SALARY_NUM_RE = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*([kK])?")


def strip_html(raw_html: str) -> str:
    """Convert HTML description text into clean plain text."""
    if not raw_html:
        return ""
    unescaped = html.unescape(raw_html)
    no_tags = _HTML_TAG_RE.sub(" ", unescaped)
    return _WHITESPACE_RE.sub(" ", no_tags).strip()


def parse_salary_range(salary_text: str | None) -> tuple[float | None, float | None]:
    """Extract (salary_min, salary_max) from a free-text Remotive salary string.

    Handles formats such as ``"$120,000 - $150,000"``, ``"$80k - $100k"``,
    and single values like ``"€65,000"``. Ignores tiny numbers (e.g., hourly rates < 1000
    without a ``k`` suffix) so annual salary statistics remain meaningful.
    """
    if not salary_text or not salary_text.strip():
        return None, None

    values: list[float] = []
    for num_str, k_suffix in _SALARY_NUM_RE.findall(salary_text):
        val = float(num_str.replace(",", ""))
        if k_suffix:
            val *= 1000.0
        if val >= 1000.0:
            values.append(val)

    if not values:
        return None, None
    if len(values) == 1:
        return values[0], values[0]
    low, high = min(values[0], values[1]), max(values[0], values[1])
    return low, high


class JobListing(BaseModel):
    """Validated representation of a single Remotive job listing."""

    id: int | str
    title: str
    company_name: str = "Unknown"
    category: str = ""
    job_type: str = ""
    publication_date: str = ""
    candidate_required_location: str = "Remote"
    salary: str = ""
    salary_min: float | None = None
    salary_max: float | None = None
    tags: list[str] = Field(default_factory=list)
    url: str = ""
    description: str = ""

    @model_validator(mode="before")
    @classmethod
    def _normalize_raw_job(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        normalized = dict(data) # makes a shallow copy so we don't accidentally 
                                # modify the original raw_job dictionary.
        normalized["description"] = strip_html(str(normalized.get("description") or ""))
        normalized["salary"] = str(normalized.get("salary") or "").strip()
        if normalized.get("salary_min") is None and normalized.get("salary_max") is None:
            s_min, s_max = parse_salary_range(normalized["salary"])
            normalized["salary_min"] = s_min
            normalized["salary_max"] = s_max
        raw_tags = normalized.get("tags")
        if not isinstance(raw_tags, list):
            normalized["tags"] = []
        else:
            normalized["tags"] = [str(t).strip() for t in raw_tags if str(t).strip()]
        normalized["candidate_required_location"] = (
            str(normalized.get("candidate_required_location") or "Remote").strip()
        )
        return normalized


class SalaryStats(BaseModel):
    """Aggregated salary statistics across analyzed jobs."""

    disclosed_count: int = 0
    disclosed_share: float = 0.0
    min_salary: float | None = None
    max_salary: float | None = None
    mean_salary: float | None = None
    median_salary: float | None = None
    p25_salary: float | None = None
    p75_salary: float | None = None


class SkillFrequency(BaseModel):
    """Count and share of a technical skill across job listings."""

    skill: str
    count: int
    percentage: float


class AnalysisSummary(BaseModel):
    """Combined salary and skill analysis summary."""

    total_jobs: int = 0
    unique_companies: int = 0
    top_employers: list[str] = Field(default_factory=list)
    salary_stats: SalaryStats = Field(default_factory=SalaryStats)
    top_skills: list[SkillFrequency] = Field(default_factory=list)


class ClarityAssessment(BaseModel):
    """Structured LLM decision on whether a hiring request needs clarification."""

    is_clear: bool = Field(
        description="True if role and scope/location are specific enough to search; False if ambiguous."
    )
    questions: list[str] = Field(
        default_factory=list,
        max_length=3,
        description="1 to 3 short clarifying questions if is_clear is False.",
    )
    reason: str = Field(default="", description="Brief reason for the clarity decision.")


class MarketInsight(BaseModel):
    """Single evidence-backed finding in the talent market brief."""

    finding: str
    confidence: Literal["High", "Medium", "Low"]
    posting_count: int = Field(ge=0)


class BriefRecommendations(BaseModel):
    """Actionable hiring recommendations for the client."""

    suggested_title: str
    salary_band: str
    top_skills: list[str] = Field(default_factory=list)


class HiringOutlook(BaseModel):
    """Overall market difficulty assessment."""

    rating: Literal["Favourable", "Competitive", "Hard to fill"]
    reason: str


class MarketBrief(BaseModel):
    """LLM-generated structured market brief (Pydantic-enforced)."""

    summary: str = Field(description="2-3 sentences on the market for this role and location.")
    insights: list[MarketInsight] = Field(default_factory=list)
    recommendations: BriefRecommendations
    hiring_outlook: HiringOutlook
    run_notes: list[str] = Field(default_factory=list)


class JobSearchReport(BaseModel):
    """Validated final report for a job search run."""

    query: str
    category: str | None = None
    location: str | None = None
    generated_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds")
    )
    summary: AnalysisSummary
    brief: MarketBrief | None = None
    jobs: list[JobListing] = Field(default_factory=list)
    error: str | None = None
