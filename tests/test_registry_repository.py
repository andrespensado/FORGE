"""Persistence checks for registry transactions and versioned evidence."""

import json
import sqlite3
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest

from forge.registry import repository
from forge.registry.database import Database
from forge.registry.integrity import verify_code_hash
from forge.services.registry_service import (
    get_active_tools,
    get_approval,
    get_latest_approved_version,
    get_tool_version,
    is_executable,
    list_tools,
    register_tool,
    update_status,
    verify_integrity,
)
from forge.schemas import (
    ApprovalRecord,
    EpisodeRecord,
    ExecutionRequestRecord,
    ExecutionResultRecord,
    ToolProposal,
    ToolSpec,
    ToolStatus,
    ValidationReportRecord,
)

HASH = "a" * 64
ENVIRONMENT = "b" * 64


def candidate(
    tool_id: str, version: int, dependencies: list[dict] | None = None
) -> ToolSpec:
    return ToolSpec.model_validate(
        {
            "tool_id": tool_id,
            "name": "aggregate",
            "version": version,
            "description": "Aggregate synthetic amounts by currency.",
            "tags": ["aggregate", "money"],
            "input_schema": {"type": "object"},
            "output_schema": {"type": "object"},
            "source_code": "def run(payload): return {}",
            "code_hash": HASH,
            "tool_hash": HASH,
            "status": "CANDIDATE",
            "created_at": datetime.now(UTC),
            "parent_version": version - 1 if version > 1 else None,
            "policy_version": "policy-v1",
            "runner_version": "runner-v1",
            "dependencies": dependencies or [],
            "runtime_version": "python-3.12",
        }
    )


@pytest.fixture
def database(tmp_path) -> Database:
    db = Database(tmp_path / "registry.sqlite3")
    db.initialize()
    db.initialize()  # Startup may run more than once.
    return db


def test_register_tool_returns_complete_version(database: Database) -> None:
    proposal = ToolProposal(
        name="aggregate",
        description="Aggregate synthetic amounts by currency.",
        tags=["aggregate", "money"],
        input_schema={"type": "object"},
        output_schema={"type": "object"},
        source_code="def run(payload): return {}",
        dependencies=[{"name": "pandas", "version": "2.2.3"}],
    )
    with database.transaction() as conn:
        tool = register_tool(
            conn,
            proposal,
            policy_version="policy-v1",
            runner_version="runner-v1",
            runtime_version="python-3.12",
        )
        assert tool.version == 1
        assert verify_code_hash(tool)
        assert repository.get_tool(conn, tool.tool_id)["name"] == proposal.name
        row = repository.get_version(conn, tool.tool_id, 1)
        assert repository.get_latest_version(conn, tool.tool_id)["version"] == 1
        assert row["code_hash"] == tool.code_hash
        assert row["tool_hash"] == tool.tool_hash
        assert json.loads(row["dependencies"]) == [
            {"name": "pandas", "version": "2.2.3"}
        ]
        assert get_tool_version(conn, tool.tool_id, 1) == tool


def test_register_tool_rejects_bad_dependencies_before_insert(
    database: Database,
) -> None:
    proposal = ToolProposal(
        name="aggregate",
        description="Aggregate synthetic amounts by currency.",
        tags=["aggregate"],
        input_schema={"type": "object"},
        output_schema={"type": "object"},
        source_code="def run(payload): return {}",
        dependencies=[{"name": "pandas", "version": ">=2.2"}],
    )
    with database.transaction() as conn:
        with pytest.raises(ValueError, match="dependency version"):
            register_tool(
                conn,
                proposal,
                policy_version="policy-v1",
                runner_version="runner-v1",
                runtime_version="python-3.12",
            )
        assert conn.execute("SELECT count(*) FROM tools").fetchone()[0] == 0


def test_update_status_and_verify_integrity(database: Database) -> None:
    proposal = ToolProposal(
        name="aggregate",
        description="Aggregate synthetic amounts by currency.",
        tags=["aggregate"],
        input_schema={"type": "object"},
        output_schema={"type": "object"},
        source_code="def run(payload): return {}",
    )
    with database.transaction() as conn:
        tool = register_tool(
            conn,
            proposal,
            policy_version="policy-v1",
            runner_version="runner-v1",
            runtime_version="python-3.12",
        )
        assert verify_integrity(conn, tool.tool_id, 1)
        updated = update_status(conn, tool.tool_id, 1, ToolStatus.QUARANTINED)
        assert updated.status == ToolStatus.QUARANTINED
        assert repository.get_version(conn, tool.tool_id, 1)["status"] == "QUARANTINED"
        assert verify_integrity(conn, tool.tool_id, 1)
        assert not verify_integrity(conn, tool.tool_id, 99)
        with pytest.raises(LookupError):
            update_status(conn, tool.tool_id, 99, ToolStatus.TESTING)

        conn.execute(
            "UPDATE tool_versions SET source_code = ? WHERE tool_id = ? AND version = 1",
            ("def run(payload): return {'changed': True}", str(tool.tool_id)),
        )
        assert not verify_integrity(conn, tool.tool_id, 1)


def test_is_executable_requires_exact_approval_and_integrity(
    database: Database,
) -> None:
    proposal = ToolProposal(
        name="aggregate",
        description="Aggregate synthetic amounts by currency.",
        tags=["aggregate"],
        input_schema={"type": "object"},
        output_schema={"type": "object"},
        source_code="def run(payload): return {}",
    )
    with database.transaction() as conn:
        tool = register_tool(
            conn,
            proposal,
            policy_version="policy-v1",
            runner_version="runner-v1",
            runtime_version="python-3.12",
        )
        repository.insert_version(
            conn, tool.model_copy(update={"version": 2, "parent_version": 1})
        )
        assert not is_executable(conn, tool.tool_id, 1)
        assert not is_executable(conn, tool.tool_id, 2)

        report_id = uuid4()
        repository.insert_validation_report(
            conn,
            ValidationReportRecord(
                report_id=report_id,
                tool_id=tool.tool_id,
                version=1,
                artifact_hash=tool.tool_hash,
                static_findings=[],
                test_suite_id="aggregate-v1",
                cases=["empty"],
                outcomes=[{"case_id": "empty", "passed": True}],
                policy_version="policy-v1",
                verdict="PASS",
                created_at=datetime.now(UTC),
            ),
        )
        assert repository.attach_validation_report(conn, tool.tool_id, 1, report_id)
        approval_id = uuid4()
        repository.insert_approval(
            conn,
            ApprovalRecord(
                approval_id=approval_id,
                tool_id=tool.tool_id,
                version=1,
                artifact_hash=tool.tool_hash,
                report_id=report_id,
                reviewer="andre",
                decision="APPROVE",
                timestamp=datetime.now(UTC),
            ),
        )
        assert repository.attach_approval(conn, tool.tool_id, 1, approval_id)
        assert is_executable(conn, tool.tool_id, 1)
        assert not is_executable(conn, tool.tool_id, 2)

        conn.execute(
            "UPDATE approvals SET decision = 'REJECT' WHERE approval_id = ?",
            (str(approval_id),),
        )
        assert not is_executable(conn, tool.tool_id, 1)
        conn.execute(
            "UPDATE approvals SET decision = 'APPROVE' WHERE approval_id = ?",
            (str(approval_id),),
        )
        conn.execute(
            "UPDATE tool_versions SET source_code = ? WHERE tool_id = ? AND version = 1",
            ("def run(payload): return {'changed': True}", str(tool.tool_id)),
        )
        assert not is_executable(conn, tool.tool_id, 1)


def test_transaction_rolls_back_all_registry_writes(database: Database) -> None:
    tool_id = str(uuid4())
    with pytest.raises(RuntimeError, match="abort"), database.transaction() as conn:
        repository.insert_tool(conn, candidate(tool_id, 1))
        repository.insert_version(conn, candidate(tool_id, 1))
        raise RuntimeError("abort")

    with database.transaction() as conn:
        assert repository.get_tool(conn, tool_id) is None
        assert repository.get_version(conn, tool_id, 1) is None
        assert repository.get_latest_version(conn, tool_id) is None


def test_dependencies_are_versioned_and_only_active_tools_are_discoverable(
    database: Database,
) -> None:
    tool_id = str(uuid4())
    with database.transaction() as conn:
        repository.insert_tool(conn, candidate(tool_id, 1))
        repository.insert_version(conn, candidate(tool_id, 1))
        repository.insert_version(
            conn, candidate(tool_id, 2, [{"name": "pandas", "version": "2.2.3"}])
        )
        assert repository.list_active_versions(conn) == []
        assert repository.set_environment(conn, tool_id, 1, HASH, ENVIRONMENT)
        assert not repository.set_environment(conn, tool_id, 1, HASH, ENVIRONMENT)
        assert not repository.set_status(conn, tool_id, 2, "TESTING", "ACTIVE")
        assert repository.set_status(conn, tool_id, 1, "CANDIDATE", "ACTIVE")
        latest = repository.get_latest_version(conn, tool_id)
        assert latest["version"] == 2
        assert latest["name"] == "aggregate"

    with database.transaction() as conn:
        first = repository.get_version(conn, tool_id, 1)
        second = repository.get_version(conn, tool_id, 2)
        assert json.loads(first["dependencies"]) == []
        assert first["environment_id"] == ENVIRONMENT
        assert json.loads(second["dependencies"]) == [
            {"name": "pandas", "version": "2.2.3"}
        ]
        assert second["environment_id"] is None
        assert [row["version"] for row in repository.list_active_versions(conn)] == [1]
        assert get_latest_approved_version(conn, tool_id) is None
        assert [tool.version for tool in list_tools(conn)] == [2]
        assert get_active_tools(conn) == []


def test_report_and_approval_must_match_exact_version(database: Database) -> None:
    tool_id = str(uuid4())
    report_id = str(uuid4())
    approval_id = str(uuid4())
    with database.transaction() as conn:
        repository.insert_tool(conn, candidate(tool_id, 1))
        repository.insert_version(conn, candidate(tool_id, 1))
        assert repository.set_environment(conn, tool_id, 1, HASH, ENVIRONMENT)
        report = {
            "report_id": report_id,
            "tool_id": tool_id,
            "version": 1,
            "artifact_hash": HASH,
            "static_findings": [],
            "test_suite_id": "aggregate-v1",
            "cases": ["empty"],
            "outcomes": [{"case_id": "empty", "passed": True}],
            "policy_version": "policy-v1",
            "verdict": "PASS",
            "created_at": datetime.now(UTC),
        }
        with pytest.raises(ValueError, match="artifact hash"):
            repository.insert_validation_report(
                conn,
                ValidationReportRecord.model_validate(
                    report | {"artifact_hash": "c" * 64}
                ),
            )
        with pytest.raises(ValueError, match="PASS requires"):
            repository.insert_validation_report(
                conn,
                ValidationReportRecord.model_validate(
                    report | {"outcomes": [{"case_id": "empty", "passed": False}]}
                ),
            )
        repository.insert_validation_report(
            conn, ValidationReportRecord.model_validate(report)
        )
        assert repository.attach_validation_report(conn, tool_id, 1, report_id)
        assert not repository.attach_validation_report(conn, tool_id, 1, report_id)

        approval = {
            "approval_id": approval_id,
            "tool_id": tool_id,
            "version": 1,
            "artifact_hash": HASH,
            "report_id": report_id,
            "reviewer": "andre",
            "decision": "APPROVE",
            "timestamp": datetime.now(UTC),
        }
        with pytest.raises(ValueError, match="validation report"):
            repository.insert_approval(
                conn, ApprovalRecord.model_validate(approval | {"version": 2})
            )
        with pytest.raises(ValueError, match="timestamp"):
            repository.insert_approval(
                conn,
                ApprovalRecord.model_validate(approval | {"timestamp": datetime.now()}),
            )
        repository.insert_approval(conn, ApprovalRecord.model_validate(approval))
        assert repository.attach_approval(conn, tool_id, 1, approval_id)
        assert repository.get_approval(conn, approval_id)["decision"] == "APPROVE"
        stored_approval = get_approval(conn, approval_id)
        assert stored_approval.approval_id == UUID(approval_id)
        assert stored_approval.timestamp == approval["timestamp"]
        assert get_approval(conn, uuid4()) is None
        repository.insert_version(conn, candidate(tool_id, 2))
        assert [tool.version for tool in list_tools(conn)] == [2]
        assert get_latest_approved_version(conn, tool_id).version == 1
        assert [tool.version for tool in get_active_tools(conn)] == [1]
        assert repository.set_status(conn, tool_id, 1, "CANDIDATE", "REVOKED")
        assert get_latest_approved_version(conn, tool_id) is None
        assert get_active_tools(conn) == []
        assert (
            repository.get_validation_report(conn, report_id)["environment_id"]
            == ENVIRONMENT
        )
        assert json.loads(repository.get_validation_report(conn, report_id)["dependencies"]) == []


def test_foreign_keys_and_json_constraints_are_active(database: Database) -> None:
    with database.transaction() as conn, pytest.raises(sqlite3.IntegrityError):
        repository.insert_version(conn, candidate(str(uuid4()), 1))

    tool_id = str(uuid4())
    with database.transaction() as conn:
        repository.insert_tool(conn, candidate(tool_id, 1))
        repository.insert_version(conn, candidate(tool_id, 1))
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "UPDATE tool_versions SET tags = ? WHERE tool_id = ? AND version = 1",
                ('{"bad":1}', tool_id),
            )


def test_execution_and_episode_are_recorded(database: Database) -> None:
    tool_id = str(uuid4())
    execution_id = str(uuid4())
    run_id = str(uuid4())
    with database.transaction() as conn:
        repository.insert_tool(conn, candidate(tool_id, 1))
        repository.insert_version(conn, candidate(tool_id, 1))
        repository.insert_execution_request(
            conn,
            ExecutionRequestRecord(
                execution_id=UUID(execution_id),
                tool_id=UUID(tool_id),
                version=1,
                artifact_hash=HASH,
                input_data={"amounts": [1, 2]},
                purpose="TEST",
                policy_version="policy-v1",
                created_at=datetime.now(UTC),
            ),
        )
        with pytest.raises(ValueError, match="bounded_logs"):
            repository.insert_execution_result(
                conn,
                ExecutionResultRecord.model_validate(
                    {
                        "execution_id": execution_id,
                        "status": "RUNTIME_ERROR",
                        "duration_ms": 4,
                        "timeout": False,
                        "created_at": datetime.now(UTC),
                        "bounded_logs": "é" * 32_769,
                    }
                ),
            )
        repository.insert_execution_result(
            conn,
            ExecutionResultRecord.model_validate(
                {
                    "execution_id": execution_id,
                    "status": "SUCCESS",
                    "output": {"total": 3},
                    "duration_ms": 4,
                    "timeout": False,
                    "created_at": datetime.now(UTC),
                }
            ),
        )
        repository.insert_episode(
            conn,
            EpisodeRecord.model_validate(
                {
                    "run_id": run_id,
                    "task_summary": "sumar importes sintéticos",
                    "tool_id": tool_id,
                    "version": 1,
                    "outcome": "SUCCESS",
                    "duration_ms": 4,
                    "tokens": 0,
                    "created_at": datetime.now(UTC),
                }
            ),
        )
        stored = conn.execute(
            """SELECT r.output, q.input_data, q.tool_id, q.version
               FROM execution_results AS r
               JOIN execution_requests AS q USING (execution_id)
               WHERE execution_id = ?""",
            (execution_id,),
        ).fetchone()
        assert json.loads(stored["output"]) == {"total": 3}
        assert json.loads(stored["input_data"]) == {"amounts": [1, 2]}
        assert stored["tool_id"] == tool_id
        assert conn.execute("SELECT count(*) FROM episodes").fetchone()[0] == 1

        with pytest.raises(sqlite3.IntegrityError):
            repository.insert_execution_result(
                conn,
                ExecutionResultRecord(
                    execution_id=uuid4(),
                    status="SUCCESS",
                    duration_ms=1,
                    created_at=datetime.now(UTC),
                ),
            )


def test_initialize_migrates_existing_executions(tmp_path) -> None:
    db = Database(tmp_path / "existing.sqlite3")
    db.initialize()
    tool_id = str(uuid4())
    execution_id = str(uuid4())
    with db.transaction() as conn:
        repository.insert_tool(conn, candidate(tool_id, 1))
        repository.insert_version(conn, candidate(tool_id, 1))
        conn.execute(
            """CREATE TABLE executions (
                execution_id TEXT PRIMARY KEY, tool_id TEXT NOT NULL,
                version INTEGER NOT NULL, artifact_hash TEXT NOT NULL,
                environment_id TEXT, purpose TEXT NOT NULL, status TEXT NOT NULL,
                output TEXT, exit_code INTEGER, preparation_ms INTEGER,
                duration_ms INTEGER NOT NULL, timeout INTEGER NOT NULL,
                oom INTEGER NOT NULL, bounded_logs TEXT NOT NULL,
                error_type TEXT, error_category TEXT, policy_version TEXT NOT NULL,
                created_at TEXT NOT NULL
            )"""
        )
        conn.execute(
            """INSERT INTO executions VALUES (
                ?, ?, 1, ?, NULL, 'TEST', 'SUCCESS', '{"total":3}',
                0, 1, 4, 0, 0, '', NULL, NULL, 'policy-v1', ?
            )""",
            (execution_id, tool_id, HASH, datetime.now(UTC).isoformat()),
        )

    db.initialize()
    db.initialize()
    with db.transaction() as conn:
        request = conn.execute(
            "SELECT * FROM execution_requests WHERE execution_id = ?",
            (execution_id,),
        ).fetchone()
        result = conn.execute(
            "SELECT * FROM execution_results WHERE execution_id = ?",
            (execution_id,),
        ).fetchone()
        assert request["tool_id"] == tool_id
        assert request["input_data"] is None  # The old table never recorded it.
        assert json.loads(result["output"]) == {"total": 3}
        assert "oom" not in {
            row["name"] for row in conn.execute("PRAGMA table_info(execution_results)")
        }
        assert conn.execute(
            "SELECT 1 FROM sqlite_master WHERE name = 'executions'"
        ).fetchone() is None


def test_initialize_adds_dependency_columns_to_legacy_versions(tmp_path) -> None:
    db_path = tmp_path / "legacy.sqlite3"
    tool_id = str(uuid4())
    with sqlite3.connect(db_path) as conn:
        conn.executescript(
            """CREATE TABLE tools (tool_id TEXT PRIMARY KEY, name TEXT, created_at TEXT);
               CREATE TABLE tool_versions (
                   tool_id TEXT NOT NULL, version INTEGER NOT NULL,
                   status TEXT NOT NULL, source_sha256 TEXT NOT NULL,
                   artifact_hash TEXT NOT NULL,
                   PRIMARY KEY (tool_id, version)
               );"""
        )
        conn.execute(
            "INSERT INTO tools VALUES (?, ?, ?)", (tool_id, "legacy", "2026-01-01")
        )
        conn.execute(
            "INSERT INTO tool_versions VALUES (?, ?, ?, ?, ?)",
            (tool_id, 1, "ACTIVE", HASH, HASH),
        )

    db = Database(db_path)
    db.initialize()
    db.initialize()
    with db.transaction() as conn:
        row = repository.get_version(conn, tool_id, 1)
        assert row["dependencies"] == "[]"
        assert row["code_hash"] == HASH
        assert row["tool_hash"] == HASH
        assert "resolved_dependencies" not in set(row.keys())
        assert row["runtime_version"] is None  # Unknown, so must be revalidated.
        assert repository.list_active_versions(conn) == []


def test_initialize_replaces_legacy_resolved_columns_with_direct_dependencies(tmp_path) -> None:
    db = Database(tmp_path / "old_manifest.sqlite3")
    db.initialize()
    tool_id = str(uuid4())
    report_id = str(uuid4())
    with db.transaction() as conn:
        tool = candidate(tool_id, 1, [{"name": "pandas", "version": "2.2.3"}])
        repository.insert_tool(conn, tool)
        repository.insert_version(conn, tool)
        conn.execute("ALTER TABLE tool_versions ADD COLUMN resolved_dependencies TEXT")
        conn.execute("UPDATE tool_versions SET resolved_dependencies = '[]'")
        conn.execute("DROP TABLE validation_reports")
        conn.execute(
            """CREATE TABLE validation_reports (
                report_id TEXT PRIMARY KEY, tool_id TEXT NOT NULL,
                version INTEGER NOT NULL, artifact_hash TEXT NOT NULL,
                environment_id TEXT, resolved_dependencies TEXT,
                static_findings TEXT NOT NULL, test_suite_id TEXT NOT NULL,
                cases TEXT NOT NULL, outcomes TEXT NOT NULL,
                policy_version TEXT NOT NULL, verdict TEXT NOT NULL,
                created_at TEXT NOT NULL
            )"""
        )
        conn.execute(
            """INSERT INTO validation_reports VALUES (
                ?, ?, 1, ?, NULL, '[]', '[]', 'suite', '["empty"]',
                '[{"case_id":"empty","passed":true}]', 'policy-v1', 'PASS', ?
            )""",
            (report_id, tool_id, HASH, datetime.now(UTC).isoformat()),
        )

    db.initialize()
    db.initialize()
    with db.transaction() as conn:
        version_columns = {row["name"] for row in conn.execute("PRAGMA table_info(tool_versions)")}
        report_columns = {row["name"] for row in conn.execute("PRAGMA table_info(validation_reports)")}
        report = repository.get_validation_report(conn, report_id)
        assert "resolved_dependencies" not in version_columns | report_columns
        assert json.loads(report["dependencies"]) == [{"name": "pandas", "version": "2.2.3"}]
