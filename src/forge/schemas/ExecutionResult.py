"""Bounded response from the trusted execution supervisor."""

from typing import Literal

from pydantic import Field

from ._common import ContractModel, JsonObject


class ExecutionResult(ContractModel):
    status: Literal[
        "SUCCESS", "RUNTIME_ERROR", "TIMEOUT", "OOM", "INVALID_OUTPUT", "INFRA_ERROR"
    ]
    output: JsonObject | None = None
    exit_code: int | None = None
    duration_ms: int = Field(ge=0)
    timeout: bool = False
    oom: bool = False
    bounded_logs: str = ""
    error_type: str | None = None
