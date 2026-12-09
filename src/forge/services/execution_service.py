"""Provider independent policy, authorization, and audit for tool execution."""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from datetime import UTC, datetime
from threading import BoundedSemaphore
from typing import TYPE_CHECKING

from packaging.utils import canonicalize_name

from ..registry import repository
from ..registry.database import Database
from ..registry.integrity import verify_code_hash
from ..schemas.ExecutionRequest import ExecutionRequest
from ..schemas.ExecutionResult import ExecutionResult
from ..schemas.RegistryRecords import ExecutionRequestRecord, ExecutionResultRecord
from ..schemas.ToolSpec import ToolSpec
from .registry_service import get_tool_version, is_executable

if TYPE_CHECKING:
    from ..sandbox.config import SandboxConfig
    from ..sandbox.provider import SandboxProvider


def _bounded_utf8(value: str, limit: int) -> str:
    return value.encode("utf-8")[:limit].decode("utf-8", errors="ignore")


class ExecutionSupervisor:
    """Authorize, dispatch, and record one tool execution.

    The provider owns sandbox lifetime and must enforce its execution timeout.
    A synchronous provider that never returns cannot be cancelled by this API.
    """

    def __init__(
        self,
        provider: SandboxProvider,
        config: SandboxConfig,
        database: Database,
        *,
        policy_version: str,
        authorize_test: Callable[[ExecutionRequest], bool] | None = None,
    ) -> None:
        if not policy_version:
            raise ValueError("policy_version is required")
        self.provider = provider
        self.config = config
        self.database = database
        self.policy_version = policy_version
        self.authorize_test = authorize_test
        self._semaphore = BoundedSemaphore(config.max_concurrent_executions)

    def validate_request(self, request: ExecutionRequest) -> None:
        if request.policy_version != self.policy_version:
            raise ValueError("execution policy version does not match")
        if request.artifact_hash != request.tool.tool_hash:
            raise ValueError("request artifact hash does not match the tool")
        input_size = len(
            json.dumps(request.input_data, ensure_ascii=False).encode("utf-8")
        )
        if input_size > self.config.max_input_bytes:
            raise ValueError("execution input exceeds the configured byte limit")
        self.validate_artifact(request.tool)
        self.validate_dependencies(request.tool)

    def validate_artifact(self, tool: ToolSpec) -> None:
        if not verify_code_hash(tool):
            raise ValueError("tool artifact hash or source code is invalid")
        if tool.policy_version != self.policy_version:
            raise ValueError("tool policy version does not match")

    def validate_dependencies(self, tool: ToolSpec) -> None:
        """Check exact versions; enforce the allowlist when one is configured."""
        allowed = set(self.config.allowed_dependencies)
        seen: set[str] = set()
        for package in tool.dependencies:
            normalized = canonicalize_name(package.name)
            if normalized in seen:
                raise ValueError("duplicate dependency")
            if allowed and f"{normalized}=={package.version}" not in allowed:
                raise ValueError("dependency is not authorized")
            seen.add(normalized)

    def check_authorization(self, request: ExecutionRequest) -> None:
        """Re-read the registry immediately before dispatching to the provider."""
        with self.database.transaction() as connection:
            stored = get_tool_version(
                connection, request.tool.tool_id, request.tool.version
            )
            if (
                stored.tool_hash != request.artifact_hash
                or stored.source_code != request.tool.source_code
                or stored.environment_id != request.tool.environment_id
                or stored.dependencies != request.tool.dependencies
            ):
                raise PermissionError("request does not match the registered tool")
            if request.purpose == "USE":
                if not is_executable(
                    connection, request.tool.tool_id, request.tool.version
                ):
                    raise PermissionError("tool version is not approved for use")
            elif self.authorize_test is None or not self.authorize_test(request):
                raise PermissionError("TEST execution requires validation authorization")

    def validate_result(self, result: ExecutionResult) -> ExecutionResult:
        if not isinstance(result, ExecutionResult):
            raise TypeError("sandbox provider did not return an ExecutionResult")
        logs = _bounded_utf8(
            result.bounded_logs, min(int(self.config.max_output_bytes), 65_536)
        )
        normalized = result.model_copy(update={"bounded_logs": logs})
        if normalized.timeout or normalized.status == "TIMEOUT":
            return normalized.model_copy(
                update={"status": "TIMEOUT", "output": None, "timeout": True}
            )
        if normalized.status == "SUCCESS":
            if normalized.exit_code not in (None, 0):
                return normalized.model_copy(
                    update={"status": "RUNTIME_ERROR", "output": None}
                )
            if normalized.output is None:
                return normalized.model_copy(
                    update={"status": "INVALID_OUTPUT", "error_type": "MissingOutput"}
                )
            output_size = len(
                json.dumps(normalized.output, ensure_ascii=False).encode("utf-8")
            )
            if output_size > self.config.max_output_bytes:
                return normalized.model_copy(
                    update={
                        "status": "INVALID_OUTPUT",
                        "output": None,
                        "error_type": "OutputTooLarge",
                    }
                )
        return normalized

    def execute(self, request: ExecutionRequest) -> ExecutionResult:
        request = request.model_copy(deep=True)
        self.validate_request(request)
        with self._semaphore:
            self.check_authorization(request)
            with self.database.transaction() as connection:
                repository.insert_execution_request(
                    connection,
                    ExecutionRequestRecord(
                        execution_id=request.execution_id,
                        tool_id=request.tool.tool_id,
                        version=request.tool.version,
                        artifact_hash=request.artifact_hash,
                        environment_id=request.tool.environment_id,
                        input_data=request.input_data,
                        purpose=request.purpose,
                        policy_version=request.policy_version,
                        created_at=datetime.now(UTC),
                    ),
                )

            started = time.monotonic()
            try:
                result = self.validate_result(self.provider.execute(request))
            except TimeoutError:
                result = ExecutionResult(
                    status="TIMEOUT",
                    duration_ms=int((time.monotonic() - started) * 1000),
                    timeout=True,
                    error_type="TimeoutError",
                )
            except Exception as exc:  # noqa: BLE001 - provider errors become audit records
                result = ExecutionResult(
                    status="INFRA_ERROR",
                    duration_ms=int((time.monotonic() - started) * 1000),
                    error_type=type(exc).__name__,
                )

            elapsed_ms = int((time.monotonic() - started) * 1000)
            if result.status == "SUCCESS" and (
                result.duration_ms > self.config.execution_timeout * 1000
                or elapsed_ms > self.config.sandbox_timeout * 1000
            ):
                result = result.model_copy(
                    update={"status": "TIMEOUT", "output": None, "timeout": True}
                )
            error_category = {
                "RUNTIME_ERROR": "TOOL_ERROR",
                "TIMEOUT": "TIMEOUT",
                "INVALID_OUTPUT": "INVALID_OUTPUT",
                "INFRA_ERROR": "INFRASTRUCTURE",
                "CANCELLED": "CANCELLED",
            }.get(result.status)
            with self.database.transaction() as connection:
                repository.insert_execution_result(
                    connection,
                    ExecutionResultRecord(
                        **result.model_dump(),
                        execution_id=request.execution_id,
                        error_category=error_category,
                        created_at=datetime.now(UTC),
                    ),
                )
            return result
