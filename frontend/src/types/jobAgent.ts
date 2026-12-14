export interface JobListing {
  id: number | string;
  title: string;
  company_name: string;
  category: string;
  job_type: string;
  publication_date: string;
  candidate_required_location: string;
  salary: string;
  salary_min: number | null;
  salary_max: number | null;
  tags: string[];
  url: string;
  description: string;
}

export interface SalaryStats {
  disclosed_count: number;
  min_salary: number | null;
  max_salary: number | null;
  mean_salary: number | null;
  median_salary: number | null;
}

export interface SkillFrequency {
  skill: string;
  count: number;
  percentage: number;
}

export interface AnalysisSummary {
  total_jobs: number;
  unique_companies: number;
  salary_stats: SalaryStats;
  top_skills: SkillFrequency[];
}

export interface JobSearchReport {
  query: string;
  category: string | null;
  generated_at: string;
  summary: AnalysisSummary;
  jobs: JobListing[];
  error: string | null;
}

export interface InterruptPayload {
  type?: "clarify" | "review";
  message: string;
  search: string;
  location?: string | null;
  category: string | null;
  questions?: string[];
  jobs_found?: number;
  sample_titles?: string[];
  options: string[];
}

export interface SearchResponse {
  status: "interrupted" | "completed";
  thread_id: string;
  interrupt_payload: InterruptPayload | null;
  report_model: JobSearchReport | null;
  report_markdown: string | null;
}

export interface RemotiveCategory {
  id: number;
  name: string;
  slug: string;
}

export interface SearchRequestPayload {
  search: string;
  category?: string | null;
  limit: number;
}

export interface ResumeRequestPayload {
  thread_id: string;
  action: "clarify" | "approve" | "refine" | "cancel";
  answer?: string;
  search?: string;
  location?: string | null;
  category?: string | null;
  limit?: number;
}
