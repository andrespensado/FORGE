"""One persisted version of a tool."""

from datetime import datetime
from uuid import UUID

from pydantic import Field

from ._common import JsonObject, Sha256
from .ToolProposal import ToolProposal
from .ToolStatus import ToolStatus


class ToolSpec(ToolProposal):
    tool_id: UUID
    version: int = Field(ge=1)
    code_hash: Sha256
    tool_hash: Sha256
    status: ToolStatus
    created_at: datetime
    origin_run_id: UUID | None = None
    parent_version: int | None = Field(default=None, ge=1)
    validation_report_id: UUID | None = None
    approval_id: UUID | None = None
    policy_version: str = Field(min_length=1)
    runner_version: str = Field(min_length=1)
    runtime_version: str = Field(min_length=1)
    resolved_dependencies: list[JsonObject] | None = None
    environment_id: Sha256 | None = None
