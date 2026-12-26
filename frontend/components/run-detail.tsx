"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Check, Database, Radio, ShieldCheck, X } from "lucide-react";
import { useEffect, useState } from "react";
import { Button, StatusBadge } from "@/components/ui/primitives";
import { DetailIcon, PageHeading } from "@/components/studio-views";
import { WorkflowVisual } from "@/components/workflow-visual";
import { api, elapsed, formatDate, post, type ExecutionEvent, type Run, type Workflow } from "@/lib/api";

function callInput(input: unknown) {
  if (input && typeof input === "object" && "kind" in input && input.kind === "agent_tool" && "arguments" in input) {
    return input.arguments;
  }
  return input;
}

export function RunDetail({ id, workspaceId, workflows, back }: {
  id: string; workspaceId: string; workflows: Workflow[]; back: () => void;
}) {
  const client = useQueryClient();
  const [events, setEvents] = useState<ExecutionEvent[]>([]);
  const [connected, setConnected] = useState(false);
  const query = useQuery({
    queryKey: ["run", id],
    queryFn: () => api<Run>(`/runs/${id}`),
    refetchInterval: (q) => ["queued", "running"].includes(q.state.data?.status || "") ||
      (q.state.data?.status === "awaiting_approval" && q.state.data.approvals?.some((approval) => !!approval.decision)) ? 8000 : false,
  });
  useEffect(() => {
    const stream = new EventSource(`/api/runs/${id}/events`);
    let timer: ReturnType<typeof setTimeout> | undefined;
    stream.onopen = () => setConnected(true);
    stream.onerror = () => setConnected(false);
    const onExecution = (event: MessageEvent<string>) => {
      try {
        const entry = JSON.parse(event.data) as ExecutionEvent;
        setEvents((old) => old.some((item) => item.sequence === entry.sequence) ? old : [...old, entry].slice(-100));
        clearTimeout(timer);
        timer = setTimeout(() => {
          void client.invalidateQueries({ queryKey: ["run", id] });
          void client.invalidateQueries({ queryKey: ["runs", workspaceId] });
          void client.invalidateQueries({ queryKey: ["approvals", workspaceId] });
        }, 150);
      } catch { /* Ignore malformed event data. */ }
    };
    stream.addEventListener("execution", onExecution);
    return () => { clearTimeout(timer); stream.close(); };
  }, [client, id, workspaceId]);
  const decision = useMutation({
    mutationFn: (value: "approve" | "reject") => post<Run>(`/runs/${id}/approval`, { decision: value }),
    onSuccess: (run) => {
      client.setQueryData(["run", id], run);
      void client.invalidateQueries({ queryKey: ["runs", workspaceId] });
      void client.invalidateQueries({ queryKey: ["approvals", workspaceId] });
    },
  });
  if (query.isLoading) return <div className="loading-panel">Loading run details…</div>;
  if (query.isError || !query.data) return <div className="error-panel" role="alert">Unable to load this run. <Button variant="secondary" size="small" onClick={() => void query.refetch()}>Retry</Button></div>;
  const run = query.data;
  const workflow = workflows.find((w) => w.id === run.workflow_id);
  const recordedDecision = run.approvals?.find((approval) => approval.decision)?.decision;
  return <>
    <button className="back-link" onClick={back}><ArrowLeft size={16} />Back to run history</button>
    <PageHeading eyebrow={`Run #${id.slice(0, 8)}`} title={workflow?.name || "Run details"}
      description={`Started ${formatDate(run.created_at)}`} action={<StatusBadge status={run.status} />} />
    <div className="run-summary">
      <div><DetailIcon kind="time" /><span><small>Duration</small><strong>{elapsed(run.created_at, run.updated_at)}</strong></span></div>
      <div><DetailIcon kind="usage" /><span><small>Input tokens</small><strong>{run.usage?.input_tokens?.toLocaleString() ?? "—"}</strong></span></div>
      <div><DetailIcon kind="usage" /><span><small>Output tokens</small><strong>{run.usage?.output_tokens?.toLocaleString() ?? "—"}</strong></span></div>
      <div><DetailIcon kind="usage" /><span><small>Total tokens</small><strong>{run.usage?.total_tokens?.toLocaleString() ?? "—"}</strong></span></div>
    </div>
    {(typeof run.usage?.prompt_cache_hit_tokens === "number" || typeof run.usage?.prompt_cache_miss_tokens === "number") &&
      <section className="cache-usage" aria-label="Prompt cache usage">
        <span className="cache-title"><Database size={16} />Prompt cache</span>
        <span>Hit tokens <strong>{run.usage.prompt_cache_hit_tokens?.toLocaleString() ?? "—"}</strong></span>
        <span>Miss tokens <strong>{run.usage.prompt_cache_miss_tokens?.toLocaleString() ?? "—"}</strong></span>
      </section>}
    <section className="panel blueprint-panel">
      <div className="panel-header"><div><h2>Execution progress</h2><p>Node status for this run.</p></div>
        <span className="connection-tag"><Radio size={14} />{connected ? "Live stream" : "Connecting"}</span></div>
      <WorkflowVisual nodes={run.nodes} runStatus={run.status} />
    </section>
    {run.status === "awaiting_approval" && <section className="approval-panel">
      <div className="section-title"><span className="section-icon tone-amber"><ShieldCheck size={20} /></span>
        <div><h2>Approval required</h2><p>Review the proposed response below before saving it.</p></div></div>
      <div className="approval-output"><strong>Proposed output</strong><pre className="text-content">{run.output || "No output available yet."}</pre></div>
      {recordedDecision ? <p className="decision-recorded" role="status">Decision recorded. The workflow is resuming.</p> : <div className="approval-actions">
        <Button variant="secondary" disabled={decision.isPending} onClick={() => decision.mutate("reject")}><X size={16} />Reject</Button>
        <Button disabled={decision.isPending} onClick={() => decision.mutate("approve")}><Check size={16} />Approve and save</Button>
      </div>}
      {decision.isError && <div className="form-error" role="alert">{decision.error.message}</div>}
    </section>}
    <div className="detail-grid">
      <section className="panel detail-panel"><div className="panel-header"><div className="section-title"><span className="section-icon tone-blue"><DetailIcon kind="input" /></span><h2>Input</h2></div></div>
        <pre className="text-content">{run.input}</pre></section>
      {run.status !== "awaiting_approval" && <section className="panel detail-panel"><div className="panel-header"><div className="section-title"><span className="section-icon tone-violet"><DetailIcon kind="output" /></span>
        <h2>Output</h2></div></div>
        <pre className="text-content">{run.output || "No output available yet."}</pre>
        {run.error && <div className="form-error" role="alert">{run.error}</div>}</section>}
    </div>
    <section className="panel list-panel"><div className="panel-header"><div><h2>Tool calls</h2><p>Inputs and outputs recorded for this execution.</p></div>
      <span className="count-tag">{run.tool_operations.length} calls</span></div>
      {run.tool_operations.length > 0 ? <div className="item-list">{run.tool_operations.map((operation) => <div className="tool-entry" key={operation.id}>
        <div className="list-item"><div className="list-copy"><strong>{operation.tool}</strong><small>{formatDate(operation.created_at)}</small></div><StatusBadge status={operation.status} /></div>
        <details><summary>Inspect call</summary><div className="operation-data">
          <div><strong>Arguments</strong><pre className="text-content">{JSON.stringify(callInput(operation.input), null, 2) ?? "—"}</pre></div>
          <div><strong>Output</strong><pre className="text-content">{JSON.stringify(operation.output, null, 2) ?? "—"}</pre></div>
        </div></details>
      </div>)}</div> : <div className="empty-inline">No tool calls have been recorded for this run.</div>}
    </section>
    <section className="panel list-panel"><div className="panel-header"><div><h2>Execution events</h2><p>Ordered events streamed from the run.</p></div></div>
      {events.length ? <div className="event-list">{[...events].reverse().map((event) => <div className="event-row" key={event.sequence}>
        <span className="event-sequence">{String(event.sequence).padStart(2, "0")}</span><strong>{event.type.replaceAll("_", " ")}</strong><small>{formatDate(event.created_at)}</small>
      </div>)}</div> : <div className="empty-inline">Events will appear when the stream connects.</div>}
    </section>
  </>;
}
