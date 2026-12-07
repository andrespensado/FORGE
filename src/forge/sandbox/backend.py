from typing import Protocol

from src.forge.schemas.ExecutionRequest import ExecutionRequest
from src.forge.schemas.ExecutionResult import ExecutionResult


class SandboxBackend(Protocol):

    def execute(
        self,
        request: ExecutionRequest
    ) -> ExecutionResult:
        ...