"use client";

import { AlertCircle, ArrowRight, Cloud, Play, Save } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Button, Dialog } from "@/components/ui/primitives";
import { ToolGrants } from "@/components/tool-views";
import type { Agent, Provider, Workflow, WorkspaceTool } from "@/lib/api";
import { customModel, providerFor } from "@/lib/models";

export type DialogKind = "workspace" | "agent" | "workflow" | "run";
export type DialogState = { kind: DialogKind; agent?: Agent; workflowId?: string };
export type FormValues = { name: string; instructions: string; provider: string; model: string; agent_id: string; workflow_id: string; input: string; tool_ids: string[]; tool_call_limit: number };

export function FormDialog({ state, agents, workflows, providers, tools, toolsLoading, toolsError, retryTools, close, submit }: {
  state: DialogState;
  agents: Agent[];
  workflows: Workflow[];
  providers: Provider[];
  tools: WorkspaceTool[];
  toolsLoading: boolean;
  toolsError: boolean;
  retryTools: () => void;
  close: () => void;
  submit: (values: FormValues) => Promise<void>;
}) {
  const { kind, agent } = state;
  const initialProvider = agent ? providers.find((p) => p.provider === agent.provider)?.provider || "" : providers[0]?.provider || "";
  const initialSuggestions = providers.find((p) => p.provider === initialProvider)?.suggested_models || [];
  const initialModel = initialProvider ? agent?.model || initialSuggestions[0] || "" : "";
  const [values, setValues] = useState<FormValues>({
    name: agent?.name || "",
    instructions: agent?.instructions || "",
    provider: initialProvider,
    model: initialModel,
    agent_id: agents[0]?.id || "",
    workflow_id: state.workflowId || workflows[0]?.id || "",
    input: "",
    tool_ids: agent?.tool_ids || [],
    tool_call_limit: agent?.tool_call_limit ?? 5,
  });
  const [modelChoice, setModelChoice] = useState(
    initialSuggestions.includes(initialModel) ? initialModel : initialModel ? customModel : "",
  );
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const selectedWorkflow = workflows.find((workflow) => workflow.id === values.workflow_id);
  const selectedAgent = agents.find((agent) => agent.id === selectedWorkflow?.agent_id);
  const selectedProvider = providers.find((p) => p.provider === values.provider);
  const runProvider = providerFor(selectedAgent, providers);
  function field(name: Exclude<keyof FormValues, "tool_ids" | "tool_call_limit">, value: string) { setValues((current) => ({ ...current, [name]: value })); }
  function changeProvider(id: string) {
    const first = providers.find((p) => p.provider === id)?.suggested_models[0] || "";
    setValues((current) => ({ ...current, provider: id, model: first }));
    setModelChoice(first);
  }
  function changeModel(value: string) {
    setModelChoice(value);
    field("model", value === customModel ? "" : value);
  }
  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    if (kind === "agent" && (!selectedProvider || !values.model.trim())) {
      setError("Choose a provider and enter a model ID before saving this agent.");
      return;
    }
    setBusy(true);
    try { await submit(values); }
    catch (e) { setError(e instanceof Error ? e.message : "Something went wrong. Please try again."); }
    finally { setBusy(false); }
  }
  const titles: Record<DialogKind, string> = {
    workspace: "Create workspace", agent: agent ? "Edit agent" : "Create agent", workflow: "Create workflow", run: "Run workflow",
  };
  const descriptions: Record<DialogKind, string> = {
    workspace: "A workspace keeps your agents, workflows, and runs together.",
    agent: "Set the instructions, provider, and model for this reusable agent.",
    workflow: "Connect an agent to the fixed approval workflow.",
    run: "Manual playground for starting an execution with your input.",
  };
  return <Dialog open onOpenChange={(open) => { if (!open && !busy) close(); }} title={titles[kind]} description={descriptions[kind]}>
    <form className="dialog-form" onSubmit={handleSubmit}>
      {kind !== "run" && <label className="field-label">Name
        <input required maxLength={120} value={values.name} onChange={(e) => field("name", e.target.value)}
          placeholder={kind === "workspace" ? "e.g. Research workspace" : kind === "agent" ? "e.g. Research assistant" : "e.g. Research report"} />
      </label>}
      {kind === "agent" && <>
        <label className="field-label">Instructions
          <textarea required rows={5} value={values.instructions} onChange={(e) => field("instructions", e.target.value)}
            placeholder="Describe the agent’s role and how it should respond." />
        </label>
        <label className="field-label">Provider
          <select required value={values.provider} onChange={(e) => changeProvider(e.target.value)}>
            <option value="" disabled>Select a provider</option>
            {providers.map((p) => <option value={p.provider} key={p.provider}>{p.name}</option>)}
          </select>
          {agent && !initialProvider && <small className="field-hint"><AlertCircle size={14} />Choose a provider and model to configure this agent.</small>}
        </label>
        <label className="field-label">Model
          <select required value={modelChoice} disabled={!selectedProvider} onChange={(e) => changeModel(e.target.value)}>
            <option value="" disabled>Select a model</option>
            {selectedProvider?.suggested_models.map((model) => <option value={model} key={model}>{model}</option>)}
            <option value={customModel}>Custom model ID</option>
          </select>
        </label>
        {modelChoice === customModel && <label className="field-label">Custom model ID
          <input required maxLength={160} value={values.model} onChange={(e) => field("model", e.target.value)} placeholder="Enter the provider’s model ID" />
          <small className="field-hint">Use the model ID format required by the selected provider.</small>
        </label>}
        {selectedProvider && <small className="field-hint"><Cloud size={14} />
          {selectedProvider.configured ? `Runs send instructions and input to ${selectedProvider.name}.` :
            `Configure a key for ${selectedProvider.name} in Providers before running.`}
        </small>}
        <ToolGrants tools={tools} loading={toolsLoading} error={toolsError} retry={retryTools}
          selected={values.tool_ids} limit={values.tool_call_limit}
          onChange={(tool_ids) => setValues((current) => ({ ...current, tool_ids }))}
          onLimit={(tool_call_limit) => setValues((current) => ({ ...current, tool_call_limit }))} />
      </>}
      {kind === "workflow" && <label className="field-label">Agent
        <select required value={values.agent_id} onChange={(e) => field("agent_id", e.target.value)}>
          {agents.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
        </select>
        <small className="field-hint">Start → Agent → Approval → Save result → End</small>
      </label>}
      {kind === "run" && <>
        <label className="field-label">Workflow
          <select required value={values.workflow_id} onChange={(e) => field("workflow_id", e.target.value)}>
            {workflows.map((w) => {
              const workflowAgent = agents.find((a) => a.id === w.agent_id);
              const ready = !!workflowAgent?.model?.trim() && !!providerFor(workflowAgent, providers)?.configured;
              return <option key={w.id} value={w.id} disabled={!ready}>{w.name}{!ready ? " · Configure agent or provider" : ""}</option>;
            })}
          </select>
        </label>
        <label className="field-label">Input
          <textarea required rows={6} value={values.input} onChange={(e) => field("input", e.target.value)}
            placeholder="Enter a prompt or task for the agent…" />
        </label>
        {runProvider && <small className="field-hint"><Cloud size={14} />
          This run sends instructions and input to {runProvider.name} using {selectedAgent?.model}. Provider charges may apply.
        </small>}
      </>}
      {error && <div className="form-error" role="alert">{error}</div>}
      <div className="dialog-actions"><Button variant="secondary" type="button" onClick={close} disabled={busy}>Cancel</Button>
        <Button type="submit" disabled={busy}>{kind === "run" ? <Play size={15} /> : agent ? <Save size={15} /> : <ArrowRight size={15} />}
          {busy ? "Saving…" : kind === "run" ? "Start run" : agent ? "Save changes" : titles[kind]}</Button>
      </div>
    </form>
  </Dialog>;
}
