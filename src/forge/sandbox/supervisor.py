
class ExecutionSupervisor:

    def __init__(
        self,
        backend: SandboxBackend,
        execution_repository: ExecutionRepository,
        approval_repository: ApprovalRepository,
        config: SandboxConfig,
    ):
        ...

def validate_request(
    self,
    request: ExecutionRequest
) -> None:
    ...

def validate_artifact(
    self,
    tool_spec: ToolSpec
) -> None:
    ...

def validate_dependencies(
    self,
    tool_spec: ToolSpec
) -> None:
    ...

def check_authorization(
    self,
    request: ExecutionRequest
) -> None:
    ...

def validate_result(
    self,
    result: ExecutionResult
) -> None:
    ...

def execute(
    self,
    request: ExecutionRequest
) -> ExecutionResult:
    ...