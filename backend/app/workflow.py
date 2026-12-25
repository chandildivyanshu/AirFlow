from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

NodeType = Literal["start", "agent", "approval", "save_result", "end"]
SEQUENCE: tuple[NodeType, ...] = ("start", "agent", "approval", "save_result", "end")


class WorkflowNode(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^[a-z][a-z0-9_]{0,39}$")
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
        if any(node.id in {"run_id", "output", "usage", "decision"} for node in self.nodes):
            raise ValueError("Node IDs cannot use graph state field names")
        return self
