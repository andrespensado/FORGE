"""SQL operations for the registry.

Each function receives a connection owned by ``Database.transaction()``.
The caller owns the transaction and commits or rolls back the whole use case.
Rows contain JSON as text; insert operations accept validated DTOs.
"""

import json
import sqlite3
from datetime import datetime
from typing import Any
from uuid import UUID

from ..schemas.RegistryRecords import (
    ApprovalRecord,
    EpisodeRecord,
    ExecutionRequestRecord,
    ExecutionResultRecord,
    ValidationReportRecord,
)
from ..schemas.ToolSpec import ToolSpec
from ..validation import validate_report, validate_tool_proposal


def _text(value: object) -> str:
    return value.isoformat() if isinstance(value, datetime) else str(value)


def _json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def insert_tool(conn: sqlite3.Connection, tool: ToolSpec) -> None:
    """Persist the identity shared by every version of this tool."""
    conn.execute(
        "INSERT INTO tools (tool_id, name, created_at) VALUES (?, ?, ?)",
        (_text(tool.tool_id), tool.name, _text(tool.created_at)),
    )


def get_tool(conn: sqlite3.Connection, tool_id: UUID | str) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT tool_id, name, created_at FROM tools WHERE tool_id = ?",
        (_text(tool_id),),
    ).fetchone()


def insert_version(conn: sqlite3.Connection, tool: ToolSpec) -> None:
    """Persist one validated version; dependencies belong to this version."""
    validate_tool_proposal(tool)
    record = tool.model_dump(mode="json")
    conn.execute(
        """INSERT INTO tool_versions (
            tool_id, version, description, tags, input_schema, output_schema,
            source_code, code_hash, tool_hash, status, created_at,
            parent_version, origin_run_id, validation_report_id, approval_id,
            policy_version, runner_version, dependencies, resolved_dependencies,
            runtime_version, environment_id
        ) VALUES (
            ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
        )""",
        (
            _text(record["tool_id"]),
            record["version"],
            record["description"],
            _json(record["tags"]),
            _json(record["input_schema"]),
            _json(record["output_schema"]),
            record["source_code"],
            record["code_hash"],
            record["tool_hash"],
            _text(record["status"]),
            _text(record["created_at"]),
            record.get("parent_version"),
            _text(record["origin_run_id"]) if record.get("origin_run_id") else None,
            _text(record["validation_report_id"])
            if record.get("validation_report_id")
            else None,
            _text(record["approval_id"]) if record.get("approval_id") else None,
            record["policy_version"],
            record["runner_version"],
            _json(record.get("dependencies", [])),
            _json(record["resolved_dependencies"])
            if record.get("resolved_dependencies") is not None
            else None,
            record["runtime_version"],
            record.get("environment_id"),
        ),
    )


def get_version(
    conn: sqlite3.Connection, tool_id: UUID | str, version: int
) -> sqlite3.Row | None:
    return conn.execute(
        """SELECT v.*, t.name
           FROM tool_versions AS v JOIN tools AS t ON t.tool_id = v.tool_id
           WHERE v.tool_id = ? AND v.version = ?""",
        (_text(tool_id), version),
    ).fetchone()


def get_latest_version(
    conn: sqlite3.Connection, tool_id: UUID | str
) -> sqlite3.Row | None:
    """Return the highest numbered version for a tool, regardless of status."""
    return conn.execute(
        """SELECT v.*, t.name
           FROM tool_versions AS v JOIN tools AS t ON t.tool_id = v.tool_id
           WHERE v.tool_id = ?
           ORDER BY v.version DESC
           LIMIT 1""",
        (_text(tool_id),),
    ).fetchone()


def list_latest_versions(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """Return the latest version of each tool, including unapproved versions."""
    return conn.execute(
        """SELECT v.*, t.name
           FROM tools AS t JOIN tool_versions AS v ON v.tool_id = t.tool_id
           WHERE v.version = (
               SELECT MAX(other.version) FROM tool_versions AS other
               WHERE other.tool_id = t.tool_id
           )
           ORDER BY t.name, t.tool_id"""
    ).fetchall()


def get_latest_approved_version(
    conn: sqlite3.Connection, tool_id: UUID | str
) -> sqlite3.Row | None:
    """Return the newest version with matching approval and passing evidence."""
    
    return conn.execute(
        """SELECT v.*, t.name
           FROM tool_versions AS v JOIN tools AS t ON t.tool_id = v.tool_id
           JOIN approvals AS a ON a.tool_id = v.tool_id
               AND a.version = v.version AND a.artifact_hash = v.tool_hash
           JOIN validation_reports AS r ON r.report_id = a.report_id
               AND r.tool_id = v.tool_id AND r.version = v.version
               AND r.artifact_hash = v.tool_hash
           WHERE v.tool_id = ? AND a.decision = 'APPROVE'
             AND r.verdict = 'PASS'
             AND v.status NOT IN ('REVOKED', 'DEPRECATED')
           ORDER BY v.version DESC LIMIT 1""",
        (_text(tool_id),),
    ).fetchone()


def list_versions(conn: sqlite3.Connection, tool_id: UUID | str) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM tool_versions WHERE tool_id = ? ORDER BY version",
        (_text(tool_id),),
    ).fetchall()


def list_active_versions(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """Discover only ACTIVE versions with a recorded, resolved environment."""
    return conn.execute(
        """SELECT v.*, t.name
           FROM tool_versions AS v JOIN tools AS t ON t.tool_id = v.tool_id
           WHERE v.status = 'ACTIVE'
             AND v.runtime_version IS NOT NULL
             AND v.resolved_dependencies IS NOT NULL
             AND v.environment_id IS NOT NULL
           ORDER BY t.name, v.version DESC"""
    ).fetchall()


def list_approved_versions(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """Return the newest approved version of each tool for ordinary reuse."""
    return conn.execute(
        """WITH ranked AS (
               SELECT v.tool_id, v.version,
                      ROW_NUMBER() OVER (
                          PARTITION BY v.tool_id ORDER BY v.version DESC
                      ) AS rank
               FROM tool_versions AS v
               JOIN approvals AS a ON a.tool_id = v.tool_id
                   AND a.version = v.version AND a.artifact_hash = v.tool_hash
               JOIN validation_reports AS r ON r.report_id = a.report_id
                   AND r.tool_id = v.tool_id AND r.version = v.version
                   AND r.artifact_hash = v.tool_hash
               WHERE a.decision = 'APPROVE' AND r.verdict = 'PASS'
                 AND v.status NOT IN ('REVOKED', 'DEPRECATED')
           )
           SELECT v.*, t.name FROM ranked
           JOIN tool_versions AS v
             ON v.tool_id = ranked.tool_id AND v.version = ranked.version
           JOIN tools AS t ON t.tool_id = v.tool_id
           WHERE ranked.rank = 1 ORDER BY t.name, v.tool_id"""
    ).fetchall()


def set_status(
    conn: sqlite3.Connection,
    tool_id: UUID | str,
    version: int,
    expected_status: str,
    new_status: str,
) -> bool:
    """Compare-and-set"""
    cursor = conn.execute(
        """UPDATE tool_versions SET status = ?
           WHERE tool_id = ? AND version = ? AND status = ?""",
        (new_status, _text(tool_id), version, expected_status),
    )
    return cursor.rowcount == 1


def set_resolution(
    conn: sqlite3.Connection,
    tool_id: UUID | str,
    version: int,
    tool_hash: str,
    resolved_dependencies: list[dict[str, Any]],
    environment_id: str,
) -> bool:
    """System-only write, once, before a version becomes VALIDATED."""
    cursor = conn.execute(
        """UPDATE tool_versions
           SET resolved_dependencies = ?, environment_id = ?
           WHERE tool_id = ? AND version = ? AND tool_hash = ?
             AND resolved_dependencies IS NULL
             AND status IN ('CANDIDATE', 'QUARANTINED', 'TESTING')""",
        (
            _json(resolved_dependencies),
            environment_id,
            _text(tool_id),
            version,
            tool_hash,
        ),
    )
    return cursor.rowcount == 1


def insert_validation_report(
    conn: sqlite3.Connection, entry: ValidationReportRecord
) -> None:
    """Persist evidence for one exact tool version and artifact hash."""
    validate_report(entry)
    record = entry.model_dump(mode="json")
    cursor = conn.execute(
        """INSERT INTO validation_reports (
            report_id, tool_id, version, artifact_hash, environment_id,
            resolved_dependencies, static_findings, test_suite_id, cases,
            outcomes, policy_version, verdict, created_at
        ) SELECT ?, v.tool_id, v.version, v.tool_hash, v.environment_id,
                 v.resolved_dependencies, ?, ?, ?, ?, ?, ?, ?
          FROM tool_versions AS v
          WHERE v.tool_id = ? AND v.version = ? AND v.tool_hash = ?""",
        (
            _text(record["report_id"]),
            _json(record["static_findings"]),
            record["test_suite_id"],
            _json(record["cases"]),
            _json(record["outcomes"]),
            record["policy_version"],
            record["verdict"],
            _text(record["created_at"]),
            _text(record["tool_id"]),
            record["version"],
            record["artifact_hash"],
        ),
    )
    if cursor.rowcount != 1:
        raise ValueError("tool version or artifact hash does not match report")


def get_validation_report(
    conn: sqlite3.Connection, report_id: UUID | str
) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM validation_reports WHERE report_id = ?",
        (_text(report_id),),
    ).fetchone()


def attach_validation_report(
    conn: sqlite3.Connection, tool_id: UUID | str, version: int, report_id: UUID | str
) -> bool:
    cursor = conn.execute(
        """UPDATE tool_versions SET validation_report_id = ?
           WHERE tool_id = ? AND version = ? AND validation_report_id IS NULL
             AND EXISTS (SELECT 1 FROM validation_reports AS r
                         WHERE r.report_id = ? AND r.tool_id = tool_versions.tool_id
                           AND r.version = tool_versions.version
                           AND r.artifact_hash = tool_versions.tool_hash)""",
        (_text(report_id), _text(tool_id), version, _text(report_id)),
    )
    return cursor.rowcount == 1


def insert_approval(conn: sqlite3.Connection, entry: ApprovalRecord) -> None:
    """Record a human decision for a matching version/report, not a status change."""
    record = entry.model_dump(mode="json")
    cursor = conn.execute(
        """INSERT INTO approvals (
            approval_id, tool_id, version, artifact_hash, report_id,
            reviewer, decision, created_at
        ) SELECT ?, r.tool_id, r.version, r.artifact_hash, r.report_id, ?, ?, ?
          FROM validation_reports AS r
          WHERE r.report_id = ? AND r.tool_id = ? AND r.version = ?
            AND r.artifact_hash = ?""",
        (
            _text(record["approval_id"]),
            record["reviewer"],
            record["decision"],
            _text(record["timestamp"]),
            _text(record["report_id"]),
            _text(record["tool_id"]),
            record["version"],
            record["artifact_hash"],
        ),
    )
    if cursor.rowcount != 1:
        raise ValueError("approval does not match a validation report")


def get_approval(
    conn: sqlite3.Connection, approval_id: UUID | str
) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM approvals WHERE approval_id = ?",
        (_text(approval_id),),
    ).fetchone()


def attach_approval(
    conn: sqlite3.Connection, tool_id: UUID | str, version: int, approval_id: UUID | str
) -> bool:
    cursor = conn.execute(
        """UPDATE tool_versions SET approval_id = ?
           WHERE tool_id = ? AND version = ? AND approval_id IS NULL
             AND EXISTS (SELECT 1 FROM approvals AS a
                         WHERE a.approval_id = ? AND a.tool_id = tool_versions.tool_id
                           AND a.version = tool_versions.version
                           AND a.artifact_hash = tool_versions.tool_hash
                           AND a.report_id = tool_versions.validation_report_id)""",
        (_text(approval_id), _text(tool_id), version, _text(approval_id)),
    )
    return cursor.rowcount == 1


def insert_execution_request(
    conn: sqlite3.Connection, entry: ExecutionRequestRecord
) -> None:
    """Persist an execution request without duplicating the tool source."""
    record = entry.model_dump(mode="json")
    cursor = conn.execute(
        """INSERT INTO execution_requests (
            execution_id, tool_id, version, artifact_hash, environment_id,
            input_data, purpose, policy_version, created_at
        ) SELECT ?, v.tool_id, v.version, v.tool_hash, ?, ?, ?, ?, ?
          FROM tool_versions AS v
          WHERE v.tool_id = ? AND v.version = ? AND v.tool_hash = ?""",
        (
            _text(record["execution_id"]),
            record.get("environment_id"),
            _json(record["input_data"]),
            record["purpose"],
            record["policy_version"],
            _text(record["created_at"]),
            _text(record["tool_id"]),
            record["version"],
            record["artifact_hash"],
        ),
    )
    if cursor.rowcount != 1:
        raise ValueError("tool version or artifact hash does not match request")


def insert_execution_result(
    conn: sqlite3.Connection, entry: ExecutionResultRecord
) -> None:
    """Persist one bounded result for an existing request."""
    if len(entry.bounded_logs.encode("utf-8")) > 65_536:
        raise ValueError("bounded_logs exceeds 65536 UTF-8 bytes")
    record = entry.model_dump(mode="json")
    conn.execute(
        """INSERT INTO execution_results (
            execution_id, status, output, exit_code, preparation_ms, duration_ms,
            timeout, oom, bounded_logs, error_type, error_category, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            _text(record["execution_id"]),
            record["status"],
            _json(record["output"]) if record.get("output") is not None else None,
            record.get("exit_code"),
            record.get("preparation_ms"),
            record["duration_ms"],
            int(record["timeout"]),
            int(record["oom"]),
            record.get("bounded_logs", ""),
            record.get("error_type"),
            record.get("error_category"),
            _text(record["created_at"]),
        ),
    )


def insert_episode(conn: sqlite3.Connection, entry: EpisodeRecord) -> None:
    """Write one compact outcome for later retrieval/benchmarking."""
    record = entry.model_dump(mode="json")
    conn.execute(
        """INSERT INTO episodes (
            run_id, task_summary, tool_id, version, environment_id, outcome,
            duration_ms, tokens, error_category, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            _text(record["run_id"]),
            record["task_summary"],
            _text(record["tool_id"]) if record.get("tool_id") else None,
            record.get("version"),
            record.get("environment_id"),
            record["outcome"],
            record["duration_ms"],
            record["tokens"],
            record.get("error_category"),
            _text(record["created_at"]),
        ),
    )
