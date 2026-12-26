from typing import Any

from sqlalchemy.orm import Session

from app.models import Run, RunEvent, Workflow
from app.schemas import WorkflowView
from app.workflow import WorkflowDefinition, WorkflowGraph


def add_event(session: Session, run: Run, type: str, data: dict[str, Any]) -> RunEvent:
    """Append an event while the caller owns the run row or its creation transaction."""
    run.event_seq = (run.event_seq or 0) + 1
    event = RunEvent(run_id=run.id, sequence=run.event_seq, type=type, data=data)
    session.add(event)
    return event


def workflow_definition() -> dict[str, Any]:
    definition = {
        "version": 1,
        "nodes": [
            {"id": "start", "type": "start"},
            {"id": "agent", "type": "agent"},
            {"id": "approval", "type": "approval"},
            {"id": "save", "type": "save_result"},
            {"id": "end", "type": "end"},
        ],
    }
    return WorkflowDefinition.model_validate(definition).model_dump(mode="json")


def workflow_draft(workflow: Workflow) -> WorkflowGraph:
    if workflow.draft_definition is not None:
        return WorkflowGraph.model_validate(workflow.draft_definition)
    nodes = [
        {**node, "agent_id": workflow.agent_id}
        if node["type"] == "agent"
        else {"id": node["id"], "type": "tool", "tool": "save_result"}
        if node["type"] == "save_result"
        else node
        for node in workflow.definition["nodes"]
    ]
    return WorkflowGraph.model_validate(
        {
            "version": 2,
            "nodes": nodes,
            "edges": [
                {"source": source["id"], "target": target["id"]}
                for source, target in zip(nodes, nodes[1:], strict=False)
            ],
        }
    )


def workflow_view(workflow: Workflow) -> WorkflowView:
    draft = workflow_draft(workflow)
    layout = workflow.layout
    if layout is None:
        layout = {node.id: {"x": index * 240, "y": 0} for index, node in enumerate(draft.nodes)}
    return WorkflowView(
        id=workflow.id,
        workspace_id=workflow.workspace_id,
        agent_id=workflow.agent_id,
        name=workflow.name,
        definition=workflow.definition,
        draft_definition=draft,
        layout=layout,
        published_version=workflow.published_version,
        created_at=workflow.created_at,
        updated_at=workflow.updated_at,
    )
