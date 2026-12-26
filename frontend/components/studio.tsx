"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertCircle, Check, ChevronDown, Circle, Menu, Plus, Server, X } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { FormDialog, type DialogState, type FormValues } from "@/components/form-dialog";
import { RunDetail } from "@/components/run-detail";
import { ProviderSettings } from "@/components/provider-settings";
import { ToolsView } from "@/components/tool-views";
import { ConnectionsView } from "@/components/composio-connections";
import { MarketplaceView } from "@/components/composio-marketplace";
import { AgentsView, ApprovalsView, navItems, Overview, RunsView, WorkflowsView, type View } from "@/components/studio-views";
import { Button } from "@/components/ui/primitives";
import { api, post, type Agent, type Approval, type Provider, type Run, type Workflow, type Workspace, type WorkspaceTool } from "@/lib/api";
import { cn } from "@/lib/utils";
import { agentReady, providerFor } from "@/lib/models";

function parseLocation() {
  const params = new URLSearchParams(window.location.search);
  const raw = params.get("view");
  const view: View = navItems.some((item) => item.id === raw) ? raw as View : "overview";
  return { view, runId: params.get("run") || "", workspaceId: params.get("workspace") || "" };
}

export function Studio() {
  const client = useQueryClient();
  const [view, setView] = useState<View>("overview");
  const [runId, setRunId] = useState("");
  const [selectedWorkspace, setSelectedWorkspace] = useState("");
  const [dialog, setDialog] = useState<DialogState | null>(null);
  const [menuOpen, setMenuOpen] = useState(false);
  const [notice, setNotice] = useState("");
  useEffect(() => {
    const sync = () => {
      const location = parseLocation();
      setView(location.view);
      setRunId(location.runId);
      setSelectedWorkspace(location.workspaceId || window.localStorage.getItem("studio.workspace") || "");
      const url = new URL(window.location.href);
      if (url.searchParams.get("new") === "workspace") {
        setDialog({ kind: "workspace" });
        url.searchParams.delete("new");
        window.history.replaceState(null, "", `${url.pathname}${url.search}${url.hash}`);
      }
    };
    sync();
    window.addEventListener("popstate", sync);
    return () => window.removeEventListener("popstate", sync);
  }, []);
  useEffect(() => {
    if (!menuOpen) return;
    const closeOnEscape = (event: KeyboardEvent) => { if (event.key === "Escape") setMenuOpen(false); };
    window.addEventListener("keydown", closeOnEscape);
    return () => window.removeEventListener("keydown", closeOnEscape);
  }, [menuOpen]);
  useEffect(() => {
    if (!notice) return;
    const timer = setTimeout(() => setNotice(""), 4000);
    return () => clearTimeout(timer);
  }, [notice]);

  const workspacesQuery = useQuery({ queryKey: ["workspaces"], queryFn: () => api<Workspace[]>("/workspaces") });
  const workspaces = workspacesQuery.data || [];
  const workspace = workspaces.find((w) => w.id === selectedWorkspace) || workspaces[0];
  const workspaceId = workspace?.id || "";
  const agentsQuery = useQuery({
    queryKey: ["agents", workspaceId], queryFn: () => api<Agent[]>(`/workspaces/${workspaceId}/agents`), enabled: !!workspaceId,
  });
  const providersQuery = useQuery({
    queryKey: ["providers", workspaceId], queryFn: () => api<Provider[]>(`/workspaces/${workspaceId}/providers`), enabled: !!workspaceId,
  });
  const toolsQuery = useQuery({
    queryKey: ["tools", workspaceId], queryFn: () => api<WorkspaceTool[]>(`/workspaces/${workspaceId}/tools`),
    enabled: !!workspaceId && dialog?.kind === "agent",
  });
  const workflowsQuery = useQuery({
    queryKey: ["workflows", workspaceId], queryFn: () => api<Workflow[]>(`/workspaces/${workspaceId}/workflows`), enabled: !!workspaceId,
  });
  const runsQuery = useQuery({
    queryKey: ["runs", workspaceId], queryFn: () => api<Run[]>(`/workspaces/${workspaceId}/runs`),
    enabled: !!workspaceId, refetchInterval: 10000,
  });
  const approvalsQuery = useQuery({
    queryKey: ["approvals", workspaceId], queryFn: () => api<Approval[]>(`/workspaces/${workspaceId}/approvals`),
    enabled: !!workspaceId, refetchInterval: 10000,
  });
  const agents = agentsQuery.data || [];
  const providers = providersQuery.data || [];
  const workflows = workflowsQuery.data || [];
  const runs = [...(runsQuery.data || [])].sort((a, b) => b.created_at.localeCompare(a.created_at));
  const approvals = approvalsQuery.data || [];
  const apiError = workspacesQuery.isError || (!!workspaceId && [agentsQuery, workflowsQuery, runsQuery, approvalsQuery, providersQuery].some((q) => q.isError));
  const workspaceLoading = workspacesQuery.isLoading || (!!workspaceId &&
    [agentsQuery, workflowsQuery, runsQuery, approvalsQuery, providersQuery].some((q) => q.isLoading));

  function updateLocation(nextView: View, nextRun = "", nextWorkspace = workspaceId) {
    const params = new URLSearchParams();
    if (nextView !== "overview") params.set("view", nextView);
    if (nextRun) params.set("run", nextRun);
    if (nextWorkspace) params.set("workspace", nextWorkspace);
    const query = params.toString();
    window.history.pushState(null, "", `/workspace${query ? `?${query}` : ""}`);
    setView(nextView);
    setRunId(nextRun);
    setMenuOpen(false);
    window.scrollTo(0, 0);
  }
  function chooseWorkspace(id: string) {
    setSelectedWorkspace(id);
    window.localStorage.setItem("studio.workspace", id);
    updateLocation("overview", "", id);
  }
  function openWorkspace() { setDialog({ kind: "workspace" }); setMenuOpen(false); }
  function openAgent(agent?: Agent) {
    if (!workspaceId) return openWorkspace();
    if (!providers.length) { updateLocation("providers"); setNotice("Provider settings are unavailable"); return; }
    setDialog({ kind: "agent", agent });
  }
  function openWorkflow() {
    if (!workspaceId) return openWorkspace();
    if (!agents.length) return openAgent();
    setDialog({ kind: "workflow" });
  }
  function runWorkflow(id?: string) {
    if (!workspaceId) return openWorkspace();
    if (!workflows.length) return openWorkflow();
    const runnable = workflows.filter((w) => agentReady(agents.find((a) => a.id === w.agent_id), providers));
    const selected = id ? workflows.find((w) => w.id === id) : runnable[0] || workflows[0];
    const agent = agents.find((a) => a.id === selected?.agent_id);
    if (!selected || !agentReady(agent, providers)) {
      if (agent && (!agent.provider || !providerFor(agent, providers) || !agent.model.trim())) {
        updateLocation("agents");
        if (providers.length) setDialog({ kind: "agent", agent });
        setNotice("Update the agent provider and model before running");
      } else if (agent) {
        updateLocation("providers");
        setNotice("Configure the agent provider before running");
      } else setNotice("The workflow agent is unavailable");
      return;
    }
    setDialog({ kind: "run", workflowId: selected.id });
  }
  async function submit(values: FormValues) {
    const name = values.name.trim();
    if (dialog?.kind !== "run" && !name) throw new Error("Enter a name to continue.");
    if (dialog?.kind === "workspace") {
      const created = await post<Workspace>("/workspaces", { name });
      client.setQueryData<Workspace[]>(["workspaces"], (old = []) => [...old, created]);
      chooseWorkspace(created.id);
      setNotice("Workspace created");
      void client.invalidateQueries({ queryKey: ["workspaces"] });
    } else if (dialog?.kind === "agent") {
      if (!values.instructions.trim() || !values.model.trim()) throw new Error("Instructions and model are required.");
      if (!providers.some((p) => p.provider === values.provider)) throw new Error("Choose a provider before saving this agent.");
      if (!Number.isInteger(values.tool_call_limit) || values.tool_call_limit < 1 || values.tool_call_limit > 20) throw new Error("Tool call limit must be between 1 and 20.");
      const body = { name, instructions: values.instructions.trim(), provider: values.provider, model: values.model.trim(),
        tool_ids: values.tool_ids, tool_call_limit: values.tool_call_limit };
      if (dialog.agent) await api<Agent>(`/agents/${dialog.agent.id}`, { method: "PATCH", body: JSON.stringify(body) });
      else await post<Agent>(`/workspaces/${workspaceId}/agents`, body);
      void client.invalidateQueries({ queryKey: ["agents", workspaceId] });
      updateLocation("agents");
      setNotice(dialog.agent ? "Agent updated" : "Agent created");
    } else if (dialog?.kind === "workflow") {
      await post<Workflow>(`/workspaces/${workspaceId}/workflows`, { name, agent_id: values.agent_id });
      void client.invalidateQueries({ queryKey: ["workflows", workspaceId] });
      updateLocation("workflows");
      setNotice("Workflow created");
    } else if (dialog?.kind === "run") {
      if (!values.input.trim()) throw new Error("Enter input to start the run.");
      const workflow = workflows.find((w) => w.id === values.workflow_id);
      const workflowAgent = agents.find((a) => a.id === workflow?.agent_id);
      if (!agentReady(workflowAgent, providers)) throw new Error("Configure the workflow agent and provider before running.");
      const run = await post<Run>(`/workflows/${values.workflow_id}/runs`, { input: values.input.trim() });
      client.setQueryData(["run", run.id], run);
      void client.invalidateQueries({ queryKey: ["runs", workspaceId] });
      void client.invalidateQueries({ queryKey: ["approvals", workspaceId] });
      updateLocation("runs", run.id);
      setNotice("Run started");
    }
    setDialog(null);
  }
  const common = {
    workspace, agents, workflows, runs, approvals, providers,
    navigate: (next: View) => updateLocation(next),
    openWorkspace, openAgent, openWorkflow, openRun: () => runWorkflow(), runWorkflow,
    selectRun: (id: string) => updateLocation("runs", id),
  };
  const currentLabel = runId ? "Run details" : navItems.find((item) => item.id === view)?.label || "Overview";
  return <div className="studio-shell">
    {menuOpen && <button className="sidebar-backdrop" aria-label="Close navigation" onClick={() => setMenuOpen(false)} />}
    <aside className={cn("sidebar", menuOpen && "sidebar-open")}>
      <div className="studio-brand"><Link href="/" aria-label="AirFlow home"><span className="studio-mark" aria-hidden="true" /><strong>AirFlow</strong></Link>
        <Button className="mobile-close" size="icon" variant="ghost" aria-label="Close navigation" onClick={() => setMenuOpen(false)}><X size={19} /></Button>
      </div>
      <div className="sidebar-content">
        <div className="sidebar-label">Workspace</div>
        <div className="workspace-switcher">
          <span className="workspace-avatar">{workspace?.name.charAt(0).toUpperCase() || "W"}</span>
          <div className="workspace-select"><small>Current workspace</small>
            <select aria-label="Select workspace" value={workspaceId} onChange={(e) => chooseWorkspace(e.target.value)} disabled={!workspaces.length}>
              {!workspaces.length && <option value="">No workspace yet</option>}
              {workspaces.map((w) => <option key={w.id} value={w.id}>{w.name}</option>)}
            </select>
          </div><ChevronDown className="select-chevron" size={15} />
        </div>
        <button className="new-workspace" onClick={openWorkspace}><Plus size={15} />New workspace</button>
        <div className="sidebar-label navigation-label">Navigation</div>
        <nav aria-label="Main navigation" className="main-nav">
          {navItems.map(({ id, label, icon: Icon }) => <button key={id} className={cn("nav-item", view === id && "nav-active")}
            aria-current={view === id ? "page" : undefined} onClick={() => updateLocation(id)}>
            <Icon size={19} strokeWidth={1.8} /><span>{label}</span>
            {id === "approvals" && approvals.length > 0 && <span className="nav-count">{approvals.length}</span>}
          </button>)}
        </nav>
      </div>
      <div className="sidebar-bottom">
        <span className="environment-icon"><Server size={18} /></span>
        <div><strong>Local workspace</strong><small>Single-user environment</small></div>
      </div>
    </aside>
    <div className="main-area">
      <header className="topbar">
        <Button className="mobile-menu" variant="ghost" size="icon" aria-label="Open navigation" aria-expanded={menuOpen} onClick={() => setMenuOpen(true)}><Menu size={20} /></Button>
        <div className="breadcrumbs"><span>Studio</span><span className="crumb-divider">/</span><strong>{currentLabel}</strong></div>
        <div className={cn("environment-status", apiError && "environment-offline")}><Circle size={8} fill="currentColor" />
          {workspacesQuery.isLoading ? "Connecting" : apiError ? "API offline" : "Local environment"}</div>
      </header>
      <main className="main-content">
        {apiError && <div className="error-panel" role="alert"><AlertCircle size={18} /><span>Unable to load workspace data. Check that the API is running.</span>
          <Button variant="secondary" size="small" onClick={() => void client.invalidateQueries()}>Retry</Button></div>}
        {runId && view === "runs" ? <RunDetail key={runId} id={runId} workspaceId={workspaceId} workflows={workflows} back={() => updateLocation("runs")} /> :
          view === "overview" && workspaceLoading ? <div className="loading-panel" role="status">Loading workspace…</div> :
          view === "overview" && apiError ? null :
          view === "overview" ? <Overview {...common} /> :
          view === "workflows" ? <WorkflowsView {...common} /> :
          view === "agents" ? <AgentsView {...common} /> :
          view === "tools" ? <ToolsView key={workspaceId} workspaceId={workspaceId} openWorkspace={openWorkspace} openConnections={() => updateLocation("connections")} /> :
          view === "marketplace" ? <MarketplaceView key={workspaceId} workspaceId={workspaceId} openWorkspace={openWorkspace} openConnections={() => updateLocation("connections")} /> :
          view === "connections" ? <ConnectionsView key={workspaceId} workspaceId={workspaceId} openWorkspace={openWorkspace} openTools={() => updateLocation("tools")} openMarketplace={() => updateLocation("marketplace")} openAgents={() => updateLocation("agents")} /> :
          view === "runs" ? <RunsView {...common} /> :
          view === "providers" ? <ProviderSettings key={workspaceId} workspaceId={workspaceId} providers={providers}
            loading={!!workspaceId && providersQuery.isLoading} error={providersQuery.isError}
            retry={() => void providersQuery.refetch()} openWorkspace={openWorkspace}
            updated={() => { void client.invalidateQueries({ queryKey: ["providers", workspaceId] }); setNotice("Provider settings updated"); }} /> :
          <ApprovalsView {...common} />}
      </main>
    </div>
    {dialog && <FormDialog key={`${dialog.kind}-${dialog.agent?.id || dialog.workflowId || "new"}`} state={dialog}
      agents={agents} workflows={workflows} providers={providers} tools={toolsQuery.data || []}
      toolsLoading={toolsQuery.isLoading} toolsError={toolsQuery.isError} retryTools={() => void toolsQuery.refetch()}
      close={() => setDialog(null)} submit={submit} />}
    {notice && <div className="toast" role="status"><Check size={16} />{notice}</div>}
  </div>;
}
