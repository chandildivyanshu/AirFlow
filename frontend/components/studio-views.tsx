import {
  Activity, ArrowDownRight, ArrowRight, Bot, Check,
  Cable, Clock3, Compass, FileText, GitBranch, Layers3, Play, PlugZap, Plus, ShieldCheck, Sparkles, Wrench,
  Workflow as WorkflowIcon, type LucideIcon,
} from "lucide-react";
import { Button, StatusBadge } from "@/components/ui/primitives";
import { WorkflowVisual } from "@/components/workflow-visual";
import { elapsed, formatDate, type Agent, type Approval, type Provider, type Run, type Workflow, type Workspace } from "@/lib/api";
import { cn } from "@/lib/utils";
import { agentModelLabel, agentReady } from "@/lib/models";

export type View = "overview" | "workflows" | "agents" | "tools" | "marketplace" | "connections" | "runs" | "approvals" | "providers";
export const navItems: { id: View; label: string; icon: LucideIcon }[] = [
  { id: "overview", label: "Overview", icon: Layers3 },
  { id: "workflows", label: "Workflows", icon: GitBranch },
  { id: "agents", label: "Agents", icon: Bot },
  { id: "tools", label: "Tools", icon: Wrench },
  { id: "marketplace", label: "Marketplace", icon: Compass },
  { id: "connections", label: "Connections", icon: Cable },
  { id: "runs", label: "Run history", icon: Activity },
  { id: "approvals", label: "Approvals", icon: ShieldCheck },
  { id: "providers", label: "Providers", icon: PlugZap },
];

type Common = {
  workspace?: Workspace;
  agents: Agent[];
  workflows: Workflow[];
  runs: Run[];
  approvals: Approval[];
  providers: Provider[];
  navigate: (view: View) => void;
  openWorkspace: () => void;
  openAgent: (agent?: Agent) => void;
  openWorkflow: () => void;
  openRun: () => void;
  runWorkflow: (id: string) => void;
  selectRun: (id: string) => void;
};

export function PageHeading({ eyebrow, title, description, action }: {
  eyebrow: string; title: string; description: string; action?: React.ReactNode;
}) {
  return <div className="page-heading">
    <div><div className="eyebrow"><span />{eyebrow}</div><h1>{title}</h1><p>{description}</p></div>
    {action && <div className="heading-action">{action}</div>}
  </div>;
}

export function RunsTable({ runs, workflows, selectRun, compact = false }: {
  runs: Run[]; workflows: Workflow[]; selectRun: (id: string) => void; compact?: boolean;
}) {
  if (!runs.length) return <div className="empty-state">
    <span className="empty-icon"><Activity size={22} /></span>
    <strong>No runs yet</strong>
    <p>Your workflow executions will appear here.</p>
  </div>;
  return <div className="table-scroll"><table className="data-table">
    <thead><tr><th>Workflow</th><th>Status</th><th>Started</th>{!compact && <th>Duration</th>}<th><span className="sr-only">Open</span></th></tr></thead>
    <tbody>{runs.map((run) => <tr key={run.id}>
      <td><button className="table-link" onClick={() => selectRun(run.id)}>{workflows.find((w) => w.id === run.workflow_id)?.name || "Workflow"}<small>#{run.id.slice(0, 8)}</small></button></td>
      <td><StatusBadge status={run.status} /></td>
      <td className="table-muted">{formatDate(run.created_at)}</td>
      {!compact && <td className="table-muted">{elapsed(run.created_at, run.updated_at)}</td>}
      <td><button className="row-open" onClick={() => selectRun(run.id)} aria-label="Open run"><ArrowRight size={16} /></button></td>
    </tr>)}</tbody>
  </table></div>;
}

export function Overview(props: Common) {
  const { workspace, agents, workflows, runs, approvals, providers, navigate, openWorkspace, openAgent, openWorkflow, openRun, selectRun } = props;
  const setup = [
    { label: "Create workspace", description: "Give your work a home.", done: !!workspace, action: openWorkspace },
    { label: "Configure a provider", description: "Add a server-side API key.", done: providers.some((p) => p.configured), action: () => navigate("providers") },
    { label: "Add an agent", description: "Define its instructions and model.", done: agents.length > 0, action: agents.length ? () => navigate("agents") : () => openAgent() },
    { label: "Create a workflow", description: "Connect your agent to the template.", done: workflows.length > 0, action: workflows.length ? () => navigate("workflows") : openWorkflow },
    { label: "Run the workflow", description: "Start a manual execution.", done: runs.length > 0, action: openRun },
  ];
  const progress = setup.filter((step) => step.done).length;
  const nextStep = setup.find((step) => !step.done);
  const tokens = runs.reduce((total, run) => total + (run.usage?.total_tokens || 0), 0);
  return <>
    <PageHeading eyebrow="Workspace / Overview" title="Workspace overview"
      description="Your workflows and recent runs, in one place."
      action={<Button onClick={openRun}><Play size={16} fill="currentColor" />Run workflow</Button>} />
    <div className="overview-sections">
      {nextStep && <section className="onboarding-panel" aria-labelledby="setup-title">
        <div className="onboarding-top"><div><div className="eyebrow"><span />Setup guide</div>
          <h2 id="setup-title">Getting started</h2><p>Set up your first workflow execution.</p></div>
          <span className="progress-count">{progress} of {setup.length} complete</span></div>
        <div className="setup-progress" role="progressbar" aria-label="Workspace setup" aria-valuemin={0} aria-valuemax={setup.length} aria-valuenow={progress}>
          <span style={{ width: `${progress / setup.length * 100}%` }} /></div>
        <div className="setup-list">{setup.map((step, index) => {
          const label = <>
            <span className={cn("step-number", step.done && "step-done")}>{step.done ? <Check size={13} /> : index + 1}</span>
            <span><strong>{step.label}</strong><small>{step.description}</small></span>
          </>;
          return step === nextStep
            ? <button className="setup-step setup-current" key={step.label} onClick={step.action}>{label}<ArrowRight className="step-arrow" size={15} /></button>
            : <div className="setup-step setup-readonly" key={step.label}>{label}</div>;
        })}</div>
      </section>}
      <section className="overview-section" aria-labelledby="overview-workflows">
        <div className="overview-section-heading"><h2 id="overview-workflows">Workflows</h2>
          <Button variant="ghost" size="small" onClick={() => navigate("workflows")}>View all <ArrowRight size={15} /></Button></div>
        {workflows.length ? <div className="overview-rows">{workflows.slice(0, 5).map((workflow) =>
          <button className="overview-row workflow-overview-row" key={workflow.id} onClick={() => navigate("workflows")}>
            <span className="list-icon tone-violet"><GitBranch size={19} /></span>
            <span className="list-copy"><strong>{workflow.name}</strong><small>Start → Agent → Approval → Save result → End</small></span>
            <ArrowRight className="step-arrow" size={17} /></button>)}</div> :
          <div className="overview-empty"><span className="list-icon tone-violet"><GitBranch size={19} /></span>
            <div className="list-copy"><strong>No workflows yet</strong><small>Create a workflow when your agent is ready.</small></div>
            <Button variant="secondary" size="small" onClick={openWorkflow}>Create workflow</Button></div>}
      </section>
      <section className="overview-section" aria-labelledby="overview-runs">
        <div className="overview-section-heading"><h2 id="overview-runs">Recent runs</h2>
          <Button variant="ghost" size="small" onClick={() => navigate("runs")}>View all <ArrowRight size={15} /></Button></div>
        {runs.length ? <div className="overview-rows">{runs.slice(0, 5).map((run) =>
          <button className="overview-row" key={run.id} onClick={() => selectRun(run.id)}>
            <span className="list-icon tone-blue"><Activity size={19} /></span>
            <span className="list-copy"><strong>Run #{run.id.slice(0, 8)}</strong>
              <small>{workflows.find((workflow) => workflow.id === run.workflow_id)?.name || "Workflow"} · {formatDate(run.created_at)}</small></span>
            <StatusBadge status={run.status} /><ArrowRight className="step-arrow" size={17} /></button>)}</div> :
          <div className="overview-empty"><span className="list-icon tone-blue"><Activity size={19} /></span>
            <div className="list-copy"><strong>No runs yet</strong><small>Your workflow executions will appear here.</small></div></div>}
      </section>
      {runs.length > 0 && <div className="overview-totals" aria-label="Execution totals">
        <span><strong>{runs.length}</strong> total {runs.length === 1 ? "run" : "runs"}</span>
        <span><strong>{runs.filter((run) => run.status === "completed").length}</strong> completed</span>
        <span><strong>{approvals.length}</strong> pending {approvals.length === 1 ? "approval" : "approvals"}</span>
        <span><strong>{tokens.toLocaleString()}</strong> {tokens === 1 ? "token" : "tokens"} used</span>
      </div>}
    </div>
  </>;
}

export function WorkflowsView(props: Common) {
  return <>
    <PageHeading eyebrow="Workflow library" title="Workflows" description="Manage the workflows available in this workspace."
      action={<Button onClick={props.openWorkflow}><Plus size={17} />Create workflow</Button>} />
    <section className="panel blueprint-panel">
      <div className="panel-header"><div className="section-title"><span className="section-icon tone-violet"><WorkflowIcon size={19} /></span>
        <div><div className="title-line"><h2>Agent approval workflow</h2><span className="template-tag">V1 template</span></div>
          <p>Generate a response, review it, and save the approved result.</p></div></div></div>
      <WorkflowVisual />
      <div className="canvas-footer"><span><span className="tiny-dot" />Fixed sequence</span><span>5 nodes</span></div>
    </section>
    <section className="panel list-panel">
      <div className="panel-header"><div><h2>Workspace workflows</h2><p>Instances of the approval template.</p></div></div>
      {props.workflows.length ? <div className="item-list">{props.workflows.map((w) => {
        const agent = props.agents.find((a) => a.id === w.agent_id);
        const ready = agentReady(agent, props.providers);
        return <div className="list-item" key={w.id}>
        <span className="list-icon tone-violet"><GitBranch size={18} /></span>
        <div className="list-copy"><strong>{w.name}</strong><small>Agent · {agent?.name || "Unknown agent"}{!ready ? " · Setup required" : ""}</small></div>
        <Button variant="secondary" size="small" onClick={() => props.runWorkflow(w.id)}>{ready && <Play size={14} />}{ready ? "Run" : "Configure"}</Button>
      </div>; })}</div> : <div className="empty-state"><span className="empty-icon"><GitBranch size={22} /></span>
        <strong>No workspace workflows</strong><p>Create a workflow from the template to start running it.</p>
        <Button variant="secondary" size="small" onClick={props.openWorkflow}><Plus size={15} />Create workflow</Button>
      </div>}
    </section>
  </>;
}

export function AgentsView(props: Common) {
  return <>
    <PageHeading eyebrow="Agent library" title="Agents" description="Configure reusable agents for your workspace workflows."
      action={<Button onClick={() => props.openAgent()}><Plus size={17} />Create agent</Button>} />
    <section className="panel list-panel">
      <div className="panel-header"><div><h2>Workspace agents</h2><p>Instructions, model settings, and tool access.</p></div><span className="count-tag">{props.agents.length} agents</span></div>
      {props.agents.length ? <div className="item-list">{props.agents.map((a) => <div className="list-item" key={a.id}>
        <span className="list-icon tone-violet"><Bot size={19} /></span>
        <div className="list-copy"><strong>{a.name}</strong><small>{agentModelLabel(a, props.providers)} · {a.tool_ids?.length || 0} tools · Up to {a.tool_call_limit ?? 5} calls</small><small>{a.instructions}</small>
          {!agentReady(a, props.providers) && <small className="setup-required">Setup required</small>}</div>
        <Button variant="secondary" size="small" onClick={() => props.openAgent(a)}>Edit</Button>
      </div>)}</div> : <div className="empty-state"><span className="empty-icon"><Bot size={22} /></span>
        <strong>No agents yet</strong><p>Create an agent with instructions and a model to use in workflows.</p>
        <Button variant="secondary" size="small" onClick={() => props.openAgent()}><Plus size={15} />Create agent</Button>
      </div>}
    </section>
  </>;
}

export function RunsView(props: Common) {
  return <>
    <PageHeading eyebrow="Execution log" title="Run history" description="Inspect execution status, output, and usage."
      action={<Button onClick={props.openRun}><Play size={16} fill="currentColor" />Run workflow</Button>} />
    <section className="panel list-panel"><div className="panel-header"><div><h2>All runs</h2><p>Execution history for this workspace.</p></div>
      <span className="count-tag">{props.runs.length} runs</span></div>
      <RunsTable runs={props.runs} workflows={props.workflows} selectRun={props.selectRun} />
    </section>
  </>;
}

export function ApprovalsView(props: Common) {
  return <>
    <PageHeading eyebrow="Human review" title="Approvals" description="Review paused executions before their results are saved." />
    <section className="panel list-panel"><div className="panel-header"><div><h2>Pending approvals</h2><p>Decisions waiting for your review.</p></div>
      <span className="count-tag">{props.approvals.length} pending</span></div>
      {props.approvals.length ? <div className="item-list">{props.approvals.map((a) => <div className="list-item" key={a.id}>
        <span className="list-icon tone-amber"><ShieldCheck size={19} /></span>
        <div className="list-copy"><strong>Run #{a.run_id.slice(0, 8)}</strong><small>Requested {formatDate(a.created_at)}</small></div>
        <Button variant="secondary" size="small" onClick={() => props.selectRun(a.run_id)}>Review <ArrowRight size={15} /></Button>
      </div>)}</div> : <div className="empty-state"><span className="empty-icon"><ShieldCheck size={22} /></span>
        <strong>All caught up</strong><p>No executions are waiting for approval.</p></div>}
    </section>
  </>;
}

export function DetailIcon({ kind }: { kind: "input" | "output" | "time" | "usage" }) {
  const icons = { input: FileText, output: Sparkles, time: Clock3, usage: ArrowDownRight };
  const Icon = icons[kind];
  return <Icon size={17} />;
}
