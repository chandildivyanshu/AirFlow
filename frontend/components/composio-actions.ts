"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, post, type ComposioConnectionStart, type ComposioStatus } from "@/lib/api";

export function useComposioStatus() {
  return useQuery({ queryKey: ["composio-status"], queryFn: () => api<ComposioStatus>("/composio/status") });
}

function redirectToConnect(value: string) {
  const url = new URL(value);
  const composioHost = url.hostname === "composio.dev" || url.hostname.endsWith(".composio.dev");
  if (url.protocol !== "https:" || !composioHost || url.username || url.password || (url.port && url.port !== "443")) {
    throw new Error("The connection URL is invalid. Contact your administrator.");
  }
  window.location.assign(url.toString());
}

export function useComposioActions(workspaceId: string) {
  const client = useQueryClient();
  function invalidate() {
    for (const key of ["connections", "tools", "agents", "tool-history"]) {
      void client.invalidateQueries({ queryKey: [key, workspaceId] });
    }
  }
  function finish(result: ComposioConnectionStart) {
    invalidate();
    if (result.connect_url) redirectToConnect(result.connect_url);
  }
  const connect = useMutation({
    mutationFn: async ({ toolkit, name }: { toolkit: string; name: string }) => {
      const result = await post<ComposioConnectionStart>(`/workspaces/${workspaceId}/connections`, { toolkit, name });
      finish(result);
    },
  });
  const reconnect = useMutation({
    mutationFn: async (id: string) => {
      const result = await post<ComposioConnectionStart>(`/workspaces/${workspaceId}/connections/${id}/reconnect`, {});
      finish(result);
    },
  });
  return { connect, reconnect, invalidate };
}
