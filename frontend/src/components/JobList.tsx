import { useMemo, useState } from "react";
import type { JobListing } from "../types/jobAgent";

interface JobListProps {
  jobs: JobListing[];
}

export function JobList({ jobs }: JobListProps) {
  const [filterText, setFilterText] = useState("");

  const filteredJobs = useMemo(() => {
    const q = filterText.trim().toLowerCase();
    if (!q) return jobs;
    return jobs.filter(
      (job) =>
        job.title.toLowerCase().includes(q) ||
        job.company_name.toLowerCase().includes(q) ||
        job.tags.some((tag) => tag.toLowerCase().includes(q))
    );
  }, [jobs, filterText]);

  return (
    <section className="card">
      <div className="jobs-header">
        <h3>Matching Listings ({filteredJobs.length})</h3>
        <input
          type="text"
          className="filter-input"
          value={filterText}
          onChange={(e) => setFilterText(e.target.value)}
          placeholder="Filter by title, company, or tag..."
        />
      </div>

      {filteredJobs.length === 0 ? (
        <p className="muted">No matching jobs to display.</p>
      ) : (
        <div className="jobs-grid">
          {filteredJobs.map((job) => (
            <article key={String(job.id)} className="job-item">
              <div className="job-top">
                <div>
                  <h4>
                    {job.url ? (
                      <a href={job.url} target="_blank" rel="noreferrer">
                        {job.title}
                      </a>
                    ) : (
                      job.title
                    )}
                  </h4>
                  <p className="muted">
                    {job.company_name} &middot; {job.candidate_required_location || "Remote"}
                  </p>
                </div>
                <span className="salary-pill">{job.salary || "Salary not disclosed"}</span>
              </div>

              {job.tags.length > 0 && (
                <div className="tags-row">
                  {job.tags.slice(0, 6).map((tag) => (
                    <span key={tag} className="tag">
                      {tag}
                    </span>
                  ))}
                </div>
              )}

              {job.description && (
                <p className="job-desc">
                  {job.description.length > 220
                    ? `${job.description.slice(0, 220)}...`
                    : job.description}
                </p>
              )}
            </article>
          ))}
        </div>
      )}
    </section>
  );
}
