from typing import Any

from sqlalchemy.orm import Session

from app.models import Run, RunEvent
from app.workflow import WorkflowDefinition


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
