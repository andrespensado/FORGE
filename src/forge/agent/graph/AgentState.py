"""Serializable state passed between FORGE graph nodes."""

from uuid import UUID

from pydantic import Field

from ...schemas._common import ContractModel, JsonObject, JsonValue


class AgentState(ContractModel):
    run_id: UUID
    task: str = Field(min_length=1)
    input_data: JsonObject
    candidate_id: UUID | None = None
    retrieved_tool_ids: list[UUID] = Field(default_factory=list)
    selected_tool_version: int | None = Field(default=None, ge=1)
    attempts: int = Field(default=0, ge=0)
    validation_report_id: UUID | None = None
    execution_id: UUID | None = None
    final_result: JsonValue | None = None
    error: str | None = None
