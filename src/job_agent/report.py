"""Report generation from Pydantic-validated job search results."""

from __future__ import annotations

from job_agent.models import AnalysisSummary, JobListing, JobSearchReport


def build_report(
    query: str,
    jobs: list[JobListing],
    summary: AnalysisSummary,
    category: str | None = None,
    error: str | None = None,
) -> JobSearchReport:
    """Create a validated JobSearchReport model."""
    return JobSearchReport(
        query=query,
        category=category,
        summary=summary,
        jobs=jobs,
        error=error,
    )


def render_markdown_report(report: JobSearchReport, max_listings: int = 10) -> str:
    """Render a JobSearchReport into a structured Markdown document."""
    lines: list[str] = [
        f"# Job Search Report: `{report.query}`",
        "",
        f"- **Generated at:** {report.generated_at}",
        f"- **Category filter:** {report.category or 'All'}",
        "- **Source:** [Remotive](https://remotive.com/)",
        "",
    ]

    if report.error:
        lines.extend(["## Error", "", report.error, ""])
        return "\n".join(lines)

    summary = report.summary
    lines.extend(
        [
            "## Summary",
            "",
            f"- **Total jobs analyzed:** {summary.total_jobs}",
            f"- **Unique companies:** {summary.unique_companies}",
            "",
            "## Salary Analysis",
            "",
        ]
    )

    sal = summary.salary_stats
    if sal.disclosed_count == 0:
        lines.append("- No annual salary figures were disclosed in these listings.")
    else:
        lines.extend(
            [
                f"- **Listings with disclosed salary:** {sal.disclosed_count} / {summary.total_jobs}",
                f"- **Min:** {sal.min_salary:,.0f}",
                f"- **Max:** {sal.max_salary:,.0f}",
                f"- **Mean (midpoint):** {sal.mean_salary:,.0f}",
                f"- **Median (midpoint):** {sal.median_salary:,.0f}",
            ]
        )

    lines.extend(["", "## Top Skills", ""])
    if not summary.top_skills:
        lines.append("- No skills extracted.")
    else:
        lines.append("| Skill | Count | Share |")
        lines.append("| --- | ---: | ---: |")
        for item in summary.top_skills:
            lines.append(f"| {item.skill} | {item.count} | {item.percentage:.1f}% |")

    lines.extend(["", "## Matching Listings", ""])
    if not report.jobs:
        lines.append("- No matching remote jobs found.")
    else:
        for idx, job in enumerate(report.jobs[:max_listings], start=1):
            sal_display = job.salary or "Not disclosed"
            title_link = f"[{job.title}]({job.url})" if job.url else job.title
            lines.append(
                f"{idx}. {title_link} — **{job.company_name}** "
                f"({job.candidate_required_location}) | Salary: {sal_display}"
            )

    lines.append("")
    return "\n".join(lines)
