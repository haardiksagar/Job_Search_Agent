import { useEffect, useState } from "react";
import { fetchCategories, resumeSearch, startSearch } from "./api/client";
import { InterruptReviewCard } from "./components/InterruptReviewCard";
import { JobList } from "./components/JobList";
import { SalaryStatsCard } from "./components/SalaryStatsCard";
import { SearchForm } from "./components/SearchForm";
import { SkillsChart } from "./components/SkillsChart";
import type { RemotiveCategory, SearchResponse } from "./types/jobAgent";

export function App() {
  const [categories, setCategories] = useState<RemotiveCategory[]>([]);
  const [response, setResponse] = useState<SearchResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [showMarkdown, setShowMarkdown] = useState(false);

  useEffect(() => {
    fetchCategories()
      .then(setCategories)
      .catch(() => setCategories([]));
  }, []);

  const handleStartSearch = async (search: string, category: string | null, limit: number) => {
    setLoading(true);
    setError(null);
    setShowMarkdown(false);
    try {
      const res = await startSearch({ search, category, limit });
      setResponse(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to start search.");
    } finally {
      setLoading(false);
    }
  };

  const handleResume = async (
    action: "clarify" | "approve" | "refine" | "cancel",
    search?: string,
    category?: string | null,
    answer?: string
  ) => {
    if (!response?.thread_id) return;
    setLoading(true);
    setError(null);
    try {
      const res = await resumeSearch({
        thread_id: response.thread_id,
        action,
        answer,
        search,
        category,
      });
      setResponse(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to resume search.");
    } finally {
      setLoading(false);
    }
  };

  const handleDownloadMarkdown = () => {
    if (!response?.report_markdown) return;
    const blob = new Blob([response.report_markdown], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `job-report-${response.report_model?.query || "search"}.md`;
    link.click();
    URL.revokeObjectURL(url);
  };

  const report = response?.report_model;

  return (
    <div className="container">
      <header className="header">
        <div>
          <h1>Job Search Agent</h1>
          <p className="muted">
            Powered by Remotive Public API &amp; LangGraph (Checkpointing + Human-in-the-Loop)
          </p>
        </div>
        <a href="https://remotive.com/" target="_blank" rel="noreferrer" className="source-link">
          Data by Remotive
        </a>
      </header>

      <SearchForm categories={categories} loading={loading} onSubmit={handleStartSearch} />

      {error && <div className="card error-banner">{error}</div>}

      {response?.status === "interrupted" && response.interrupt_payload && (
        <InterruptReviewCard
          payload={response.interrupt_payload}
          categories={categories}
          loading={loading}
          onClarify={(answer, search, category) => handleResume("clarify", search, category, answer)}
          onApprove={() => handleResume("approve")}
          onRefine={(search, category) => handleResume("refine", search, category)}
          onCancel={() => handleResume("cancel")}
        />
      )}

      {response?.status === "completed" && report && (
        <div className="results-stack">
          {report.error ? (
            <div className="card error-banner">{report.error}</div>
          ) : (
            <>
              <div className="toolbar">
                <span className="muted">
                  Thread: <code>{response.thread_id}</code>
                </span>
                <div className="button-row">
                  <button
                    type="button"
                    className="btn btn-secondary"
                    onClick={() => setShowMarkdown((prev) => !prev)}
                  >
                    {showMarkdown ? "Hide Markdown Report" : "View Markdown Report"}
                  </button>
                  <button
                    type="button"
                    className="btn btn-primary"
                    onClick={handleDownloadMarkdown}
                  >
                    Download .md
                  </button>
                </div>
              </div>

              {showMarkdown && response.report_markdown && (
                <pre className="card markdown-box">{response.report_markdown}</pre>
              )}

              <SalaryStatsCard summary={report.summary} />
              <SkillsChart skills={report.summary.top_skills} />
              <JobList jobs={report.jobs} />
            </>
          )}
        </div>
      )}
    </div>
  );
}
export default App;
