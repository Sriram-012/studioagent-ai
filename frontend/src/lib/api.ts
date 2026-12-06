export const API_URL = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/$/, "");

export type Preset = { id: string; label: string; description: string };
export type ToolInfo = { name: string; provider: string; tasks: string[]; tier: string; est_cost_usd: number; available: boolean };
export type AppConfig = {
  providers: Record<string, boolean>;
  generation_enabled: boolean;
  llm_enabled: boolean;
  access_token_required: boolean;
  limits: {
    max_upload_mb: number;
    max_prompt_chars: number;
    daily_budget_usd: number;
    spent_today_usd: number;
    daily_generation_limit?: number;
    generations_today?: number;
    max_cost_per_request_usd: number;
    max_retries: number;
  };
  presets: Preset[];
  tools: ToolInfo[];
  cost_note: string;
};
export type Health = {
  status: string;
  database: { ok: boolean; dialect: string };
  redis: { ok: boolean; backend: string };
  providers: Record<string, boolean>;
};
export type TimelineEntry = { node: string; label: string; status: string; duration_ms: number; detail: string };
export type Job = {
  id: string;
  status: "queued" | "running" | "success" | "failed";
  timeline: TimelineEntry[];
  generation_id: string | null;
  error: string | null;
  error_code: string | null;
  cache_hit?: boolean;
};
export type Generation = {
  id: string;
  created_at: string;
  prompt: string;
  refined_prompt: string | null;
  preset: string | null;
  task_type: string | null;
  status: string;
  provider: string | null;
  model: string | null;
  cost_usd: number;
  cost_is_estimated: boolean;
  latency_ms: number;
  retries: number;
  fallback_used: boolean;
  cache_hit: boolean;
  error: string | null;
  timeline: TimelineEntry[] | null;
  has_output: boolean;
  accepted?: boolean | null;
  has_input?: boolean;
};
export type Metrics = {
  total_generations: number;
  successful: number;
  failed: number;
  task_success_rate: number | null;
  avg_latency_ms: number | null;
  total_cost_usd: number;
  total_retries: number;
  fallback_count: number;
  feedback_accepted: number;
  feedback_rejected: number;
  acceptance_rate: number | null;
};

export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string) {
    super(message);
  }
}

export function getToken(): string {
  if (typeof window === "undefined") return "";
  return window.localStorage.getItem("studioagent_token") || "";
}
export function setToken(value: string) {
  window.localStorage.setItem("studioagent_token", value);
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  const token = getToken();
  if (token) headers.set("X-Access-Token", token);
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, { ...init, headers });
  } catch {
    throw new ApiError(0, "network_error", `Cannot reach the backend at ${API_URL}`);
  }
  if (!res.ok) {
    let code = "error";
    let message = `Request failed with status ${res.status}`;
    try {
      const body = await res.json();
      code = body.error?.code ?? code;
      message = body.error?.message ?? message;
    } catch {
      /* ignore non-JSON error bodies */
    }
    throw new ApiError(res.status, code, message);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

export const api = {
  health: () => request<Health>("/health"),
  config: () => request<AppConfig>("/api/config"),
  metrics: () => request<Metrics>("/api/metrics"),
  history: () => request<{ items: Generation[] }>("/api/generations?limit=60"),
  generation: (id: string) => request<Generation>(`/api/generations/${id}`),
  job: (id: string) => request<Job>(`/api/jobs/${id}`),
  create: (form: FormData) => request<{ job_id: string }>("/api/generations", { method: "POST", body: form }),
  feedback: (id: string, accepted: boolean) =>
    request(`/api/generations/${id}/feedback`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ accepted }),
    }),
  remove: (id: string) => request<void>(`/api/generations/${id}`, { method: "DELETE" }),
};

export function imageUrl(id: string, kind: "input" | "output" = "output", opts: { download?: boolean; format?: string } = {}) {
  const q = new URLSearchParams({ kind });
  if (opts.download) q.set("download", "true");
  if (opts.format) q.set("format", opts.format);
  return `${API_URL}/api/generations/${id}/image?${q.toString()}`;
}

export async function downloadImage(id: string, format?: string) {
  const res = await fetch(imageUrl(id, "output", { download: true, format }));
  if (!res.ok) throw new ApiError(res.status, "download_failed", "Download failed");
  const blob = await res.blob();
  const ext = format === "jpeg" ? "jpg" : format || (blob.type.split("/")[1] || "png").replace("jpeg", "jpg");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `studioagent-${id.slice(0, 8)}.${ext}`;
  a.click();
  URL.revokeObjectURL(a.href);
}
