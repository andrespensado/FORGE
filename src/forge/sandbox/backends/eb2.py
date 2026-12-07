from e2b import Sandbox

class E2BBackend:

    def __init__(self, config: SandboxConfig):
        ...

    def create_sandbox(self) -> Sandbox:
        return Sandbox.create(
            timeout=60,
            allow_internet_access=False,
            network={"allow_public_traffic": False},
        )

    def prepare_environment(
        self,
        sandbox: Sandbox,
        request: ExecutionRequest
    ) -> None:
        ...

    def run_tool(
        self,
        sandbox: Sandbox
    ) -> CommandResult:
        ...    

    def collect_result(
        self,
        sandbox: Sandbox,
        command_result: CommandResult
    ) -> ExecutionResult:
        ...

    def destroy_sandbox(
        self,
        sandbox: Sandbox
    ) -> None:
        ...

    def execute(
        self,
        request: ExecutionRequest
    ) -> ExecutionResult:
        ...