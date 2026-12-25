"use client";

import { useRef, useState, type FormEvent } from "react";
import { Cloud, KeyRound, LockKeyhole, ShieldCheck, Trash2 } from "lucide-react";
import { PageHeading } from "@/components/studio-views";
import { Button, Dialog } from "@/components/ui/primitives";
import type { Provider } from "@/lib/api";

async function changeCredential(workspaceId: string, provider: string, key?: string) {
  const response = await fetch(`/api/workspaces/${encodeURIComponent(workspaceId)}/providers/${encodeURIComponent(provider)}/credential`, {
    method: key === undefined ? "DELETE" : "PUT",
    headers: key === undefined ? undefined : { "Content-Type": "application/json" },
    body: key === undefined ? undefined : JSON.stringify({ api_key: key }),
    cache: "no-store",
  });
  if (!response.ok) {
    // Never display a response body for credential requests. Validation errors can echo input.
    throw new Error(response.status === 422 ? "The key could not be accepted. Check its format and try again." :
      "The credential could not be updated. Check the server configuration and try again.");
  }
}

function CredentialDialog({ provider, workspaceId, remove, close, updated }: {
  provider: Provider; workspaceId: string; remove: boolean; close: () => void; updated: () => void;
}) {
  const input = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const replacing = provider.source === "workspace";
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    const key = remove ? undefined : input.current?.value.trim();
    if (!remove && !key) { setError("Enter an API key."); return; }
    if (input.current) input.current.value = "";
    setBusy(true);
    try {
      await changeCredential(workspaceId, provider.provider, key);
      updated();
      close();
    } catch (e) {
      setError(e instanceof Error ? e.message : "The credential could not be updated.");
    } finally { setBusy(false); }
  }
  const title = remove ? `Remove ${provider.name} key` : `${replacing ? "Replace" : "Add"} ${provider.name} key`;
  return <Dialog open onOpenChange={(open) => { if (!open && !busy) close(); }} title={title}
    description={remove ? "Remove the encrypted workspace credential for this provider." :
      "The server encrypts this key for the workspace. Saved keys cannot be viewed here."}>
    <form className="dialog-form" onSubmit={submit} autoComplete="off">
      {remove ? <div className="provider-warning"><ShieldCheck size={17} />
        <span>Removing this key may disable runs. A server environment key will be used if one is configured.</span></div> :
        <label className="field-label">API key
          <input ref={input} type="password" required autoComplete="new-password" spellCheck={false} placeholder="Enter a new API key" />
          <small className="field-hint"><LockKeyhole size={14} />The key is sent to the server and is never shown again.</small>
        </label>}
      {error && <div className="form-error" role="alert">{error}</div>}
      <div className="dialog-actions">
        <Button type="button" variant="secondary" onClick={close} disabled={busy}>Cancel</Button>
        <Button type="submit" variant={remove ? "danger" : "primary"} disabled={busy}>
          {remove ? <Trash2 size={15} /> : <KeyRound size={15} />}{busy ? "Saving…" : remove ? "Remove key" : replacing ? "Replace key" : "Save key"}
        </Button>
      </div>
    </form>
  </Dialog>;
}

export function ProviderSettings({ workspaceId, providers, loading, error, retry, openWorkspace, updated }: {
  workspaceId: string; providers: Provider[]; loading: boolean; error: boolean; retry: () => void;
  openWorkspace: () => void; updated: () => void;
}) {
  const [dialog, setDialog] = useState<{ provider: Provider; remove: boolean } | null>(null);
  return <>
    <PageHeading eyebrow="Workspace settings" title="Providers"
      description="Manage the server-side credentials used by your agents." />
    {!workspaceId ? <section className="panel"><div className="empty-state">
      <span className="empty-icon"><Cloud size={22} /></span><strong>Create a workspace first</strong>
      <p>Provider keys are scoped to a workspace.</p>
      <Button size="small" onClick={openWorkspace}>Create workspace</Button>
    </div></section> : loading ? <div className="loading-panel">Loading provider settings…</div> : error ?
      <div className="error-panel" role="alert"><span>Unable to load provider settings.</span>
        <Button variant="secondary" size="small" onClick={retry}>Retry</Button></div> :
      <>
        <div className="provider-intro"><span className="section-icon tone-violet"><LockKeyhole size={19} /></span>
          <div><strong>Credential storage</strong><p>Workspace keys are encrypted on the server. Environment keys provide a fallback when no workspace key is set.</p></div>
        </div>
        <div className="provider-grid">{providers.map((provider, index) => <article className="panel provider-card" key={provider.provider}>
          <div className="provider-card-top">
            <span className={`provider-mark provider-tone-${index % 6}`}>{provider.name.slice(0, 2).toUpperCase()}</span>
            <span className={`provider-status ${provider.configured ? "provider-configured" : ""}`}><i />{provider.configured ? "Configured" : "Not configured"}</span>
          </div>
          <h2>{provider.name}</h2>
          <p className="provider-source">{provider.source === "workspace" ? "Source: Workspace key" :
            provider.source === "environment" ? "Source: Environment / .env" : "No credential source configured"}</p>
          {provider.configured && <div className="masked-key"><LockKeyhole size={14} />•••••••• <span>Key available</span></div>}
          <div className="provider-actions">
            <Button variant="secondary" size="small" onClick={() => setDialog({ provider, remove: false })}>
              <KeyRound size={14} />{provider.source === "workspace" ? "Replace key" : "Add workspace key"}
            </Button>
            {provider.source === "workspace" && <Button variant="ghost" size="small" onClick={() => setDialog({ provider, remove: true })}>
              <Trash2 size={14} />Remove
            </Button>}
          </div>
        </article>)}</div>
        {!providers.length && <div className="empty-inline">No providers are available from the server.</div>}
      </>}
    {dialog && <CredentialDialog key={`${dialog.provider.provider}-${dialog.remove}`} provider={dialog.provider} workspaceId={workspaceId}
      remove={dialog.remove} close={() => setDialog(null)} updated={updated} />}
  </>;
}
