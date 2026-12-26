import type { LegacyWorkflowDefinition, Workflow, WorkflowDefinition, WorkflowLayout, WorkflowNode } from "@/lib/api";

export function workflowGraph(definition: LegacyWorkflowDefinition | WorkflowDefinition, defaultAgent?: string): WorkflowDefinition {
  if (definition.version === 2) return definition;
  return {
    version: 2,
    nodes: definition.nodes.map(({ id, type }) => ({
      id,
      type: type === "save_result" ? "tool" : type,
      ...(type === "agent" && defaultAgent ? { agent_id: defaultAgent } : {}),
    })),
    edges: definition.nodes.slice(1).map((node, i) => ({ source: definition.nodes[i].id, target: node.id })),
  };
}

export function draftGraph(workflow: Workflow) {
  return workflow.draft_definition ?? workflowGraph(workflow.definition, workflow.agent_id);
}

export function publishedAgentIds(workflow: Workflow | undefined) {
  if (!workflow || workflow.published_version === null) return [];
  return [...new Set(workflowGraph(workflow.definition, workflow.agent_id).nodes
    .filter((node) => node.type === "agent").map((node) => node.agent_id || workflow.agent_id))];
}

export function graphOrder(graph: WorkflowDefinition): WorkflowNode[] {
  const byId = new Map(graph.nodes.map((node) => [node.id, node]));
  const next = new Map(graph.edges.map((edge) => [edge.source, edge.target]));
  const ordered = new Map<string, WorkflowNode>();
  for (const head of [...graph.nodes.filter((node) => node.type === "start"), ...graph.nodes]) {
    let current: WorkflowNode | undefined = head;
    while (current && !ordered.has(current.id)) {
      ordered.set(current.id, current);
      current = byId.get(next.get(current.id) ?? "");
    }
  }
  return [...ordered.values()];
}

export function graphLayout(graph: WorkflowDefinition, saved: WorkflowLayout = {}): WorkflowLayout {
  return Object.fromEntries(graphOrder(graph).map((node, i) => [node.id, saved[node.id] ?? { x: 225 * i, y: 0 }]));
}

export function hasDraftChanges(workflow: Workflow) {
  if (!workflow.draft_definition || workflow.published_version === null) return false;
  function signature(graph: WorkflowDefinition) {
    return JSON.stringify({
      nodes: [...graph.nodes].sort((a, b) => a.id.localeCompare(b.id)).map((node) => [
        node.id, node.type, node.agent_id ?? null, node.output_format ?? "text",
        Object.entries(node.input_mapping ?? {}).sort(([a], [b]) => a.localeCompare(b)),
      ]),
      edges: graph.edges.map((edge) => [edge.source, edge.target]).sort(),
    });
  }
  return signature(draftGraph(workflow)) !== signature(workflowGraph(workflow.definition, workflow.agent_id));
}
