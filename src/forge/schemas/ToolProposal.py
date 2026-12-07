"""Fields supplied when proposing a tool implementation."""

from pydantic import Field

from ._common import ContractModel, JsonObject


class DependencySpec(ContractModel):
    name: str = Field(min_length=1)
    version: str = Field(min_length=1)


class ToolProposal(ContractModel):
    name: str = Field(min_length=1, max_length=64)
    description: str = Field(min_length=15, max_length=1000)
    tags: list[str]
    input_schema: JsonObject
    output_schema: JsonObject
    source_code: str = Field(min_length=1, max_length=32768)
    dependencies: list[DependencySpec] = Field(default_factory=list)
