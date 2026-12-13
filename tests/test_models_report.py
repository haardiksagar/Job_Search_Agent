"""Unit tests for Pydantic models and Markdown report generation."""

from job_agent.analysis import analyze_jobs, validate_jobs
from job_agent.models import JobListing, strip_html
from job_agent.report import build_report, render_markdown_report


def test_strip_html():
    assert strip_html("<p>Hello <b>World</b> &amp; team</p>") == "Hello World & team"


def test_job_listing_validation_normalizes_fields():
    job = JobListing.model_validate(
        {
            "id": 42,
            "title": "AI Engineer",
            "company_name": "OpenCo",
            "salary": "$90k - $110k",
            "description": "<div>Python &amp; SQL</div>",
            "tags": ["  python ", "", "sql"],
            "url": "https://remotive.com/remote-jobs/42",
        }
    )
    assert job.salary_min == 90000.0
    assert job.salary_max == 110000.0
    assert job.description == "Python & SQL"
    assert job.tags == ["python", "sql"]


def test_render_markdown_report_contains_sections_and_attribution():
    jobs = validate_jobs(
        [
            {
                "id": 1,
                "title": "Python Engineer",
                "company_name": "Acme",
                "salary": "$120,000 - $140,000",
                "description": "<p>Python and AWS</p>",
                "url": "https://remotive.com/remote-jobs/1",
            }
        ]
    )
    summary = analyze_jobs(jobs)
    report_obj = build_report(query="python", jobs=jobs, summary=summary)
    md = render_markdown_report(report_obj)

    assert "# Job Search Report: `python`" in md
    assert "Remotive" in md
    assert "## Salary Analysis" in md
    assert "## Top Skills" in md
    assert "[Python Engineer](https://remotive.com/remote-jobs/1)" in md
