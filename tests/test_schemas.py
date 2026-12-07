"""Check that boundary contracts round-trip and reject unsafe inputs."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from pydantic import ValidationError

from forge.schemas import (
    AgentState,
    Approval,
    ExecutionRequest,
    ExecutionResult,
    ToolProposal,
    ToolSpec,
    ValidationReport,
)
from forge.validation import validate_report, validate_tool_proposal

ARTIFACT_HASH = "a" * 64


def test_dependency_rules_are_checked_outside_tool_proposal() -> None:
    valid = {
        "name": "aggregate",
        "description": "Aggregate synthetic amounts by currency.",
        "tags": ["aggregate"],
        "input_schema": {"type": "object"},
        "output_schema": {"type": "object"},
        "source_code": "def run(payload): return {}",
    }
    assert ToolProposal(**valid).dependencies == []
    for dependencies in (
        [{"name": "pandas", "version": ">=2.2"}],
        [{"name": "https://example.com/pkg", "version": "1.0"}],
        [
            {"name": "my_pkg", "version": "1.0"},
            {"name": "my-pkg", "version": "1.0"},
        ],
    ):
        proposal = ToolProposal(**(valid | {"dependencies": dependencies}))
        with pytest.raises(ValueError):
            validate_tool_proposal(proposal)


def test_agent_state_is_serializable_and_has_independent_defaults() -> None:
    first = AgentState(
        run_id=uuid4(), task="sumar importes", input_data={"amounts": [1, 2]}
    )
    second = AgentState(run_id=uuid4(), task="otra tarea", input_data={})
    first.retrieved_tool_ids.append(uuid4())

    restored = AgentState.model_validate_json(first.model_dump_json())
    assert restored == first
    assert second.retrieved_tool_ids == []
    assert restored.attempts == 0


def test_execution_request_rejects_bad_hash_purpose_and_non_json_payload() -> None:
    tool = ToolSpec.model_validate(
        {
            "tool_id": uuid4(),
            "version": 1,
            "name": "aggregate",
            "description": "Aggregate synthetic amounts by currency.",
            "tags": [],
            "input_schema": {"type": "object"},
            "output_schema": {"type": "object"},
            "source_code": "def run(payload): return {'sum': 3}",
            "dependencies": [],
            "code_hash": ARTIFACT_HASH,
            "tool_hash": ARTIFACT_HASH,
            "status": "CANDIDATE",
            "created_at": datetime.now(UTC),
            "policy_version": "v1",
            "runner_version": "runner-v1",
            "runtime_version": "python-3.12",
        }
    )
    valid = {
        "execution_id": uuid4(),
        "tool": tool,
        "artifact_hash": ARTIFACT_HASH,
        "input_data": {"amounts": [1, 2]},
        "purpose": "TEST",
        "policy_version": "v1",
    }
    assert (
        ExecutionRequest.model_validate_json(
            ExecutionRequest(**valid).model_dump_json()
        ).tool.source_code
        == tool.source_code
    )

    for changed in (
        {"artifact_hash": "not-a-sha256"},
        {"purpose": "EXECUTE"},
        {"input_data": {"bad": object()}},
        {"tool": tool.model_copy(update={"tool_hash": "b" * 64})},
    ):
        with pytest.raises(ValidationError):
            ExecutionRequest(**(valid | changed))


def test_execution_result_round_trips() -> None:
    result = ExecutionResult(status="SUCCESS", output={"sum": 3}, duration_ms=10)
    assert ExecutionResult.model_validate_json(result.model_dump_json()) == result


def test_validation_report_requires_matching_cases_for_pass() -> None:
    valid = {
        "artifact_hash": ARTIFACT_HASH,
        "test_suite_id": "aggregate-v1",
        "cases": ["empty", "mixed"],
        "outcomes": [
            {"case_id": "empty", "passed": True},
            {"case_id": "mixed", "passed": True},
        ],
        "policy_version": "v1",
        "verdict": "PASS",
    }
    report = ValidationReport(**valid)
    assert ValidationReport.model_validate_json(report.model_dump_json()) == report
    validate_report(report)
    with pytest.raises(ValueError, match="outcomes must match"):
        validate_report(
            ValidationReport(
                **(valid | {"outcomes": [{"case_id": "empty", "passed": True}]})
            )
        )
    with pytest.raises(ValueError, match="PASS requires"):
        validate_report(
            ValidationReport(
                **(
                    valid
                    | {
                        "outcomes": [
                            {"case_id": "empty", "passed": False},
                            {"case_id": "mixed", "passed": True},
                        ]
                    }
                )
            )
        )


def test_approval_requires_timezone_and_exact_hash() -> None:
    valid = {
        "artifact_hash": ARTIFACT_HASH,
        "report_id": uuid4(),
        "reviewer": "andre",
        "decision": "APPROVE",
        "timestamp": datetime.now(UTC),
    }
    approval = Approval(**valid)
    assert Approval.model_validate_json(approval.model_dump_json()) == approval
    with pytest.raises(ValidationError):
        Approval(**(valid | {"timestamp": datetime.now()}))
    with pytest.raises(ValidationError):
        Approval(**(valid | {"artifact_hash": "changed"}))
