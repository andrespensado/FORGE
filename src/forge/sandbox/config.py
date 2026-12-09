import os

from dotenv import load_dotenv
from pydantic import BaseModel, Field, model_validator

load_dotenv()

class SandboxConfig(BaseModel):
    backend: str = "e2b"
    template: str = None
    execution_timeout: int = Field(
        default_factory=lambda: int(os.environ["FORGE_EXECUTION_TIMEOUT"]), gt=0
    )
    sandbox_timeout: int = Field(
        default_factory=lambda: int(os.environ["FORGE_SANDBOX_TIMEOUT"]), gt=0
    )
    max_concurrent_executions: int = Field(
        default_factory=lambda: int(os.environ["FORGE_MAX_CONCURRENT_SANDBOXES"]), gt=0
    )
    max_output_bytes: int = Field(default=65536, gt=0)
    max_input_bytes: int = Field(default=262144, gt=0)
    allowed_dependencies: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_timeouts(self):
        if self.execution_timeout >= self.sandbox_timeout:
            raise ValueError(
                "Execution timeout must be lower than sandbox timeout."
            )

        return self
