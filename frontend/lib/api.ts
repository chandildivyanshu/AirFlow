export type Workspace = {
  id: string;
  name: string;
  created_at: string;
  updated_at: string;
};
export type Agent = Workspace & {
  workspace_id: string;
  instructions: string;
  provider: string | null;
  model: string;
};
export type Provider = {
  provider: string;
  name: string;
  suggested_models: string[];
  configured: boolean;
  source: "workspace" | "environment" | "none";
};
export type Workflow = Workspace & {
  workspace_id: string;
  agent_id: string;
  definition: { version: number; nodes: { id: string; type: string }[] };
};
export type RunStatus = "queued" | "running" | "awaiting_approval" | "completed" | "rejected" | "failed";
export type RunNode = {
  id: string;
  node: string;
  status: string;
  started_at: string | null;
  finished_at: string | null;
  detail: Record<string, unknown> | null;
};
export type Approval = {
  id: string;
  run_id: string;
  status: string;
  decision: string | null;
  created_at: string;
  decided_at: string | null;
};
export type ToolOperation = {
  id: string;
  tool: string;
  status: string;
  input: unknown;
  output: unknown;
  created_at: string;
};
export type Run = {
  id: string;
  workspace_id: string;
  workflow_id: string;
  thread_id: string;
  status: RunStatus;
  input: string;
  output: string | null;
  error: string | null;
  usage: {
    input_tokens?: number;
    output_tokens?: number;
    total_tokens?: number;
    prompt_cache_hit_tokens?: number;
    prompt_cache_miss_tokens?: number;
  };
  created_at: string;
  updated_at: string;
  nodes: RunNode[];
  approvals: Approval[];
  tool_operations: ToolOperation[];
};
export type ExecutionEvent = {
  id: number;
  run_id: string;
  sequence: number;
  type: string;
  data: Record<string, unknown>;
  created_at: string;
};

export async function api<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`/api${path}`, {
    ...options,
    headers: { "Content-Type": "application/json", ...options?.headers },
    cache: "no-store",
  });
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const detail = body?.detail;
    throw new Error(typeof detail === "string" ? detail : `Request failed (${response.status})`);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

export function post<T>(path: string, body: unknown): Promise<T> {
  return api<T>(path, { method: "POST", body: JSON.stringify(body) });
}

export function formatDate(value: string) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" }).format(date);
}

export function elapsed(start: string, end: string) {
  const ms = new Date(end).getTime() - new Date(start).getTime();
  if (!Number.isFinite(ms) || ms < 0) return "—";
  if (ms < 1000) return `${ms} ms`;
  return `${(ms / 1000).toFixed(1)} s`;
}
