from typing import Protocol

from ..schemas.ExecutionRequest import ExecutionRequest
from ..schemas.ExecutionResult import ExecutionResult


class SandboxProvider(Protocol):
    def execute(self, request: ExecutionRequest) -> ExecutionResult:
        ...

    def cancel(self) -> bool:
        """Request cancellation of this provider instance's active execution."""
        ...
