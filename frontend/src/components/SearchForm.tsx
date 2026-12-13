import { useState, type FormEvent } from "react";
import type { RemotiveCategory } from "../types/jobAgent";

interface SearchFormProps {
  categories: RemotiveCategory[];
  loading: boolean;
  onSubmit: (search: string, category: string | null, limit: number) => void;
}

export function SearchForm({ categories, loading, onSubmit }: SearchFormProps) {
  const [search, setSearch] = useState("python");
  const [category, setCategory] = useState("");
  const [limit, setLimit] = useState(20);

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!search.trim()) return;
    onSubmit(search.trim(), category.trim() || null, limit);
  };

  return (
    <form className="card search-form" onSubmit={handleSubmit}>
      <div className="form-grid">
        <label className="field">
          <span>Job Role / Keyword</span>
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="e.g. python, machine learning engineer, react"
            required
          />
        </label>

        <label className="field">
          <span>Category (optional)</span>
          <select value={category} onChange={(e) => setCategory(e.target.value)}>
            <option value="">All Categories</option>
            {categories.map((cat) => (
              <option key={cat.id} value={cat.slug}>
                {cat.name}
              </option>
            ))}
          </select>
        </label>

        <label className="field field-small">
          <span>Max Jobs</span>
          <input
            type="number"
            min={1}
            max={100}
            value={limit}
            onChange={(e) => setLimit(Number(e.target.value) || 20)}
          />
        </label>

        <div className="form-action">
          <button type="submit" className="btn btn-primary" disabled={loading}>
            {loading ? "Searching..." : "Search Jobs"}
          </button>
        </div>
      </div>
    </form>
  );
}
