"""Shared types for serializable FORGE contracts."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, JsonValue, StringConstraints

type JsonObject = dict[str, JsonValue]
type Sha256 = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]


class ContractModel(BaseModel):
    model_config = ConfigDict(extra="forbid")
