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
  tool_ids?: string[];
  tool_call_limit?: number;
};
export type WorkspaceTool = {
  id: string;
  name: string;
  description: string;
  input_schema: Record<string, unknown>;
  source: "builtin" | "composio";
  connection_id: string | null;
  connection_name?: string | null;
  read_only: boolean;
};
export type ComposioToolkit = {
  slug: string;
  name: string;
  description: string;
  logo: string | null;
  categories: string[];
};
export type ComposioToolkitPage = {
  items: ComposioToolkit[];
  next_cursor: string | null;
};
export type ComposioStatus = { configured: boolean; message: string | null };
export type ToolConnection = {
  id: string;
  workspace_id: string;
  name: string;
  server_key: string;
  status: "pending" | "connected" | "reconnect";
  tools: WorkspaceTool[];
  created_at: string;
  updated_at: string;
};
export type ComposioConnectionStart = { connection: ToolConnection; connect_url: string | null };
export type ToolInvocation = {
  id: string;
  tool_id: string;
  status: "succeeded" | "failed";
  output: unknown;
  error: string | null;
  created_at: string;
};
export type Provider = {
  provider: string;
  name: string;
  suggested_models: string[];
  configured: boolean;
  source: "workspace" | "environment" | "none";
};
export type WorkflowNodeType = "start" | "agent" | "tool" | "approval" | "end";
export type WorkflowInputMapping = Record<string, { source: string; field?: string }>;
export type WorkflowNode = {
  id: string;
  type: WorkflowNodeType;
  agent_id?: string | null;
  output_format?: "text" | "json" | null;
  input_mapping?: WorkflowInputMapping | null;
};
export type WorkflowEdge = { source: string; target: string };
export type WorkflowDefinition = { version: 2; nodes: WorkflowNode[]; edges: WorkflowEdge[] };
export type LegacyWorkflowDefinition = {
  version: 1;
  nodes: { id: string; type: WorkflowNodeType | "save_result" }[];
};
export type WorkflowLayout = Record<string, { x: number; y: number }>;
export type Workflow = Workspace & {
  workspace_id: string;
  agent_id: string;
  definition: LegacyWorkflowDefinition | WorkflowDefinition;
  draft_definition?: WorkflowDefinition;
  layout?: WorkflowLayout;
  published_version?: number | null;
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
  workflow_definition?: LegacyWorkflowDefinition | WorkflowDefinition;
  workflow_version?: number | null;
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
    const validationMessage = Array.isArray(detail) && detail.find((issue) => typeof issue?.msg === "string")?.msg;
    throw new Error(typeof detail === "string" ? detail : validationMessage || `Request failed (${response.status})`);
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
