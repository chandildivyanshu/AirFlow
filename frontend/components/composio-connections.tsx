"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { Bot, Cable, Compass, RefreshCw, Search, ShieldCheck, Trash2, Wrench } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useComposioActions, useComposioStatus } from "@/components/composio-actions";
import { PageHeading } from "@/components/studio-views";
import { Button, Dialog } from "@/components/ui/primitives";
import { api, post, type ToolConnection } from "@/lib/api";

function ToolReview({ connection }: { connection: ToolConnection }) {
  const [search, setSearch] = useState("");
  const [limit, setLimit] = useState(30);
  const filtered = connection.tools.filter((tool) =>
    `${tool.name} ${tool.description}`.toLowerCase().includes(search.toLowerCase()));
  if (!connection.tools.length) return null;
  return <div className="connection-tool-review">
    <h3><ShieldCheck size={16} />Tool review</h3>
    <p>Inspect descriptions and input schemas before granting tools to agents. Only tools marked read-only by Composio can be granted.</p>
    <label className="tool-search"><Search size={16} aria-hidden="true" />
      <input aria-label="Search connection tools" placeholder="Search tools" value={search}
        onChange={(event) => { setSearch(event.target.value); setLimit(30); }} /></label>
    {filtered.slice(0, limit).map((tool) => <details key={tool.id}>
      <summary><strong>{tool.name}</strong><span>{tool.read_only ? "Read-only" : "Unavailable for grants"}</span></summary>
      <div className="connection-tool-details">
        <p>{tool.description || "No description provided."}</p>
        <pre className="text-content">{JSON.stringify(tool.input_schema, null, 2)}</pre>
      </div>
    </details>)}
    {!filtered.length && <p>No tools match your search.</p>}
    {filtered.length > limit && <Button variant="secondary" size="small" onClick={() => setLimit(limit + 30)}>Show more tools</Button>}
  </div>;
}

export function ConnectionsView({ workspaceId, openWorkspace, openTools, openMarketplace, openAgents }: {
  workspaceId: string; openWorkspace: () => void; openTools: () => void; openMarketplace: () => void; openAgents: () => void;
}) {
  const { reconnect, invalidate } = useComposioActions(workspaceId);
  const status = useComposioStatus();
  const [remove, setRemove] = useState<ToolConnection | null>(null);
  const [message, setMessage] = useState("");
  const checkedPending = useRef(new Set<string>());
  const connections = useQuery({
    queryKey: ["connections", workspaceId],
    queryFn: () => api<ToolConnection[]>(`/workspaces/${workspaceId}/connections`),
    enabled: !!workspaceId,
  });
  const refresh = useMutation({
    mutationFn: (id: string) => post<ToolConnection>(`/workspaces/${workspaceId}/connections/${id}/refresh`, {}),
    onSuccess: () => { setMessage("Connection status and tools refreshed."); invalidate(); },
  });
  const deletion = useMutation({
    mutationFn: (id: string) => api<void>(`/workspaces/${workspaceId}/connections/${id}`, { method: "DELETE" }),
    onSuccess: () => { setRemove(null); setMessage("Connection removed."); invalidate(); },
  });
  const refreshConnection = refresh.mutate;
  useEffect(() => {
    if (!status.data?.configured || !connections.data) return;
    const pending = connections.data.find((connection) =>
      connection.status === "pending" && !checkedPending.current.has(connection.id));
    if (pending) {
      checkedPending.current.add(pending.id);
      refreshConnection(pending.id);
    }
  }, [connections.data, refreshConnection, status.data?.configured]);
  return <>
    <PageHeading eyebrow="Integrations" title="Connections" description="Manage Composio accounts and available tools for this workspace."
      action={<Button onClick={openMarketplace}><Compass size={16} />Browse marketplace</Button>} />
    {status.isError && <div className="error-panel" role="alert">{status.error.message}
      <Button variant="secondary" size="small" onClick={() => void status.refetch()}>Retry</Button></div>}
    {status.data && !status.data.configured && <div className="error-panel" role="alert">
      {status.data.message || "Set COMPOSIO_API_KEY on the backend to enable Composio."}</div>}
    {!workspaceId ? <section className="panel"><div className="empty-state">
      <span className="empty-icon"><Cable size={22} /></span><strong>Create a workspace first</strong>
      <p>Connections belong to a workspace.</p>
      <Button variant="secondary" size="small" onClick={openWorkspace}>New workspace</Button>
    </div></section> : <>
      {message && <div className="tool-notice" role="status">{message}</div>}
      {(refresh.isError || reconnect.isError) && <div className="form-error" role="alert">{refresh.error?.message || reconnect.error?.message}</div>}
      <section className="panel list-panel"><div className="panel-header"><div><h2>Workspace connections</h2>
        <p>Refresh pending authorizations to check their status and load tools.</p></div></div>
        {connections.isLoading ? <div className="loading-panel" role="status">Loading connections…</div> :
          connections.isError ? <div className="error-panel" role="alert">{connections.error.message}
            <Button variant="secondary" size="small" onClick={() => void connections.refetch()}>Retry</Button></div> :
          connections.data?.length ? <div className="item-list">{connections.data.map((connection) =>
            <div key={connection.id}><div className="connection-row">
              <span className="list-icon tone-violet"><Cable size={18} /></span>
              <div className="list-copy"><strong>{connection.name}</strong><small>{connection.server_key} · {connection.tools.length} tools · {
                connection.status === "connected" ? "Connected" : connection.status === "pending" ? "Authorization pending" : "Reconnect needed"
              }</small></div>
              <div className="connection-actions">
                <Button variant="secondary" size="small" disabled={refresh.isPending || status.data?.configured === false}
                  onClick={() => { setMessage(""); refresh.reset(); reconnect.reset(); refresh.mutate(connection.id); }}>
                  <RefreshCw size={14} />Refresh</Button>
                {connection.status !== "connected" && <Button variant="secondary" size="small" disabled={reconnect.isPending || status.data?.configured === false}
                  onClick={() => { setMessage(""); refresh.reset(); reconnect.reset(); reconnect.mutate(connection.id); }}>Reconnect</Button>
                }
                <Button variant="ghost" size="small" onClick={() => { deletion.reset(); setRemove(connection); }}>
                  <Trash2 size={14} />Disconnect</Button>
              </div>
            </div><ToolReview connection={connection} /></div>
          )}</div> : <div className="empty-state"><span className="empty-icon"><Cable size={22} /></span>
            <strong>No connections yet</strong><p>Choose a Composio toolkit to connect an account.</p>
            <Button variant="secondary" size="small" onClick={openMarketplace}><Compass size={15} />Browse marketplace</Button></div>}
      </section>
      <Button variant="ghost" onClick={openTools}><Wrench size={16} />View tool library</Button>
      <Button variant="ghost" onClick={openAgents}><Bot size={16} />Assign tools to agents</Button>
    </>}
    <Dialog open={!!remove} onOpenChange={(open) => { if (!open && !deletion.isPending) setRemove(null); }}
      title="Disconnect account" description={`Disconnect ${remove?.name || "this account"} and remove its tools from this workspace?`}>
      {deletion.isError && <div className="form-error" role="alert">{deletion.error.message}</div>}
      <div className="dialog-actions"><Button variant="secondary" disabled={deletion.isPending} onClick={() => setRemove(null)}>Cancel</Button>
        <Button variant="danger" disabled={deletion.isPending} onClick={() => remove && deletion.mutate(remove.id)}>
          <Trash2 size={15} />{deletion.isPending ? "Disconnecting…" : "Disconnect"}</Button></div>
    </Dialog>
  </>;
}
