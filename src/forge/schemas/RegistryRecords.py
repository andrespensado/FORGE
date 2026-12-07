"""Complete records accepted by registry insert operations."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import Field

from ._common import ContractModel, JsonObject, Sha256
from .Approval import Approval
from .ExecutionResult import ExecutionResult
from .ValidationReport import ValidationReport


class ValidationReportRecord(ValidationReport):
    report_id: UUID
    tool_id: UUID
    version: int = Field(ge=1)
    created_at: datetime


class ApprovalRecord(Approval):
    approval_id: UUID
    tool_id: UUID
    version: int = Field(ge=1)


class ExecutionRequestRecord(ContractModel):
    execution_id: UUID
    tool_id: UUID
    version: int = Field(ge=1)
    artifact_hash: Sha256
    environment_id: Sha256 | None = None
    input_data: JsonObject
    purpose: Literal["TEST", "USE"]
    policy_version: str = Field(min_length=1)
    created_at: datetime


class ExecutionResultRecord(ExecutionResult):
    execution_id: UUID
    preparation_ms: int | None = Field(default=None, ge=0)
    error_category: str | None = None
    created_at: datetime


class EpisodeRecord(ContractModel):
    run_id: UUID
    task_summary: str = Field(min_length=1)
    tool_id: UUID | None = None
    version: int | None = Field(default=None, ge=1)
    environment_id: Sha256 | None = None
    outcome: str = Field(min_length=1)
    duration_ms: int = Field(ge=0)
    tokens: int = Field(ge=0)
    error_category: str | None = None
    created_at: datetime
