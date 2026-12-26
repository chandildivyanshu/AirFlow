"use client";

import { Play, Bot, ShieldCheck, Save, Flag, type LucideIcon } from "lucide-react";
import { useState } from "react";
import { elapsed } from "@/lib/api";
import type { RunNode, RunStatus } from "@/lib/api";
import { cn } from "@/lib/utils";

const steps: { id: string; name: string; caption: string; icon: LucideIcon; color: string }[] = [
  { id: "start", name: "Start", caption: "Receive input", icon: Play, color: "slate" },
  { id: "agent", name: "Agent", caption: "Generate response", icon: Bot, color: "violet" },
  { id: "approval", name: "Approval", caption: "Human review", icon: ShieldCheck, color: "amber" },
  { id: "save", name: "Save result", caption: "Store output", icon: Save, color: "teal" },
  { id: "end", name: "End", caption: "Finish run", icon: Flag, color: "slate" },
];

export function WorkflowVisual({ nodes, runStatus }: { nodes?: RunNode[]; runStatus?: RunStatus }) {
  const [selected, setSelected] = useState<string | null>(null);
  const defaultNode = runStatus === "awaiting_approval" || runStatus === "rejected" ? "approval" :
    nodes?.find((node) => node.status === "failed" || node.status === "running")?.node || (runStatus === "completed" ? "end" : "start");
  const active = selected || (defaultNode === "save_result" ? "save" : defaultNode);
  const details = steps.find((step) => step.id === active) || steps[0];
  const nodeFor = (id: string) => nodes?.find((node) => node.node === id || (id === "save" && node.node === "save_result"));
  function stateFor(id: string) {
    const node = nodeFor(id);
    if (id === "approval" && runStatus === "awaiting_approval") return "Awaiting review";
    if (node) return node.status.replaceAll("_", " ");
    if (runStatus === "rejected" && id === "save") return "Skipped";
    if (runStatus === "failed" || runStatus === "rejected") return "Not reached";
    return nodes ? "Pending" : steps.find((step) => step.id === id)?.caption || "";
  }
  const activeNode = nodeFor(details.id);
  return (
    <>
    <div className="workflow-canvas" aria-label="Workflow sequence">
      <div className="workflow-track">
        {steps.map(({ id, name, icon: Icon, color }, index) => {
          const node = nodeFor(id);
          const waiting = id === "approval" && runStatus === "awaiting_approval";
          const state = stateFor(id);
          return (
            <div className="track-segment" key={id}>
              <button type="button" aria-label={`${name}: ${state}`} aria-pressed={active === id}
                onClick={() => setSelected(id)}
                className={cn("flow-node", active === id && "flow-node-selected", nodes && !node && "flow-node-pending", node?.status === "completed" && "flow-node-completed",
                  node?.status === "running" && "flow-node-running", waiting && "flow-node-waiting")}>
                <span className={cn("node-icon", `tone-${color}`)}><Icon size={19} strokeWidth={1.9} /></span>
                <span className="node-copy"><strong>{name}</strong><small>{state}</small></span>
              </button>
              {index < steps.length - 1 && <span className="flow-connector" aria-hidden="true"><i /></span>}
            </div>
          );
        })}
      </div>
    </div>
    <div className="node-inspector" aria-live="polite">
      <div className="node-inspector-heading"><span>Selected step</span><strong>{details.name}</strong></div>
      <div className="node-inspector-data"><span>State <strong>{stateFor(details.id)}</strong></span>
        {nodes && <span>Duration <strong>{activeNode?.started_at && activeNode.finished_at ? elapsed(activeNode.started_at, activeNode.finished_at) : "—"}</strong></span>}
      </div>
      {activeNode?.detail && Object.keys(activeNode.detail).length > 0 &&
        <pre className="node-detail-data">{JSON.stringify(activeNode.detail, null, 2)}</pre>}
    </div>
    </>
  );
}
