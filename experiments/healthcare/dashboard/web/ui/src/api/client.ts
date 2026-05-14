/**
 * Thin fetch wrapper for the FastAPI dashboard. Same-origin in production;
 * Vite dev server proxies ``/api`` to uvicorn.
 */

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly body?: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

async function parseDetail(res: Response): Promise<string> {
  const text = await res.text();
  try {
    const j = JSON.parse(text) as { detail?: unknown };
    if (j.detail !== undefined) {
      return typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail);
    }
  } catch {
    /* use raw text */
  }
  return text;
}

export async function apiGet<T>(path: string): Promise<T> {
  const res = await fetch(path.startsWith("http") ? path : `/api${path}`);
  if (!res.ok) {
    const body = await parseDetail(res);
    throw new ApiError(`HTTP ${res.status}`, res.status, body);
  }
  return res.json() as Promise<T>;
}

export async function apiPost<T>(path: string, body: unknown): Promise<T> {
  const res = await fetch(path.startsWith("http") ? path : `/api${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    const responseBody = await parseDetail(res);
    throw new ApiError(`HTTP ${res.status}`, res.status, responseBody);
  }
  return res.json() as Promise<T>;
}

export type RunRow = {
  run_id: string;
  experiment: string;
  variant: string | null;
  context_arm: string | null;
  n_tasks: number;
  requested_model: string | null;
  reasoning_effort: string | null;
  imported_at: string;
};

export type ActiveProcess = {
  pid: number | string;
  command: string;
  experiment: string;
  context_arm: string | null;
  tasks_file: string | null;
  log_path: string | null;
};

export type ActiveLog = {
  name: string;
  path: string;
  experiment: string | null;
  context_arm: string | null;
  size_bytes: number;
  modified_at: string;
  progress_current: number | null;
  progress_total: number | null;
  tail: string[];
};

export type ActiveRunsResponse = {
  checked_at: string;
  log_dir: string;
  active_processes: ActiveProcess[];
  logs: ActiveLog[];
};

export type ExperimentSummaryRow = {
  experiment: string;
  runs: number;
  arms: number;
  tasks: number;
  answers: number;
  avg_focus: string | number | null;
  avg_diagnostic: string | number | null;
  avg_future_recall: string | number | null;
  avg_history_recall: string | number | null;
  avg_grounded_rate: string | number | null;
  avg_unsupported_rate: string | number | null;
  avg_tokens: string | number | null;
  avg_latency_ms: string | number | null;
  retrieval_rows: number;
  avg_precision: string | number | null;
  avg_recall: string | number | null;
  avg_f1: string | number | null;
  avg_mrr: string | number | null;
  avg_retrieval_latency_ms: string | number | null;
  latest_imported_at: string | null;
};

export type ArmSummaryRow = {
  context_arm: string | null;
  answers: number;
  avg_focus: string | number | null;
  avg_diagnostic: string | number | null;
  avg_future_recall: string | number | null;
  avg_history_recall: string | number | null;
  avg_grounded_rate: string | number | null;
  avg_unsupported_rate: string | number | null;
  avg_tokens: string | number | null;
  avg_latency_ms: string | number | null;
  avg_cost: string | number | null;
  retrieval_rows: number;
  avg_precision: string | number | null;
  avg_recall: string | number | null;
  avg_f1: string | number | null;
  avg_mrr: string | number | null;
  avg_retrieval_latency_ms: string | number | null;
};

export type ExperimentArmSummaryRow = ArmSummaryRow & {
  runs: number;
  tasks: number;
  latest_imported_at: string | null;
};

export type ExperimentArmRunRow = RunRow & {
  answers: number;
  avg_focus: string | number | null;
  avg_diagnostic: string | number | null;
  avg_future_recall: string | number | null;
  avg_history_recall: string | number | null;
  avg_grounded_rate: string | number | null;
  avg_unsupported_rate: string | number | null;
  avg_tokens: string | number | null;
  avg_latency_ms: string | number | null;
  avg_cost: string | number | null;
  parse_ok_answers: number;
  retrieval_rows: number;
  avg_precision: string | number | null;
  avg_recall: string | number | null;
  avg_f1: string | number | null;
  avg_mrr: string | number | null;
  avg_retrieval_latency_ms: string | number | null;
};

export type InfoComment = {
  id: string;
  author: string;
  comment: string;
  created_at: string;
};

export type ModelAnswerListItem = {
  run_id: string;
  task_index: number;
  task_id: string;
  patient_id: string | null;
  snapshot_date: string | null;
  context_arm: string | null;
  exp3_focus_score: number | null;
  exp4_diagnostic_score: number | null;
  total_tokens: number | null;
  latency_ms: number | null;
  estimated_cost_usd: number | null;
  parse_ok: boolean;
  finish_reason: string | null;
  resolved_model: string | null;
};

export type AnswersPageResponse = {
  page: number;
  page_size: number;
  total: number;
  items: ModelAnswerListItem[];
};

export type AnswerDetail = {
  run_id: string;
  task_index: number;
  task_id: string;
  patient_id: string | null;
  snapshot_date: string | null;
  context_arm: string | null;
  resolved_model: string | null;
  requested_model: string | null;
  provider: string | null;
  finish_reason: string | null;
  parse_ok: boolean;
  latency_ms: number | null;
  total_tokens: number | null;
  input_tokens: number | null;
  output_tokens: number | null;
  reasoning_tokens: number | null;
  estimated_cost_usd: number | null;
  exp3_focus_score: number | null;
  exp4_diagnostic_score: number | null;
  future_issue_recall: number | null;
  history_relevance_recall: number | null;
  grounded_evidence_rate: number | null;
  hallucination_rate: number | null;
  raw_text: string;
  parsed_json: unknown;
  score_json: unknown;
  usage_json: unknown;
};

export type AnswerReviewBundle = {
  answer: AnswerDetail & { source_file: string | null };
  task: Record<string, unknown> | null;
  task_file: string | null;
  chart_snapshot: unknown;
  full_raw_chart_until_visit: unknown;
  full_raw_chart_until_anchor: unknown;
  ground_truth: unknown;
  context_packet: unknown;
  prompt: unknown;
  context_status: "exact_context_available" | "exact_context_not_persisted_for_this_run";
};

export type SourceChartSectionRow = Record<string, string | number | boolean | null | string[]>;

export type SourceChartBundle = {
  patient_id: string;
  source_root: string;
  source_status: "matched" | "not_found" | "unreadable";
  bundle_path: string | null;
  chart: {
    demographics: Record<string, unknown>;
    encounters: SourceChartSectionRow[];
    conditions: SourceChartSectionRow[];
    medications: SourceChartSectionRow[];
    observations: SourceChartSectionRow[];
    procedures: SourceChartSectionRow[];
    counts: Record<string, number>;
  } | null;
  bundle_meta: Record<string, unknown> | null;
  raw_bundle?: unknown;
};

export type PoorTaskRow = {
  run_id: string;
  task_index: number;
  task_id: string;
  patient_id: string | null;
  context_arm: string | null;
  exp3_focus_score: number | null;
  exp4_diagnostic_score: number | null;
  future_issue_recall: number | null;
  grounded_evidence_rate: number | null;
  hallucination_rate: number | null;
  total_tokens: number | null;
  latency_ms: number | null;
  parse_ok: boolean;
  finish_reason: string | null;
};

export type TaskByArmRow = {
  run_id: string;
  task_index: number;
  context_arm: string | null;
  exp3_focus_score: number | null;
  exp4_diagnostic_score: number | null;
  total_tokens: number | null;
  latency_ms: number | null;
  parsed_json: unknown;
};
