from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, StringConstraints

from app.providers import DEFAULT_MODEL, DEFAULT_PROVIDER, PROVIDERS, ProviderName
from app.workflow import CanvasLayout, WorkflowGraph

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Instructions = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50000)
]
RunInput = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50000)]
ToolId = Annotated[str, StringConstraints(min_length=1, max_length=240)]
ToolIds = Annotated[list[ToolId], Field(max_length=40)]
ToolCallLimit = Annotated[int, Field(ge=1, le=20)]


class Record(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class WorkspaceCreate(BaseModel):
    name: Name


class WorkspaceView(Record):
    id: str
    name: str
    created_at: datetime
    updated_at: datetime


class AgentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name
    instructions: Instructions
    provider: ProviderName = DEFAULT_PROVIDER
    model: Name = Field(
        default_factory=lambda data: (
            PROVIDERS[data["provider"]].suggested_models[0] if "provider" in data else DEFAULT_MODEL
        )
    )
    tool_ids: ToolIds = Field(default_factory=list)
    tool_call_limit: ToolCallLimit = 5


class AgentUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name | None = None
    instructions: Instructions | None = None
    provider: ProviderName | None = None
    model: Name | None = None
    tool_ids: ToolIds | None = None
    tool_call_limit: ToolCallLimit | None = None


class AgentView(WorkspaceView):
    workspace_id: str
    instructions: str
    provider: str | None
    model: str
    tool_ids: list[str]
    tool_call_limit: int


class CredentialCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    api_key: SecretStr


class ProviderInfo(BaseModel):
    provider: ProviderName
    name: str
    suggested_models: list[str]


class ProviderView(ProviderInfo):
    configured: bool
    source: Literal["workspace", "environment", "none"]


class WorkflowCreate(BaseModel):
    name: Name
    agent_id: str


class WorkflowView(WorkspaceView):
    workspace_id: str
    agent_id: str
    definition: dict[str, Any]
    draft_definition: WorkflowGraph
    layout: CanvasLayout
    published_version: int


class WorkflowUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name | None = None
    draft_definition: WorkflowGraph | None = None
    layout: CanvasLayout | None = None


class RunCreate(BaseModel):
    input: RunInput


class NodeView(Record):
    id: str
    node: str
    status: str
    started_at: datetime | None
    finished_at: datetime | None
    detail: dict[str, Any]


class ApprovalView(Record):
    id: str
    run_id: str
    status: str
    decision: str | None
    created_at: datetime
    decided_at: datetime | None


class ToolView(Record):
    id: str
    tool: str
    status: str
    input: dict[str, Any]
    output: dict[str, Any] | None
    created_at: datetime


class RunView(Record):
    id: str
    workspace_id: str
    workflow_id: str
    workflow_definition: dict[str, Any]
    workflow_version: int | None
    thread_id: str
    status: str
    input: str
    output: str | None
    error: str | None
    usage: dict[str, Any]
    created_at: datetime
    updated_at: datetime
    nodes: list[NodeView]
    approvals: list[ApprovalView]
    tool_operations: list[ToolView]


class EventView(Record):
    id: int
    run_id: str
    sequence: int
    type: str
    data: dict[str, Any]
    created_at: datetime


class ApprovalDecision(BaseModel):
    decision: Literal["approve", "reject"]


class SavedResultView(Record):
    id: str
    operation_id: str
    workspace_id: str
    run_id: str
    content: str
    created_at: datetime
