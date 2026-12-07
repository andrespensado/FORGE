"""Human decision tied to an exact artifact and validation report."""

from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, Field

from ._common import ContractModel, Sha256


class Approval(ContractModel):
    artifact_hash: Sha256
    report_id: UUID
    reviewer: str = Field(min_length=1)
    decision: Literal["APPROVE", "REJECT"]
    timestamp: AwareDatetime
