from collections import Counter
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat, StringConstraints, model_validator

NodeType = Literal["start", "agent", "approval", "save_result", "end"]
SEQUENCE: tuple[NodeType, ...] = ("start", "agent", "approval", "save_result", "end")
NodeId = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,39}$")]
FieldName = Annotated[str, StringConstraints(min_length=1, max_length=200)]
GraphNodeType = Literal["start", "agent", "approval", "tool", "end"]
STATE_FIELDS = {"run_id", "output", "usage", "decision"}
MAX_WORKFLOW_NODES = 40


class WorkflowNode(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: NodeId
    type: NodeType


class WorkflowDefinition(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: Literal[1]
    nodes: list[WorkflowNode]

    @model_validator(mode="after")
    def validate_sequence(self) -> Self:
        if tuple(node.type for node in self.nodes) != SEQUENCE:
            raise ValueError("V1 requires Start, Agent, Approval, Save result and End in order")
        if len({node.id for node in self.nodes}) != len(self.nodes):
            raise ValueError("Node IDs must be unique")
        if any(node.id in STATE_FIELDS for node in self.nodes):
            raise ValueError("Node IDs cannot use graph state field names")
        return self


class InputSource(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source: NodeId
    field: FieldName | None = None


class GraphNode(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: NodeId
    type: GraphNodeType
    agent_id: Annotated[str, StringConstraints(min_length=1, max_length=36)] | None = None
    tool: Literal["save_result"] | None = None
    output_format: Literal["text", "json"] | None = None
    input_mapping: dict[FieldName, InputSource] | None = Field(default=None, max_length=40)

    @model_validator(mode="after")
    def validate_configuration(self) -> Self:
        if self.id in STATE_FIELDS:
            raise ValueError("Node IDs cannot use graph state field names")
        if self.type != "agent" and (
            self.agent_id is not None or self.input_mapping is not None or self.output_format
        ):
            raise ValueError("Only Agent nodes can carry agent configuration")
        if self.type != "tool" and self.tool is not None:
            raise ValueError("Only Tool nodes can select a tool")
        return self


class WorkflowEdge(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source: NodeId
    target: NodeId


class WorkflowGraph(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: Literal[2]
    nodes: list[GraphNode] = Field(max_length=MAX_WORKFLOW_NODES)
    edges: list[WorkflowEdge] = Field(max_length=MAX_WORKFLOW_NODES - 1)

    @model_validator(mode="after")
    def validate_references(self) -> Self:
        node_ids = {node.id for node in self.nodes}
        if len(node_ids) != len(self.nodes):
            raise ValueError("Node IDs must be unique")
        if len({(edge.source, edge.target) for edge in self.edges}) != len(self.edges):
            raise ValueError("Edges must be unique")
        if any(edge.source not in node_ids or edge.target not in node_ids for edge in self.edges):
            raise ValueError("Both endpoints of each edge must exist")
        return self

    def execution_order(self) -> list[GraphNode]:
        """Validate a draft for execution and return the path represented by its edges."""
        counts = Counter(node.type for node in self.nodes)
        if counts["start"] != 1 or counts["end"] != 1 or not counts["agent"]:
            raise ValueError("A workflow needs one Start, one End and at least one Agent")
        if counts["approval"] > 1 or counts["tool"] > 1:
            raise ValueError("A workflow can contain at most one Approval and one Tool")
        nodes = {node.id: node for node in self.nodes}
        outgoing: dict[str, str] = {}
        incoming: set[str] = set()
        for edge in self.edges:
            if edge.source in outgoing or edge.target in incoming:
                raise ValueError("Workflows require a single path without branches or joins")
            outgoing[edge.source] = edge.target
            incoming.add(edge.target)
        start = next(node for node in self.nodes if node.type == "start")
        end = next(node for node in self.nodes if node.type == "end")
        if start.id in incoming or end.id in outgoing:
            raise ValueError(
                "Start cannot have an incoming edge and End cannot have an outgoing edge"
            )

        path: list[GraphNode] = []
        visited: dict[str, GraphNode] = {}
        previous_agent_approved = False
        has_agent_output = False
        node = start
        while True:
            if node.id in visited:
                raise ValueError("Workflow edges cannot contain cycles")
            if node.type == "agent":
                if node.agent_id is None:
                    raise ValueError("Select an agent for every Agent node")
                self.validate_mapping(node, visited)
                has_agent_output, previous_agent_approved = True, False
            elif node.type == "approval":
                if not has_agent_output:
                    raise ValueError("Approval requires output from an earlier Agent")
                previous_agent_approved = True
            elif node.type == "tool" and not previous_agent_approved:
                raise ValueError("Save result requires approval of the latest Agent output")
            path.append(node)
            visited[node.id] = node
            if node.id not in outgoing:
                break
            node = nodes[outgoing[node.id]]
        if node.id != end.id or len(visited) != len(nodes):
            raise ValueError("Every node must be reachable on the path from Start to End")
        return path

    @staticmethod
    def validate_mapping(node: GraphNode, visited: dict[str, GraphNode]) -> None:
        for mapping in (node.input_mapping or {}).values():
            source = visited.get(mapping.source)
            if source is None or source.type not in {"start", "agent"}:
                raise ValueError("Input mappings require an earlier Start or Agent node")
            if mapping.field is not None and source.output_format != "json":
                raise ValueError("Field mappings require an Agent with JSON output")


class CanvasPosition(BaseModel):
    model_config = ConfigDict(extra="forbid")

    x: FiniteFloat
    y: FiniteFloat


CanvasLayout = Annotated[dict[NodeId, CanvasPosition], Field(max_length=MAX_WORKFLOW_NODES)]
