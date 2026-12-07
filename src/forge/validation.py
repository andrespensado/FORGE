"""Rules checked before a tool proposal or validation report is persisted."""

import re

from packaging.version import InvalidVersion, Version

from .schemas.ToolProposal import ToolProposal
from .schemas.ValidationReport import ValidationReport


def validate_tool_proposal(proposal: ToolProposal) -> None:
    """Check direct dependency policy without changing the proposal DTO."""
    names: set[str] = set()
    for dependency in proposal.dependencies:
        if not re.fullmatch(
            r"[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?", dependency.name
        ):
            raise ValueError("dependency name must be a distribution name")
        try:
            Version(dependency.version)
        except InvalidVersion as exc:
            raise ValueError("dependency version must be exact and valid") from exc
        normalized = re.sub(r"[-_.]+", "-", dependency.name).lower()
        if normalized in names:
            raise ValueError("dependencies must have unique normalized names")
        names.add(normalized)


def validate_report(report: ValidationReport) -> None:
    """Reject inconsistent evidence before it is persisted."""
    case_ids = [outcome.case_id for outcome in report.outcomes]
    if len(set(report.cases)) != len(report.cases):
        raise ValueError("cases must have unique IDs")
    if len(set(case_ids)) != len(case_ids) or set(case_ids) != set(report.cases):
        raise ValueError("outcomes must match cases exactly")
    if report.verdict == "PASS" and (
        not report.cases
        or any(not outcome.passed for outcome in report.outcomes)
        or any(finding.severity == "ERROR" for finding in report.static_findings)
    ):
        raise ValueError("PASS requires cases that pass and no static errors")
