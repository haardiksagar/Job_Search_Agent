import { useState } from "react";
import type { InterruptPayload, RemotiveCategory } from "../types/jobAgent";

interface InterruptReviewCardProps {
  payload: InterruptPayload;
  categories: RemotiveCategory[];
  loading: boolean;
  onClarify: (answer: string, search?: string, category?: string | null) => void;
  onApprove: () => void;
  onRefine: (search: string, category: string | null) => void;
  onCancel: () => void;
}

export function InterruptReviewCard({
  payload,
  categories,
  loading,
  onClarify,
  onApprove,
  onRefine,
  onCancel,
}: InterruptReviewCardProps) {
  const isClarify = payload.type === "clarify" || (payload.questions?.length ?? 0) > 0;
  const [answer, setAnswer] = useState("");
  const [refineSearch, setRefineSearch] = useState(payload.search || "");
  const [refineCategory, setRefineCategory] = useState(payload.category || "");
  const [showRefine, setShowRefine] = useState(false);

  const sampleTitles = payload.sample_titles ?? [];
  const questions = payload.questions ?? [];

  return (
    <section className="card interrupt-card">
      <div className="badge badge-warn">
        {isClarify ? "LangGraph Interrupt — Clarification Needed" : "LangGraph Interrupt — Human Review"}
      </div>
      <h2>{payload.message}</h2>
      <p className="muted">
        Query: <strong>{payload.search || "—"}</strong>
        {payload.location ? (
          <>
            {" "}
            | Location: <strong>{payload.location}</strong>
          </>
        ) : null}{" "}
        | Category: <strong>{payload.category || "All"}</strong>
        {typeof payload.jobs_found === "number" ? (
          <>
            {" "}
            | Found: <strong>{payload.jobs_found}</strong>
          </>
        ) : null}
      </p>

      {questions.length > 0 && (
        <ul className="sample-list">
          {questions.map((q, idx) => (
            <li key={idx}>{q}</li>
          ))}
        </ul>
      )}

      {sampleTitles.length > 0 && (
        <ul className="sample-list">
          {sampleTitles.map((title, idx) => (
            <li key={idx}>{title}</li>
          ))}
        </ul>
      )}

      {isClarify ? (
        <div className="refine-box">
          <label className="field">
            <span>Your Answer / Refined Role</span>
            <input
              type="text"
              value={answer}
              onChange={(e) => setAnswer(e.target.value)}
              placeholder="e.g. Senior Backend Software Engineer"
            />
          </label>
          <div className="button-row">
            <button
              type="button"
              className="btn btn-primary"
              disabled={loading || !answer.trim()}
              onClick={() => onClarify(answer.trim(), answer.trim(), refineCategory.trim() || null)}
            >
              {loading ? "Resuming..." : "Submit & Search"}
            </button>
            <button
              type="button"
              className="btn btn-danger"
              disabled={loading}
              onClick={onCancel}
            >
              Cancel
            </button>
          </div>
        </div>
      ) : (
        <>
          {showRefine && (
            <div className="refine-box">
              <label className="field">
                <span>New Role / Keyword</span>
                <input
                  type="text"
                  value={refineSearch}
                  onChange={(e) => setRefineSearch(e.target.value)}
                  placeholder="e.g. langgraph, data engineer"
                />
              </label>
              <label className="field">
                <span>New Category</span>
                <select value={refineCategory} onChange={(e) => setRefineCategory(e.target.value)}>
                  <option value="">All Categories</option>
                  {categories.map((cat) => (
                    <option key={cat.id} value={cat.slug}>
                      {cat.name}
                    </option>
                  ))}
                </select>
              </label>
              <button
                type="button"
                className="btn btn-primary"
                disabled={loading || !refineSearch.trim()}
                onClick={() => onRefine(refineSearch.trim(), refineCategory.trim() || null)}
              >
                {loading ? "Re-fetching..." : "Apply & Re-fetch"}
              </button>
            </div>
          )}

          <div className="button-row">
            <button
              type="button"
              className="btn btn-primary"
              disabled={loading}
              onClick={onApprove}
            >
              {loading ? "Analyzing..." : "Approve & Analyze"}
            </button>
            <button
              type="button"
              className="btn btn-secondary"
              disabled={loading}
              onClick={() => setShowRefine((prev) => !prev)}
            >
              {showRefine ? "Hide Refine" : "Refine Query"}
            </button>
            <button
              type="button"
              className="btn btn-danger"
              disabled={loading}
              onClick={onCancel}
            >
              Cancel
            </button>
          </div>
        </>
      )}
    </section>
  );
}
