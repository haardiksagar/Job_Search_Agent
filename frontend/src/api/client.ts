import type {
  RemotiveCategory,
  ResumeRequestPayload,
  SearchRequestPayload,
  SearchResponse,
} from "../types/jobAgent";

async function postJson<T>(url: string, body: unknown): Promise<T> {
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!response.ok) {
    const detail = await response.text();
    throw new Error(`Request failed (${response.status}): ${detail}`);
  }
  return (await response.json()) as T;
}

export async function startSearch(payload: SearchRequestPayload): Promise<SearchResponse> {
  return postJson<SearchResponse>("/api/search", payload);
}

export async function resumeSearch(payload: ResumeRequestPayload): Promise<SearchResponse> {
  return postJson<SearchResponse>("/api/search/resume", payload);
}

export async function fetchCategories(): Promise<RemotiveCategory[]> {
  const response = await fetch("/api/categories");
  if (!response.ok) {
    return [];
  }
  const data = (await response.json()) as { categories?: RemotiveCategory[] };
  return data.categories ?? [];
}
