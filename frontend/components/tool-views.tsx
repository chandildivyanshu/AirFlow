"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Braces, Cable, ChevronRight, FlaskConical, History, Plug, Plus, Search, ShieldCheck, Wrench } from "lucide-react";
import { useMemo, useState, type FormEvent } from "react";
import { Button, StatusBadge } from "@/components/ui/primitives";
import { PageHeading } from "@/components/studio-views";
import { api, formatDate, post, type ToolInvocation, type WorkspaceTool } from "@/lib/api";

type Property = { type?: string | string[]; description?: string; default?: unknown; enum?: unknown[]; title?: string };
type Schema = { properties?: Record<string, Property>; required?: string[] };

function EmptyWorkspace({ openWorkspace }: { openWorkspace: () => void }) {
  return <section className="panel"><div className="empty-state"><span className="empty-icon"><Wrench size={22} /></span>
    <strong>Create a workspace first</strong><p>Tools and connections belong to a workspace.</p>
    <Button variant="secondary" size="small" onClick={openWorkspace}><Plus size={15} />New workspace</Button></div></section>;
}

function QueryMessage({ loading, error, retry }: { loading: boolean; error: boolean; retry: () => void }) {
  if (loading) return <div className="loading-panel" role="status">Loading…</div>;
  if (error) return <div className="error-panel" role="alert">Unable to load this information. <Button variant="secondary" size="small" onClick={retry}>Retry</Button></div>;
  return null;
}

function schemaProperties(tool: WorkspaceTool) {
  const schema = tool.input_schema as Schema;
  return { properties: schema.properties || {}, required: schema.required || [] };
}

function toolSource(tool: WorkspaceTool) {
  return tool.source === "builtin" ? "Built-in" : tool.connection_name || `Composio · ${tool.connection_id?.slice(0, 8) || "Connection"}`;
}

function usesJson(property: Property) {
  return !property.type || Array.isArray(property.type) || property.type === "object" || property.type === "array";
}

function initialValues(tool: WorkspaceTool) {
  const { properties, required } = schemaProperties(tool);
  const values: Record<string, string> = {};
  for (const [key, property] of Object.entries(properties)) {
    if (property.default !== undefined) values[key] = typeof property.default === "string" ? property.default : JSON.stringify(property.default);
    else if (required.includes(key)) values[key] = property.type === "boolean" ? "false" : "";
  }
  return values;
}

function parseArguments(tool: WorkspaceTool, values: Record<string, string>): Record<string, unknown> {
  const { properties, required } = schemaProperties(tool);
  const result: Record<string, unknown> = {};
  for (const [key, property] of Object.entries(properties)) {
    const value = values[key];
    if (value === undefined || value === "") {
      if (required.includes(key)) throw new Error(`Enter a value for ${key}.`);
      continue;
    }
    if (property.type === "number" || property.type === "integer") {
      const number = Number(value);
      if (!Number.isFinite(number) || (property.type === "integer" && !Number.isInteger(number))) throw new Error(`Enter a valid number for ${key}.`);
      result[key] = number;
    } else if (property.type === "boolean") result[key] = value === "true";
    else if (usesJson(property)) {
      try { result[key] = JSON.parse(value); } catch { throw new Error(`Enter valid JSON for ${key}.`); }
    } else result[key] = value;
  }
  return result;
}

function ToolPlayground({ tool, workspaceId }: { tool: WorkspaceTool; workspaceId: string }) {
  const client = useQueryClient();
  const [values, setValues] = useState(() => initialValues(tool));
  const [error, setError] = useState("");
  const [result, setResult] = useState<ToolInvocation | null>(null);
  const [rawMode, setRawMode] = useState(false);
  const [raw, setRaw] = useState("{}");
  const { properties, required } = schemaProperties(tool);
  const invoke = useMutation({
    mutationFn: (args: Record<string, unknown>) => post<ToolInvocation>(`/workspaces/${workspaceId}/tools/invoke`, { tool_id: tool.id, arguments: args }),
    onSuccess: (record) => {
      setResult(record);
      void client.invalidateQueries({ queryKey: ["tool-history", workspaceId] });
    },
  });
  function submit(event: FormEvent) {
    event.preventDefault();
    setError("");
    try {
      const args: unknown = rawMode ? JSON.parse(raw) : parseArguments(tool, values);
      if (!args || typeof args !== "object" || Array.isArray(args)) throw new Error("Arguments must be a JSON object.");
      invoke.mutate(args as Record<string, unknown>);
    }
    catch (e) { setError(e instanceof Error ? e.message : "Invalid arguments."); }
  }
  function setField(key: string, value: string) { setValues((old) => ({ ...old, [key]: value })); }
  function switchMode() {
    setError("");
    if (!rawMode) {
      try { setRaw(JSON.stringify(parseArguments(tool, values), null, 2)); }
      catch { setRaw("{}"); }
    } else {
      try {
        const parsed: unknown = JSON.parse(raw);
        if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) throw new Error();
        const next: Record<string, string> = {};
        for (const [key, value] of Object.entries(parsed)) next[key] = typeof value === "string" ? value : JSON.stringify(value);
        setValues(next);
      } catch { setError("Enter a valid JSON object before switching to fields."); return; }
    }
    setRawMode(!rawMode);
  }
  return <div className="tool-playground">
    <form onSubmit={submit} className="tool-form">
      <div className="tool-result-heading"><strong>Arguments</strong><Button type="button" variant="ghost" size="small" onClick={switchMode}>{rawMode ? "Use fields" : "Edit JSON"}</Button></div>
      {rawMode ? <label className="field-label">JSON object<textarea rows={8} value={raw} onChange={(e) => setRaw(e.target.value)} /></label> : <>
      {Object.keys(properties).length === 0 && <p className="muted">This tool takes no declared arguments.</p>}
      {Object.entries(properties).map(([key, property]) => <label className="field-label" key={key}>
        <span>{property.title || key} {required.includes(key) && <span className="required-mark">*</span>}</span>
        {property.enum ? <select value={values[key] || ""} onChange={(e) => setField(key, e.target.value)}>
          <option value="">Select a value</option>{property.enum.map((option) => <option key={String(option)} value={String(option)}>{String(option)}</option>)}
        </select> : property.type === "boolean" ? <select value={values[key] || ""} onChange={(e) => setField(key, e.target.value)}>
          <option value="">Select a value</option><option value="true">True</option><option value="false">False</option>
        </select> : usesJson(property) ? <textarea rows={5} value={values[key] || ""}
          onChange={(e) => setField(key, e.target.value)} placeholder={property.type === "array" ? "[]" : "JSON value"} /> :
          <input type={property.type === "number" || property.type === "integer" ? "number" : "text"} step={property.type === "integer" ? 1 : "any"}
            value={values[key] || ""} onChange={(e) => setField(key, e.target.value)} />}
        {property.description && <small className="field-hint">{property.description}</small>}
      </label>)}</>}
      {(error || invoke.isError) && <div className="form-error" role="alert">{error || invoke.error?.message}</div>}
      <div><Button type="submit" disabled={invoke.isPending}><FlaskConical size={16} />{invoke.isPending ? "Running…" : "Run tool"}</Button></div>
    </form>
    {result && <div className="tool-result" role="status"><div className="tool-result-heading"><strong>Result</strong><StatusBadge status={result.status} /></div>
      {result.error && <div className="form-error">{result.error}</div>}
      {result.output !== null && <pre className="text-content">{JSON.stringify(result.output, null, 2)}</pre>}</div>}
  </div>;
}

export function ToolsView({ workspaceId, openWorkspace, openConnections }: {
  workspaceId: string; openWorkspace: () => void; openConnections: () => void;
}) {
  const [search, setSearch] = useState("");
  const [source, setSource] = useState("all");
  const [selectedId, setSelectedId] = useState("");
  const [limit, setLimit] = useState(50);
  const [tab, setTab] = useState<"playground" | "schema" | "history">("playground");
  const tools = useQuery({ queryKey: ["tools", workspaceId], queryFn: () => api<WorkspaceTool[]>(`/workspaces/${workspaceId}/tools`), enabled: !!workspaceId });
  const history = useQuery({ queryKey: ["tool-history", workspaceId], queryFn: () => api<ToolInvocation[]>(`/workspaces/${workspaceId}/tools/history`), enabled: !!workspaceId && !!selectedId && tab === "history" });
  const filtered = useMemo(() => (tools.data || []).filter((tool) => (source === "all" || source === tool.source) &&
    `${tool.name} ${tool.description}`.toLowerCase().includes(search.toLowerCase())), [tools.data, search, source]);
  const selected = tools.data?.find((tool) => tool.id === selectedId);
  return <>
    <PageHeading eyebrow="Workspace tools" title="Tools" description="Explore available tools and test their inputs before granting access to agents."
      action={<Button variant="secondary" onClick={openConnections}><Cable size={16} />Connections</Button>} />
    {!workspaceId ? <EmptyWorkspace openWorkspace={openWorkspace} /> : tools.isLoading || tools.isError ?
      <QueryMessage loading={tools.isLoading} error={tools.isError} retry={() => void tools.refetch()} /> :
      <div className="tool-layout">
        <section className="panel tool-library">
          <div className="panel-header"><div><h2>Tool library</h2><p>{tools.data?.length || 0} available tools</p></div></div>
          <div className="tool-filters"><label className="tool-search"><Search size={16} /><input aria-label="Search tools" placeholder="Search tools" value={search} onChange={(e) => { setSearch(e.target.value); setLimit(50); }} /></label>
            <select aria-label="Filter tools by source" value={source} onChange={(e) => { setSource(e.target.value); setLimit(50); }}>
              <option value="all">All sources</option><option value="builtin">Built-in</option><option value="composio">Composio</option>
            </select></div>
          {filtered.length ? <div className="tool-list">{filtered.slice(0, limit).map((tool) => <button key={tool.id} className={`tool-list-row ${selectedId === tool.id ? "tool-list-selected" : ""}`}
            onClick={() => { setSelectedId(tool.id); setTab("playground"); }}>
            <span className="list-icon tone-violet">{tool.source === "builtin" ? <Wrench size={17} /> : <Plug size={17} />}</span>
            <span className="list-copy"><strong>{tool.name}</strong><small>{toolSource(tool)}</small></span><ChevronRight size={16} />
          </button>)}</div> : <div className="empty-inline">No tools match your search.</div>}
          {filtered.length > limit && <div className="marketplace-more"><Button variant="secondary" size="small" onClick={() => setLimit(limit + 50)}>Show more tools</Button></div>}
        </section>
        <section className="panel tool-inspector">
          {selected ? <>
            <div className="panel-header"><div className="section-title"><span className="section-icon tone-violet"><Wrench size={19} /></span>
              <div><h2>{selected.name}</h2><p>{toolSource(selected)}</p></div></div></div>
            <p className="tool-description">{selected.description || "No description provided."}</p>
            <div className="tool-tabs" role="tablist" aria-label="Tool details">
              {([["playground", "Playground", FlaskConical], ["schema", "Schema", Braces], ["history", "History", History]] as const).map(([id, label, Icon]) =>
                <button role="tab" aria-selected={tab === id} key={id} className={tab === id ? "tool-tab-active" : ""} onClick={() => setTab(id)}><Icon size={15} />{label}</button>)}
            </div>
            {tab === "playground" ? selected.read_only ? <ToolPlayground key={selected.id} tool={selected} workspaceId={workspaceId} /> :
              <div className="tool-pane"><p className="muted">This tool is unavailable for execution because it is not marked read-only.</p></div> :
              tab === "schema" ? <div className="tool-pane"><pre className="text-content">{JSON.stringify(selected.input_schema, null, 2)}</pre></div> :
              <div className="tool-pane"><p className="muted">History records invocation status and time. Outputs are shown immediately after a test.</p>
                <QueryMessage loading={history.isLoading} error={history.isError} retry={() => void history.refetch()} />
                {!history.isLoading && !history.isError && (history.data?.filter((item) => item.tool_id === selected.id).length ?
                  <div className="invocation-list">{history.data.filter((item) => item.tool_id === selected.id).map((item) => <details key={item.id}>
                    <summary><StatusBadge status={item.status} /> <span>{formatDate(item.created_at)}</span></summary>
                    {item.error && <div className="form-error">{item.error}</div>}
                  </details>)}</div> : <p className="muted">No playground invocations recorded for this tool yet.</p>)}
              </div>}
          </> : <div className="empty-state"><span className="empty-icon"><FlaskConical size={22} /></span><strong>Select a tool</strong><p>Inspect its schema, test arguments, and review results.</p></div>}
        </section>
      </div>}
  </>;
}

export function ToolGrants({ tools, loading, error, retry, selected, limit, onChange, onLimit }: {
  tools: WorkspaceTool[]; loading: boolean; error: boolean; retry: () => void; selected: string[]; limit: number;
  onChange: (ids: string[]) => void; onLimit: (limit: number) => void;
}) {
  const [search, setSearch] = useState("");
  const grantable = tools.filter((tool) => tool.read_only);
  const filtered = grantable.filter((tool) =>
    `${tool.name} ${tool.description} ${toolSource(tool)}`.toLowerCase().includes(search.toLowerCase()));
  const unavailable = selected.filter((id) => !grantable.some((tool) => tool.id === id));
  return <fieldset className="tool-grants"><legend><ShieldCheck size={16} />Tool access</legend>
    <small className="field-hint">Grant only the read-only tools this agent needs. Each run is limited to the number of calls below.</small>
    <QueryMessage loading={loading} error={error} retry={retry} />
    {!loading && !error && grantable.length > 8 && <label className="tool-search"><Search size={15} aria-hidden="true" />
      <input aria-label="Search tools for agent grants" placeholder="Search available tools" value={search} onChange={(e) => setSearch(e.target.value)} />
    </label>}
    {!loading && !error && (filtered.length ? <div className="grant-list">{filtered.map((tool) => <label key={tool.id}>
      <input type="checkbox" checked={selected.includes(tool.id)} onChange={(e) => onChange(e.target.checked ? [...selected, tool.id] : selected.filter((id) => id !== tool.id))} />
      <span><strong>{tool.name}</strong><small>{toolSource(tool)}</small></span>
    </label>)}</div> : <p className="muted">{search ? "No tools match your search." : "No read-only tools available in this workspace."}</p>)}
    {!loading && !error && unavailable.map((id) => <div className="unavailable-grant" key={id}>
      <small>Unavailable tool · {id}</small><Button type="button" variant="ghost" size="small" onClick={() => onChange(selected.filter((value) => value !== id))}>Remove</Button>
    </div>)}
    <label className="field-label">Maximum tool calls per run
      <input type="number" min={1} max={20} required value={limit} onChange={(e) => onLimit(Number(e.target.value))} />
    </label>
  </fieldset>;
}
