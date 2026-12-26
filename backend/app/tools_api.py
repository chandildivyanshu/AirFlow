"""Workspace connections and the tool playground for Composio-managed accounts."""

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.composio import TOOLKIT, ComposioError, get_composio_client, workspace_user_id
from app.composio_catalog import CATALOG_ID, catalog_page
from app.db import get_session
from app.models import ToolConnection, ToolInvocation, ToolkitCatalogCache, Workspace
from app.schemas import Name, ToolId, ToolIds
from app.tool_service import (
    AccountMissing,
    ToolError,
    discovered_tools,
    get_tool_catalog,
    invoke_tool,
    owned_account,
)

router = APIRouter(prefix="/api")
SessionDep = Depends(get_session)


class ToolView(BaseModel):
    id: str
    name: str
    description: str
    input_schema: dict[str, Any]
    source: Literal["builtin", "composio"]
    connection_id: str | None
    connection_name: str | None = None
    read_only: bool


class ConnectionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    toolkit: str = Field(min_length=1, max_length=80, pattern=r"^[a-z0-9][a-z0-9_-]*$")
    name: Name | None = None


class ConnectionView(BaseModel):
    id: str
    workspace_id: str
    name: str
    server_key: str
    status: Literal["pending", "connected", "reconnect"]
    tools: list[ToolView]
    created_at: Any
    updated_at: Any


class ConnectionLink(BaseModel):
    connection: ConnectionView
    connect_url: str | None


class InvokeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tool_id: ToolId
    arguments: dict[str, Any]


class InvocationView(BaseModel):
    id: str
    tool_id: str
    status: Literal["succeeded", "failed"]
    output: dict[str, Any] | None
    error: str | None
    created_at: Any


def require_workspace(session: Session, workspace_id: str, *, lock: bool = False) -> None:
    query = select(Workspace).where(Workspace.id == workspace_id)
    if lock:
        query = query.with_for_update()
    if session.scalar(query) is None:
        raise HTTPException(status_code=404, detail="Workspace not found")


def require_connection(session: Session, workspace_id: str, connection_id: str) -> ToolConnection:
    connection = session.scalar(
        select(ToolConnection).where(
            ToolConnection.id == connection_id,
            ToolConnection.workspace_id == workspace_id,
            ToolConnection.auth_type == "composio",
        )
    )
    if connection is None:
        raise HTTPException(status_code=404, detail="Connection not found in workspace")
    return connection


def connection_view(connection: ToolConnection) -> ConnectionView:
    return ConnectionView(
        id=connection.id,
        workspace_id=connection.workspace_id,
        name=connection.name,
        server_key=connection.server_key,
        status=connection.composio_status
        if connection.composio_status in ("pending", "connected", "reconnect")
        else "reconnect",
        tools=connection.tools or [],
        created_at=connection.created_at,
        updated_at=connection.updated_at,
    )


def invocation_view(
    invocation: ToolInvocation, output: dict[str, Any] | None = None
) -> InvocationView:
    return InvocationView(
        id=invocation.id,
        tool_id=invocation.tool_id,
        status=invocation.status,
        output=output,
        error=invocation.error,
        created_at=invocation.created_at,
    )


def validate_tool_ids(session: Session, workspace_id: str, ids: ToolIds) -> None:
    available = {tool["id"] for tool in get_tool_catalog(session, workspace_id)}
    if len(set(ids)) != len(ids) or not set(ids).issubset(available):
        raise HTTPException(status_code=422, detail="Select available tools from this workspace")


@router.get("/workspaces/{workspace_id}/tools", response_model=list[ToolView])
def list_tools(workspace_id: str, session: Session = SessionDep):
    require_workspace(session, workspace_id)
    return get_tool_catalog(session, workspace_id)


@router.get("/workspaces/{workspace_id}/connections", response_model=list[ConnectionView])
def list_connections(workspace_id: str, session: Session = SessionDep):
    require_workspace(session, workspace_id)
    connections = session.scalars(
        select(ToolConnection)
        .where(
            ToolConnection.workspace_id == workspace_id,
            ToolConnection.auth_type == "composio",
        )
        .order_by(ToolConnection.created_at)
    )
    return [connection_view(connection) for connection in connections]


@router.post(
    "/workspaces/{workspace_id}/connections", response_model=ConnectionLink, status_code=201
)
def create_connection(workspace_id: str, body: ConnectionCreate, session: Session = SessionDep):
    require_workspace(session, workspace_id, lock=True)
    if not TOOLKIT.fullmatch(body.toolkit):
        raise HTTPException(status_code=422, detail="Invalid Composio toolkit")
    existing = session.scalar(
        select(ToolConnection).where(
            ToolConnection.workspace_id == workspace_id,
            ToolConnection.auth_type == "composio",
            ToolConnection.server_key == body.toolkit,
        )
    )
    if existing:
        raise HTTPException(
            status_code=409, detail="This toolkit already has a workspace connection"
        )
    try:
        account_id, url = get_composio_client().start_link(
            body.toolkit, workspace_user_id(workspace_id)
        )
    except ComposioError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None
    connection = ToolConnection(
        workspace_id=workspace_id,
        name=body.name or body.toolkit,
        server_key=body.toolkit,
        server_fingerprint="",
        auth_type="composio",
        composio_status="pending",
        composio_account_id=account_id,
        tools=[],
    )
    session.add(connection)
    session.commit()
    return ConnectionLink(connection=connection_view(connection), connect_url=url)


@router.post(
    "/workspaces/{workspace_id}/connections/{connection_id}/refresh",
    response_model=ConnectionView,
)
def refresh_connection(workspace_id: str, connection_id: str, session: Session = SessionDep):
    connection = require_connection(session, workspace_id, connection_id)
    try:
        account = owned_account(connection)
        status = account.get("status")
        if status == "ACTIVE" and not account.get("is_disabled"):
            tools = discovered_tools(connection)
            connection.composio_status = "connected"
            connection.tools = tools
        elif status in ("INITIALIZING", "INITIATED") and not account.get("is_disabled"):
            connection.composio_status, connection.tools = "pending", []
        else:
            connection.composio_status, connection.tools = "reconnect", []
    except AccountMissing:
        connection.composio_account_id = None
        connection.composio_status, connection.tools = "reconnect", []
    except ToolError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from None
    session.commit()
    return connection_view(connection)


@router.post(
    "/workspaces/{workspace_id}/connections/{connection_id}/reconnect",
    response_model=ConnectionLink,
)
def reconnect_connection(workspace_id: str, connection_id: str, session: Session = SessionDep):
    connection = require_connection(session, workspace_id, connection_id)
    try:
        client = get_composio_client()
        if connection.composio_account_id:
            try:
                account = owned_account(connection)
            except AccountMissing:
                account = None
            if account is not None:
                if account.get("status") == "ACTIVE" and not account.get("is_disabled"):
                    raise HTTPException(
                        status_code=409, detail="Disconnect the active account first"
                    )
                client.delete_account(connection.composio_account_id)
            connection.composio_account_id = None
            connection.composio_status, connection.tools = "reconnect", []
            session.commit()
        account_id, url = client.start_link(connection.server_key, workspace_user_id(workspace_id))
    except (ComposioError, ToolError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from None
    connection.composio_account_id = account_id
    connection.composio_status, connection.tools = "pending", []
    session.commit()
    return ConnectionLink(connection=connection_view(connection), connect_url=url)


@router.delete("/workspaces/{workspace_id}/connections/{connection_id}", status_code=204)
def delete_connection(workspace_id: str, connection_id: str, session: Session = SessionDep):
    connection = require_connection(session, workspace_id, connection_id)
    try:
        if connection.composio_account_id:
            try:
                owned_account(connection)
            except AccountMissing:
                pass
            else:
                get_composio_client().delete_account(connection.composio_account_id)
    except (ComposioError, ToolError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from None
    session.delete(connection)
    session.commit()
    return Response(status_code=204)


@router.post("/workspaces/{workspace_id}/tools/invoke", response_model=InvocationView)
def invoke_playground(workspace_id: str, body: InvokeRequest, session: Session = SessionDep):
    require_workspace(session, workspace_id)
    output = None
    try:
        output = invoke_tool(session, workspace_id, body.tool_id, body.arguments)
        status, error = "succeeded", None
    except ToolError as exc:
        status, error = "failed", str(exc)
    known_ids = {tool["id"] for tool in get_tool_catalog(session, workspace_id)}
    invocation = ToolInvocation(
        workspace_id=workspace_id,
        tool_id=body.tool_id if body.tool_id in known_ids else "unavailable",
        status=status,
        error=error,
    )
    session.add(invocation)
    session.commit()
    return invocation_view(invocation, output)


@router.get("/workspaces/{workspace_id}/tools/history", response_model=list[InvocationView])
def tool_history(workspace_id: str, session: Session = SessionDep):
    require_workspace(session, workspace_id)
    invocations = session.scalars(
        select(ToolInvocation)
        .where(ToolInvocation.workspace_id == workspace_id)
        .order_by(ToolInvocation.created_at.desc(), ToolInvocation.id.desc())
        .limit(50)
    )
    return [invocation_view(invocation) for invocation in invocations]


class ToolkitView(BaseModel):
    slug: str
    name: str
    description: str
    logo: str | None
    categories: list[str]


class ToolkitPage(BaseModel):
    items: list[ToolkitView]
    next_cursor: str | None


@router.get("/composio/status")
def composio_status():
    try:
        get_composio_client()
        return {"configured": True, "message": None}
    except ComposioError as exc:
        return {"configured": False, "message": str(exc)}


@router.get("/composio/toolkits", response_model=ToolkitPage)
def composio_toolkits(
    search: str = Query(default="", max_length=200),
    cursor: str | None = Query(default=None, max_length=2048),
    session: Session = SessionDep,
):
    try:
        # Check configuration locally. Browsing never makes a provider request.
        get_composio_client()
    except ComposioError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None
    snapshot = session.get(ToolkitCatalogCache, CATALOG_ID)
    if snapshot is None or not snapshot.refreshed_at:
        raise HTTPException(
            status_code=503,
            detail="The toolkit catalog is being prepared. Check that the worker is running.",
            headers={"Retry-After": "15"},
        )
    try:
        return catalog_page(snapshot.items, search, cursor)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None
