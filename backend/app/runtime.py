from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Any, TypedDict
from uuid import NAMESPACE_URL, uuid5

from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings, postgres_conn_uri
from app.credentials import CredentialUnavailable, resolve_credential
from app.db import SessionLocal
from app.llm import CompletionError, complete
from app.models import Approval, NodeExecution, Run, SavedResult, ToolOperation
from app.providers import validate_model
from app.services import add_event
from app.tool_runtime import ToolRuntimeError, run_with_tools
from app.workflow import WorkflowDefinition

GRAPH_RECURSION_LIMIT = 12


class RunState(TypedDict, total=False):
    run_id: str
    output: str
    usage: dict[str, Any]
    decision: str


class ExecutionError(Exception):
    """An error whose message is safe to expose to the user."""


def postgres_uri() -> str:
    return postgres_conn_uri(get_settings().database_url)


@contextmanager
def checkpoint_store() -> Iterator[PostgresSaver]:
    with PostgresSaver.from_conn_string(postgres_uri()) as saver:
        yield saver


def _locked_run(session: Session, run_id: str) -> Run:
    run = session.scalar(select(Run).where(Run.id == run_id).with_for_update())
    if run is None:
        raise ExecutionError("Run was not found.")
    return run


def _node(session: Session, run_id: str, node: str) -> NodeExecution | None:
    return session.scalar(
        select(NodeExecution).where(NodeExecution.run_id == run_id, NodeExecution.node == node)
    )


def _begin_node(run_id: str, node: str) -> None:
    with SessionLocal.begin() as session:
        run = _locked_run(session, run_id)
        execution = _node(session, run_id, node)
        if execution is not None:
            return
        session.add(
            NodeExecution(run_id=run_id, node=node, status="running", started_at=datetime.now(UTC))
        )
        add_event(session, run, "node.started", {"node": node})


def _finish_node(run_id: str, node: str, detail: dict[str, Any] | None = None) -> None:
    with SessionLocal.begin() as session:
        run = _locked_run(session, run_id)
        execution = _node(session, run_id, node)
        if execution is None or execution.status == "completed":
            return
        execution.status = "completed"
        execution.finished_at = datetime.now(UTC)
        execution.detail = detail or {}
        add_event(session, run, "node.completed", {"node": node, **execution.detail})


def _invoke_agent(
    snapshot: dict[str, Any],
    prompt: str,
    workspace_id: str,
    run_id: str | None = None,
    node: str = "agent",
) -> tuple[str, dict[str, Any]]:
    agent = snapshot["agent"]
    model = agent["model"]
    provider = agent.get("provider") or ""
    try:
        validate_model(provider, model)
    except ValueError:
        raise ExecutionError("The saved agent model is unsupported. Update the agent.") from None
    try:
        reference = snapshot.get("credential_ref")
        if not isinstance(reference, str):
            raise CredentialUnavailable()
        key = resolve_credential(provider, workspace_id, reference)
        if agent.get("tool_ids"):
            if run_id is None:
                raise ToolRuntimeError("Tool execution requires a durable run.")
            return run_with_tools(
                run_id,
                node,
                snapshot,
                workspace_id,
                provider,
                model,
                key,
                agent["instructions"],
                prompt,
            )
        return complete(provider, model, key, agent["instructions"], prompt)
    except (CredentialUnavailable, CompletionError, ToolRuntimeError) as exc:
        raise ExecutionError(str(exc)) from None


def _start_node(state: RunState, node: str) -> RunState:
    _begin_node(state["run_id"], node)
    _finish_node(state["run_id"], node)
    return {}


def _agent_node(state: RunState, node: str) -> RunState:
    run_id = state["run_id"]
    _begin_node(run_id, node)
    with SessionLocal() as session:
        run = session.get(Run, run_id)
        if run is None:
            raise ExecutionError("Run was not found.")
        output, usage = run.output, run.usage
        snapshot, prompt, workspace_id = run.snapshot, run.input, run.workspace_id
    # Reuse the persisted model output if recovery occurs before the graph checkpoint.
    if output is None:
        output, usage = _invoke_agent(snapshot, prompt, workspace_id, run_id, node)
        with SessionLocal.begin() as session:
            run = _locked_run(session, run_id)
            run.output, run.usage = output, usage
    _finish_node(run_id, node, {"usage": usage})
    return {"output": output, "usage": usage}


def _approval_node(state: RunState, node: str) -> RunState:
    run_id = state["run_id"]
    _begin_node(run_id, node)
    decision = interrupt({"type": "approval", "output": state["output"]})
    if decision not in ("approve", "reject"):
        raise ExecutionError("An invalid approval decision was recorded.")
    _finish_node(run_id, node, {"decision": decision})
    return {"decision": decision}


def _save_node(state: RunState, node: str) -> RunState:
    run_id = state["run_id"]
    _begin_node(run_id, node)
    operation_id = str(uuid5(NAMESPACE_URL, f"agent-platform:{run_id}:save_result"))
    with SessionLocal.begin() as session:
        run = _locked_run(session, run_id)
        operation = session.get(ToolOperation, operation_id)
        if operation is None:
            if state.get("decision") != "approve":
                raise ExecutionError("Saving requires approval.")
            session.add(
                ToolOperation(
                    id=operation_id,
                    run_id=run_id,
                    tool="save_result",
                    status="completed",
                    input={"result": state["output"]},
                    output={"operation_id": operation_id},
                )
            )
            session.add(
                SavedResult(
                    operation_id=operation_id,
                    workspace_id=run.workspace_id,
                    run_id=run_id,
                    content=state["output"],
                )
            )
            add_event(
                session,
                run,
                "tool.completed",
                {"tool": "save_result", "operation_id": operation_id},
            )
    _finish_node(run_id, node, {"tool": "save_result", "operation_id": operation_id})
    return {}


def compile_graph(definition: dict[str, Any], saver: PostgresSaver):
    workflow = WorkflowDefinition.model_validate(definition)
    graph = StateGraph(RunState)
    functions = {
        "start": _start_node,
        "agent": _agent_node,
        "approval": _approval_node,
        "save_result": _save_node,
        "end": _start_node,
    }
    for node in workflow.nodes:
        function = functions[node.type]

        # Capture the node and function for each closure.
        def execute(state: RunState, node_id: str = node.id, fn=function) -> RunState:
            return fn(state, node_id)

        graph.add_node(node.id, execute)
    start, agent, approval, save, end = [node.id for node in workflow.nodes]
    graph.add_edge(START, start)
    graph.add_edge(start, agent)
    graph.add_edge(agent, approval)
    graph.add_conditional_edges(
        approval,
        lambda state: "approved" if state.get("decision") == "approve" else "rejected",
        {"approved": save, "rejected": end},
    )
    graph.add_edge(save, end)
    graph.add_edge(end, END)
    return graph.compile(checkpointer=saver)


def _wait_for_approval(run_id: str) -> None:
    with SessionLocal.begin() as session:
        run = _locked_run(session, run_id)
        if run.status == "awaiting_approval":
            return
        if session.scalar(select(Approval).where(Approval.run_id == run_id)) is None:
            session.add(Approval(run_id=run_id, status="pending"))
        run.status = "awaiting_approval"
        add_event(session, run, "run.awaiting_approval", {})


def _fail_run(run_id: str, message: str) -> None:
    with SessionLocal.begin() as session:
        run = _locked_run(session, run_id)
        run.status, run.error = "failed", message
        for node in session.scalars(
            select(NodeExecution).where(
                NodeExecution.run_id == run_id, NodeExecution.status == "running"
            )
        ):
            node.status, node.finished_at = "failed", datetime.now(UTC)
            node.detail = {"error": message}
        add_event(session, run, "run.failed", {"error": message})


def advance_run(run_id: str, kind: str) -> None:
    """Advance the run to an interrupt or terminal state using its durable graph thread."""
    with SessionLocal.begin() as session:
        run = _locked_run(session, run_id)
        if run.status in ("completed", "rejected", "failed"):
            return
        if kind == "start" and run.status == "awaiting_approval":
            return
        approval = session.scalar(select(Approval).where(Approval.run_id == run_id))
        decision = approval.decision if approval else None
        if kind == "resume" and decision not in ("approve", "reject"):
            raise ExecutionError("An approval decision is required.")
        if run.status != "running":
            run.status = "running"
            add_event(session, run, "run.started" if kind == "start" else "run.resumed", {})
        thread_id, definition = run.thread_id, run.snapshot["workflow"]["definition"]
    try:
        with checkpoint_store() as saver:
            graph = compile_graph(definition, saver)
            config = {
                "configurable": {"thread_id": thread_id},
                "recursion_limit": GRAPH_RECURSION_LIMIT,
            }
            checkpoint = graph.get_state(config)
            interrupted = any(task.interrupts for task in checkpoint.tasks)
            if interrupted and kind == "start":
                _wait_for_approval(run_id)
                return
            if interrupted:
                result = graph.invoke(Command(resume=decision), config)
            elif not checkpoint.values:
                result = graph.invoke({"run_id": run_id}, config)
            elif checkpoint.next:
                result = graph.invoke(None, config)
            else:
                result = checkpoint.values
        if result.get("__interrupt__"):
            _wait_for_approval(run_id)
            return
        with SessionLocal.begin() as session:
            run = _locked_run(session, run_id)
            run.status = "rejected" if result.get("decision") == "reject" else "completed"
            add_event(session, run, f"run.{run.status}", {})
    except ExecutionError as exc:
        _fail_run(run_id, str(exc))
    except Exception:
        _fail_run(run_id, "Workflow execution failed. Check the server configuration.")
