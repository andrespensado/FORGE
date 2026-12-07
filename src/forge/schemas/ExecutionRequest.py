"""Request to run one immutable artifact under a fixed policy."""

from typing import Literal
from uuid import UUID

from pydantic import Field, model_validator

from ._common import ContractModel, JsonObject, Sha256
from .ToolSpec import ToolSpec


class ExecutionRequest(ContractModel):
    execution_id: UUID
    tool: ToolSpec
    artifact_hash: Sha256
    input_data: JsonObject
    purpose: Literal["TEST", "USE"]
    policy_version: str = Field(min_length=1)

    @model_validator(mode="after")
    def matching_artifact(self) -> "ExecutionRequest":
        if self.artifact_hash != self.tool.tool_hash:
            raise ValueError("artifact_hash must match tool.tool_hash")
        return self
