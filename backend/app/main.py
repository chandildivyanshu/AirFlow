import asyncio
import ipaddress
import json
from collections.abc import AsyncIterator

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.credentials import (
    CredentialUnavailable,
    credential_reference,
    credential_source,
    find_credential,
    set_credential,
)
from app.db import SessionLocal, get_session
from app.models import (
    Agent,
    Approval,
    Job,
    NodeExecution,
    Run,
    RunEvent,
    SavedResult,
    ToolOperation,
    Workflow,
    WorkflowVersion,
    Workspace,
    new_id,
    utc_now,
)
from app.providers import PROVIDERS, ProviderName, validate_model
from app.schemas import (
    AgentCreate,
    AgentUpdate,
    AgentView,
    ApprovalDecision,
    ApprovalView,
    CredentialCreate,
    EventView,
    ProviderInfo,
    ProviderView,
    RunCreate,
    RunView,
    SavedResultView,
    WorkflowCreate,
    WorkflowView,
    WorkspaceCreate,
    WorkspaceView,
)
from app.services import add_event, workflow_definition, workflow_view
from app.tools_api import router as tools_router
from app.tools_api import validate_tool_ids

app = FastAPI(title="AirFlow", version="0.1.0")
app.include_router(tools_router)
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origins,
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"],
    allow_headers=["*"],
)

SessionDep = Depends(get_session)
StreamSessionDep = Depends(get_session, scope="function")


@app.middleware("http")
async def local_access_only(request: Request, call_next):
    try:
        client = ipaddress.ip_address(request.client.host) if request.client else None
        host = request.url.hostname
        allowed = (
            client is not None and client.is_loopback and host in {"localhost", "127.0.0.1", "::1"}
        )
    except ValueError:
        allowed = False
    if not allowed:
        return JSONResponse(status_code=403, content={"detail": "Local access only"})
    return await call_next(request)


@app.exception_handler(RequestValidationError)
async def safe_validation_error(_: Request, exc: RequestValidationError):
    # Validation errors must never echo request inputs, including malformed credentials.
    errors = [
        {
            "loc": error["loc"][:-1] if error["type"] == "extra_forbidden" else error["loc"],
            "msg": error["msg"],
            "type": error["type"],
        }
        for error in exc.errors()
    ]
    return JSONResponse(status_code=422, content={"detail": errors})


def validate_agent_model(provider: str | None, model: str) -> None:
    if provider is None:
        raise HTTPException(status_code=409, detail="Select a provider and model first")
    try:
        validate_model(provider, model)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None


def provider_view(session: Session, workspace_id: str, provider: ProviderName) -> ProviderView:
    spec = PROVIDERS[provider]
    source = credential_source(session, workspace_id, provider)
    return ProviderView(
        provider=provider,
        name=spec.label,
        suggested_models=list(spec.suggested_models),
        configured=source != "none",
        source=source,
    )


def require[T](session: Session, model: type[T], identifier: str) -> T:
    entity = session.get(model, identifier)
    if entity is None:
        raise HTTPException(status_code=404, detail=f"{model.__name__} not found")
    return entity


def run_view(session: Session, run: Run) -> RunView:
    nodes = session.scalars(
        select(NodeExecution)
        .where(NodeExecution.run_id == run.id)
        .order_by(NodeExecution.started_at, NodeExecution.node)
    ).all()
    approvals = session.scalars(select(Approval).where(Approval.run_id == run.id)).all()
    tools = session.scalars(
        select(ToolOperation)
        .where(ToolOperation.run_id == run.id)
        .order_by(ToolOperation.created_at, ToolOperation.id)
    ).all()
    return RunView(
        id=run.id,
        workspace_id=run.workspace_id,
        workflow_id=run.workflow_id,
        workflow_definition=run.snapshot.get("workflow", {}).get("definition", {}),
        workflow_version=run.snapshot.get("workflow", {}).get("version"),
        thread_id=run.thread_id,
        status=run.status,
        input=run.input,
        output=run.output,
        error=run.error,
        usage=run.usage,
        created_at=run.created_at,
        updated_at=run.updated_at,
        nodes=nodes,
        approvals=approvals,
        tool_operations=tools,
    )


@app.get("/health")
@app.get("/api/health")
def health(session: Session = SessionDep) -> dict[str, str]:
    session.execute(text("SELECT 1"))
    return {"status": "ok"}


@app.get("/api/workspaces", response_model=list[WorkspaceView])
def list_workspaces(session: Session = SessionDep):
    return session.scalars(select(Workspace).order_by(Workspace.created_at)).all()


@app.post("/api/workspaces", response_model=WorkspaceView, status_code=201)
def create_workspace(body: WorkspaceCreate, session: Session = SessionDep):
    workspace = Workspace(name=body.name)
    session.add(workspace)
    session.commit()
    return workspace


@app.get("/api/workspaces/{workspace_id}", response_model=WorkspaceView)
def get_workspace(workspace_id: str, session: Session = SessionDep):
    return require(session, Workspace, workspace_id)


@app.get("/api/providers", response_model=list[ProviderInfo])
def list_providers():
    return [
        ProviderInfo(
            provider=spec.name, name=spec.label, suggested_models=list(spec.suggested_models)
        )
        for spec in PROVIDERS.values()
    ]


@app.get("/api/workspaces/{workspace_id}/providers", response_model=list[ProviderView])
def list_workspace_providers(workspace_id: str, session: Session = SessionDep):
    require(session, Workspace, workspace_id)
    return [provider_view(session, workspace_id, provider) for provider in PROVIDERS]


def lock_workspace(session: Session, workspace_id: str) -> None:
    workspace = session.scalar(
        select(Workspace).where(Workspace.id == workspace_id).with_for_update()
    )
    if workspace is None:
        raise HTTPException(status_code=404, detail="Workspace not found")


@app.put(
    "/api/workspaces/{workspace_id}/providers/{provider}/credential",
    response_model=ProviderView,
)
def put_credential(
    workspace_id: str, provider: ProviderName, body: CredentialCreate, session: Session = SessionDep
):
    key = body.api_key.get_secret_value().strip()
    if not key or len(key) > 4096 or any(character.isspace() for character in key):
        raise HTTPException(status_code=422, detail="Invalid provider credential")
    lock_workspace(session, workspace_id)
    try:
        set_credential(session, workspace_id, provider, key)
    except CredentialUnavailable:
        raise HTTPException(
            status_code=503, detail="Local credential storage is unavailable"
        ) from None
    session.commit()
    return provider_view(session, workspace_id, provider)


@app.delete(
    "/api/workspaces/{workspace_id}/providers/{provider}/credential",
    response_model=ProviderView,
)
def delete_credential(workspace_id: str, provider: ProviderName, session: Session = SessionDep):
    lock_workspace(session, workspace_id)
    credential = find_credential(session, workspace_id, provider)
    if credential is not None:
        session.delete(credential)
        session.commit()
    return provider_view(session, workspace_id, provider)


@app.get("/api/workspaces/{workspace_id}/agents", response_model=list[AgentView])
def list_agents(workspace_id: str, session: Session = SessionDep):
    require(session, Workspace, workspace_id)
    return session.scalars(
        select(Agent).where(Agent.workspace_id == workspace_id).order_by(Agent.created_at)
    ).all()


@app.post("/api/workspaces/{workspace_id}/agents", response_model=AgentView, status_code=201)
def create_agent(workspace_id: str, body: AgentCreate, session: Session = SessionDep):
    require(session, Workspace, workspace_id)
    validate_agent_model(body.provider, body.model)
    validate_tool_ids(session, workspace_id, body.tool_ids)
    agent = Agent(workspace_id=workspace_id, **body.model_dump())
    session.add(agent)
    session.commit()
    return agent


@app.get("/api/agents/{agent_id}", response_model=AgentView)
def get_agent(agent_id: str, session: Session = SessionDep):
    return require(session, Agent, agent_id)


@app.patch("/api/agents/{agent_id}", response_model=AgentView)
def update_agent(agent_id: str, body: AgentUpdate, session: Session = SessionDep):
    agent = require(session, Agent, agent_id)
    changes = body.model_dump(exclude_none=True)
    if "tool_ids" in changes:
        validate_tool_ids(session, agent.workspace_id, changes["tool_ids"])
    if "provider" in changes and changes["provider"] != agent.provider and "model" not in changes:
        raise HTTPException(status_code=422, detail="Select a model for the new provider")
    if agent.provider is None and ("provider" in changes or "model" in changes):
        if "provider" not in changes or "model" not in changes:
            raise HTTPException(status_code=422, detail="Select both a provider and a model")
    if "provider" in changes or "model" in changes:
        validate_agent_model(
            changes.get("provider", agent.provider), changes.get("model", agent.model)
        )
    for key, value in changes.items():
        setattr(agent, key, value)
    session.commit()
    return agent


@app.get("/api/workspaces/{workspace_id}/workflows", response_model=list[WorkflowView])
def list_workflows(workspace_id: str, session: Session = SessionDep):
    require(session, Workspace, workspace_id)
    workflows = session.scalars(
        select(Workflow).where(Workflow.workspace_id == workspace_id).order_by(Workflow.created_at)
    ).all()
    return [workflow_view(workflow) for workflow in workflows]


@app.post("/api/workspaces/{workspace_id}/workflows", response_model=WorkflowView, status_code=201)
def create_workflow(workspace_id: str, body: WorkflowCreate, session: Session = SessionDep):
    require(session, Workspace, workspace_id)
    agent = require(session, Agent, body.agent_id)
    if agent.workspace_id != workspace_id:
        raise HTTPException(status_code=404, detail="Agent not found in workspace")
    workflow = Workflow(
        workspace_id=workspace_id,
        agent_id=agent.id,
        name=body.name,
        definition=workflow_definition(),
    )
    session.add(workflow)
    session.flush()
    session.add(
        WorkflowVersion(
            workflow_id=workflow.id, version=1, name=workflow.name, definition=workflow.definition
        )
    )
    session.commit()
    return workflow_view(workflow)


@app.get("/api/workflows/{workflow_id}", response_model=WorkflowView)
def get_workflow(workflow_id: str, session: Session = SessionDep):
    return workflow_view(require(session, Workflow, workflow_id))


@app.post("/api/workflows/{workflow_id}/runs", response_model=RunView, status_code=201)
def create_run(workflow_id: str, body: RunCreate, session: Session = SessionDep):
    workflow = require(session, Workflow, workflow_id)
    agent = require(session, Agent, workflow.agent_id)
    validate_agent_model(agent.provider, agent.model)
    try:
        validate_tool_ids(session, workflow.workspace_id, agent.tool_ids)
    except HTTPException:
        raise HTTPException(
            status_code=409, detail="An agent tool is no longer available. Update its tools first."
        ) from None
    reference = credential_reference(session, workflow.workspace_id, agent.provider)
    if reference is None:
        raise HTTPException(
            status_code=409, detail="Configure a provider credential before running"
        )
    run_id = new_id()
    run = Run(
        id=run_id,
        workspace_id=workflow.workspace_id,
        workflow_id=workflow.id,
        thread_id=run_id,
        snapshot={
            "workspace_id": workflow.workspace_id,
            "credential_ref": reference,
            "workflow": {
                "id": workflow.id,
                "name": workflow.name,
                "version": workflow.published_version,
                "definition": workflow.definition,
            },
            "agent": {
                "id": agent.id,
                "name": agent.name,
                "instructions": agent.instructions,
                "provider": agent.provider,
                "model": agent.model,
                "tool_ids": agent.tool_ids,
                "tool_call_limit": agent.tool_call_limit,
            },
        },
        input=body.input,
        status="queued",
        usage={},
        event_seq=0,
    )
    session.add(run)
    session.flush()
    add_event(session, run, "run.queued", {"status": "queued"})
    session.add(Job(run_id=run_id, kind="start"))
    session.commit()
    return run_view(session, run)


@app.get("/api/workspaces/{workspace_id}/runs", response_model=list[RunView])
def list_runs(workspace_id: str, session: Session = SessionDep):
    require(session, Workspace, workspace_id)
    runs = session.scalars(
        select(Run).where(Run.workspace_id == workspace_id).order_by(Run.created_at.desc())
    ).all()
    return [run_view(session, run) for run in runs]


@app.get("/api/runs/{run_id}", response_model=RunView)
def get_run(run_id: str, session: Session = SessionDep):
    return run_view(session, require(session, Run, run_id))


@app.get("/api/workspaces/{workspace_id}/approvals", response_model=list[ApprovalView])
def list_approvals(workspace_id: str, session: Session = SessionDep):
    require(session, Workspace, workspace_id)
    return session.scalars(
        select(Approval)
        .join(Run, Approval.run_id == Run.id)
        .where(Run.workspace_id == workspace_id, Approval.status == "pending")
        .order_by(Approval.created_at.desc())
    ).all()


@app.get("/api/workspaces/{workspace_id}/results", response_model=list[SavedResultView])
def list_results(workspace_id: str, session: Session = SessionDep):
    require(session, Workspace, workspace_id)
    return session.scalars(
        select(SavedResult)
        .where(SavedResult.workspace_id == workspace_id)
        .order_by(SavedResult.created_at.desc())
    ).all()


@app.post("/api/runs/{run_id}/approval", response_model=RunView)
def decide_approval(run_id: str, body: ApprovalDecision, session: Session = SessionDep):
    run = session.scalar(select(Run).where(Run.id == run_id).with_for_update())
    if run is None:
        raise HTTPException(status_code=404, detail="Run not found")
    approval = session.scalar(select(Approval).where(Approval.run_id == run_id))
    if approval is None:
        raise HTTPException(status_code=409, detail="No approval is available")
    if approval.decision is not None:
        if approval.decision != body.decision:
            raise HTTPException(status_code=409, detail="Approval already decided differently")
        return run_view(session, run)
    if run.status != "awaiting_approval" or approval.status != "pending":
        raise HTTPException(status_code=409, detail="Run is not awaiting approval")
    approval.decision = body.decision
    approval.status = "approved" if body.decision == "approve" else "rejected"
    approval.decided_at = utc_now()
    add_event(session, run, "approval.decided", {"decision": body.decision})
    session.add(Job(run_id=run.id, kind="resume"))
    session.commit()
    return run_view(session, run)


def read_events(run_id: str, after: int) -> tuple[list[EventView], str]:
    with SessionLocal() as session:
        run = require(session, Run, run_id)
        events = session.scalars(
            select(RunEvent)
            .where(RunEvent.run_id == run_id, RunEvent.sequence > after)
            .order_by(RunEvent.sequence)
            .limit(200)
        ).all()
        return [EventView.model_validate(event) for event in events], run.status


@app.get("/api/runs/{run_id}/events")
async def stream_events(
    run_id: str,
    after: int = Query(0, ge=0),
    last_event_id: str | None = Header(None, alias="Last-Event-ID"),
    session: Session = StreamSessionDep,
):
    require(session, Run, run_id)
    if last_event_id is not None:
        try:
            cursor = int(last_event_id)
            if cursor < 0:
                raise ValueError
            after = max(after, cursor)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid Last-Event-ID") from exc

    async def generate() -> AsyncIterator[str]:
        cursor = after
        idle = 0
        while True:
            events, status = await asyncio.to_thread(read_events, run_id, cursor)
            for event in events:
                cursor = event.sequence
                payload = json.dumps(event.model_dump(mode="json"), separators=(",", ":"))
                yield f"id: {cursor}\nevent: execution\ndata: {payload}\n\n"
            if len(events) == 200:
                continue
            if status in {"completed", "rejected", "failed"}:
                return
            if events:
                idle = 0
            else:
                idle += 1
                if idle >= 20:
                    yield ": keep-alive\n\n"
                    idle = 0
            await asyncio.sleep(0.75)

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
