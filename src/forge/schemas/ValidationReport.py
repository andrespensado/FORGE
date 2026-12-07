"""Independent static and functional validation evidence."""

from typing import Literal

from pydantic import Field

from ._common import ContractModel, Sha256


class StaticFinding(ContractModel):
    code: str = Field(min_length=1)
    message: str = Field(min_length=1)
    severity: Literal["ERROR", "WARNING"]


class CaseOutcome(ContractModel):
    case_id: str = Field(min_length=1)
    passed: bool
    details: str | None = None


class ValidationReport(ContractModel):
    artifact_hash: Sha256
    static_findings: list[StaticFinding] = Field(default_factory=list)
    test_suite_id: str = Field(min_length=1)
    cases: list[str] = Field(default_factory=list)
    outcomes: list[CaseOutcome] = Field(default_factory=list)
    policy_version: str = Field(min_length=1)
    verdict: Literal["PASS", "FAIL"]
