import type { AnalysisSummary } from "../types/jobAgent";

interface SalaryStatsCardProps {
  summary: AnalysisSummary;
}

function formatMoney(value: number | null): string {
  if (value === null) return "—";
  return Math.round(value).toLocaleString();
}

export function SalaryStatsCard({ summary }: SalaryStatsCardProps) {
  const { salary_stats: sal, total_jobs, unique_companies } = summary;

  return (
    <section className="card">
      <h3>Overview & Salary Analysis</h3>
      <div className="stats-grid">
        <div className="stat-box">
          <span className="stat-label">Total Jobs</span>
          <strong className="stat-value">{total_jobs}</strong>
        </div>
        <div className="stat-box">
          <span className="stat-label">Companies</span>
          <strong className="stat-value">{unique_companies}</strong>
        </div>
        <div className="stat-box">
          <span className="stat-label">With Salary</span>
          <strong className="stat-value">
            {sal.disclosed_count} / {total_jobs}
          </strong>
        </div>
        <div className="stat-box">
          <span className="stat-label">Min Salary</span>
          <strong className="stat-value">{formatMoney(sal.min_salary)}</strong>
        </div>
        <div className="stat-box">
          <span className="stat-label">Mean (Midpoint)</span>
          <strong className="stat-value">{formatMoney(sal.mean_salary)}</strong>
        </div>
        <div className="stat-box">
          <span className="stat-label">Median (Midpoint)</span>
          <strong className="stat-value">{formatMoney(sal.median_salary)}</strong>
        </div>
        <div className="stat-box">
          <span className="stat-label">Max Salary</span>
          <strong className="stat-value">{formatMoney(sal.max_salary)}</strong>
        </div>
      </div>
    </section>
  );
}
