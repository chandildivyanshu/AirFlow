import { Play, Bot, ShieldCheck, Save, Flag, type LucideIcon } from "lucide-react";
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
  return (
    <div className="workflow-canvas" aria-label="Workflow sequence">
      <div className="workflow-track">
        {steps.map(({ id, name, caption, icon: Icon, color }, index) => {
          const node = nodes?.find((item) => item.node === id || (id === "save" && item.node === "save_result"));
          const waiting = id === "approval" && runStatus === "awaiting_approval";
          const state = waiting ? "Awaiting review" : node ? node.status.replaceAll("_", " ") : nodes ? "Pending" : caption;
          return (
            <div className="track-segment" key={id}>
              <div className={cn("flow-node", nodes && !node && "flow-node-pending", node?.status === "completed" && "flow-node-completed",
                node?.status === "running" && "flow-node-running", waiting && "flow-node-waiting")}>
                <span className={cn("node-icon", `tone-${color}`)}><Icon size={19} strokeWidth={1.9} /></span>
                <span className="node-copy"><strong>{name}</strong><small>{state}</small></span>
              </div>
              {index < steps.length - 1 && <span className="flow-connector" aria-hidden="true"><i /></span>}
            </div>
          );
        })}
      </div>
    </div>
  );
}
