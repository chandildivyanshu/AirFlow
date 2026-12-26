"use client";

import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { CheckCircle2, ChevronDown, Compass, Plug, Search, Unplug } from "lucide-react";
import { useEffect, useState } from "react";
import { useComposioActions, useComposioStatus } from "@/components/composio-actions";
import { PageHeading } from "@/components/studio-views";
import { Button } from "@/components/ui/primitives";
import { api, type ComposioToolkitPage, type ToolConnection } from "@/lib/api";

export function MarketplaceView({ workspaceId, openWorkspace, openConnections }: {
  workspaceId: string; openWorkspace: () => void; openConnections: () => void;
}) {
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  const status = useComposioStatus();
  const { connect } = useComposioActions(workspaceId);
  useEffect(() => {
    const timer = window.setTimeout(() => setQuery(search.trim()), 300);
    return () => window.clearTimeout(timer);
  }, [search]);
  const catalog = useInfiniteQuery({
    queryKey: ["composio-toolkits", query],
    initialPageParam: null as string | null,
    enabled: status.data?.configured === true,
    retry: (failureCount, error) =>
      error.message.includes("toolkit catalog is being prepared") && failureCount < 5,
    retryDelay: (attempt) => Math.min(2000 * 2 ** attempt, 30_000),
    queryFn: ({ pageParam }) => {
      const params = new URLSearchParams();
      if (query) params.set("search", query);
      if (pageParam) params.set("cursor", pageParam);
      return api<ComposioToolkitPage>(`/composio/toolkits?${params}`);
    },
    getNextPageParam: (last) => last.next_cursor || undefined,
  });
  const connections = useQuery({
    queryKey: ["connections", workspaceId],
    queryFn: () => api<ToolConnection[]>(`/workspaces/${workspaceId}/connections`),
    enabled: !!workspaceId,
  });
  const items = catalog.data?.pages.flatMap((page) => page.items) || [];
  const busy = connect.isPending;
  return <>
    <PageHeading eyebrow="Integrations" title="Connector marketplace"
      description="Browse Composio toolkits and connect your accounts to this workspace."
      action={<Button variant="secondary" onClick={openConnections}><Unplug size={16} />Connections</Button>} />
    {!workspaceId && <div className="tool-notice" role="status">Create a workspace to connect accounts. <Button variant="ghost" size="small" onClick={openWorkspace}>New workspace</Button></div>}
    {status.isLoading && <div className="loading-panel" role="status">Checking Composio configuration…</div>}
    {status.isError && <div className="error-panel" role="alert">{status.error.message}
      <Button variant="secondary" size="small" onClick={() => void status.refetch()}>Retry</Button></div>}
    {status.data && !status.data.configured && <div className="error-panel" role="alert">
      {status.data.message || "Set COMPOSIO_API_KEY on the backend to enable Composio."}
    </div>}
    {connect.isError && <div className="form-error" role="alert">{connect.error.message}</div>}
    {connections.isError && <div className="error-panel" role="alert">{connections.error.message}
      <Button variant="secondary" size="small" onClick={() => void connections.refetch()}>Retry</Button></div>}
    <section className="panel marketplace-panel" aria-label="Composio toolkit catalog">
      <div className="marketplace-controls">
        <label className="tool-search marketplace-search"><Search size={17} aria-hidden="true" />
          <input aria-label="Search Composio toolkits" placeholder="Search providers, e.g. GitHub or Slack"
            value={search} onChange={(event) => setSearch(event.target.value)} maxLength={200} />
        </label>
      </div>
      <div className="marketplace-filter-row"><h2>{query ? "Search results" : "Available toolkits"}</h2>
        <small>Provided by Composio</small></div>
      {status.data?.configured && (search.trim() !== query || catalog.isLoading ? <div className="loading-panel" role="status">Loading toolkits…</div> :
        catalog.isError && !items.length ? <div className="error-panel" role="alert">{catalog.error.message}
          <Button variant="secondary" size="small" onClick={() => void catalog.refetch()}>Retry</Button></div> :
        !items.length ? <div className="empty-state"><span className="empty-icon"><Compass size={22} /></span>
          <strong>No toolkits found</strong><p>Try another provider name.</p></div> :
        <div className="marketplace-grid">{items.map((item) => {
          const matching = connections.data?.filter((connection) => connection.server_key === item.slug) || [];
          const connected = matching.find((connection) => connection.status === "connected");
          const pending = matching.find((connection) => connection.status !== "connected");
          return <article className="marketplace-card" key={item.slug}>
            <div className="marketplace-card-header"><span className="list-icon tone-violet"><Plug size={19} /></span>
              <span className="marketplace-source">{item.categories[0] || "Composio"}</span></div>
            <h2>{item.name}</h2><small className="marketplace-method">{item.slug}</small>
            <p>{item.description || "No description provided."}</p>
            <div className="marketplace-card-footer">
              {connected ? <><span className="marketplace-connected"><CheckCircle2 size={14} />Connected</span>
                <Button variant="secondary" size="small" onClick={openConnections}>Manage</Button></> :
                pending ? <><span className="marketplace-pending">{pending.status === "pending" ? "Pending" : "Reconnect needed"}</span>
                  <Button variant="secondary" size="small" onClick={openConnections}>Manage</Button></> :
                <><span className="marketplace-method">Composio authorization</span>
                  <Button size="small" disabled={!workspaceId || busy || connections.isLoading || connections.isError}
                    onClick={() => connect.mutate({ toolkit: item.slug, name: item.name })}>{connect.isPending ? "Connecting…" : "Connect"}</Button></>}
            </div>
          </article>;
        })}</div>)}
      {status.data?.configured && catalog.hasNextPage && <div className="marketplace-more">
        <Button variant="secondary" disabled={catalog.isFetchingNextPage} onClick={() => void catalog.fetchNextPage()}>
          <ChevronDown size={15} />{catalog.isFetchingNextPage ? "Loading…" : "Load more"}</Button></div>}
      {catalog.isFetchNextPageError && <div className="form-error" role="alert">{catalog.error?.message || "Unable to load more toolkits."}</div>}
    </section>
  </>;
}
