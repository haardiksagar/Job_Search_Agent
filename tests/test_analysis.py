"""Unit tests for salary and skill analysis."""

from job_agent.analysis import analyze_jobs, analyze_salaries, analyze_skills, validate_jobs
from job_agent.models import JobListing, parse_salary_range


def test_parse_salary_range_formats():
    assert parse_salary_range("$120,000 - $150,000") == (120000.0, 150000.0)
    assert parse_salary_range("$80k - $100k") == (80000.0, 100000.0)
    assert parse_salary_range("€65,000") == (65000.0, 65000.0)
    assert parse_salary_range("") == (None, None)
    assert parse_salary_range("Competitive") == (None, None)


def test_analyze_salaries_with_mixed_disclosures():
    jobs = [
        JobListing(id=1, title="Dev 1", salary="$100,000 - $120,000"),
        JobListing(id=2, title="Dev 2", salary="$140k - $160k"),
        JobListing(id=3, title="Dev 3", salary=""),
    ]
    stats = analyze_salaries(jobs)
    assert stats.disclosed_count == 2
    assert stats.min_salary == 100000.0
    assert stats.max_salary == 160000.0
    assert stats.mean_salary == 130000.0
    assert stats.median_salary == 130000.0


def test_analyze_skills_extracts_tags_and_descriptions():
    raw = [
        {
            "id": 1,
            "title": "Senior Python & LangGraph Engineer",
            "company_name": "Acme",
            "description": "<p>Build agents with Python, FastAPI, Docker, and AWS.</p>",
            "tags": ["LangChain", "Remote"],
        },
        {
            "id": 2,
            "title": "Backend Developer",
            "company_name": "Beta",
            "description": "<p>Work with Python, PostgreSQL, and Docker.</p>",
            "tags": [],
        },
    ]
    jobs = validate_jobs(raw)
    skills = analyze_skills(jobs, top_n=10)
    counts = {s.skill: s.count for s in skills}

    assert counts["Python"] == 2
    assert counts["Docker"] == 2
    assert counts["LangGraph"] == 1
    assert counts["LangChain"] == 1
    assert counts["PostgreSQL"] == 1


def test_analyze_jobs_summary():
    jobs = validate_jobs(
        [
            {"id": 1, "title": "Python Dev", "company_name": "Acme", "salary": "$100k"},
            {"id": 2, "title": "Data Dev", "company_name": "Acme", "salary": ""},
        ]
    )
    summary = analyze_jobs(jobs)
    assert summary.total_jobs == 2
    assert summary.unique_companies == 1
    assert summary.salary_stats.disclosed_count == 1
