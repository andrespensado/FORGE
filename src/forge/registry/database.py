"""
Conexión e inicialización SQLite.
"""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path


class Database:
    def __init__(self, path: Path) -> None:
        self.path = path

    def connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Entrega una conexión; confirma todo o revierte todo al salir."""
        connection = self.connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            yield connection
            connection.commit()
        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()

    def initialize(self) -> None:
        """Create registry tables and migrate columns in older databases.

        A migrated runtime_version stays NULL: an old version has no verified
        environment and must be revalidated before ordinary execution.
        """
        schema = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")
        connection = self.connect()
        try:
            table_exists = connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'tool_versions'"
            ).fetchone()
            if table_exists:
                columns = {
                    row["name"]
                    for row in connection.execute("PRAGMA table_info(tool_versions)")
                }
                connection.execute("BEGIN IMMEDIATE")
                if "source_sha256" in columns and "code_hash" not in columns:
                    connection.execute(
                        "ALTER TABLE tool_versions RENAME COLUMN source_sha256 TO code_hash"
                    )
                if "artifact_hash" in columns and "tool_hash" not in columns:
                    connection.execute(
                        "ALTER TABLE tool_versions RENAME COLUMN artifact_hash TO tool_hash"
                    )
                connection.execute("DROP INDEX IF EXISTS idx_tool_versions_artifact")
                connection.commit()
            connection.executescript(schema)
            existing = {
                row["name"] for row in connection.execute("PRAGMA table_info(tool_versions)")
            }
            additions = {
                "dependencies": "TEXT NOT NULL DEFAULT '[]'",
                "runtime_version": "TEXT",
                "environment_id": "TEXT",
            }
            connection.execute("BEGIN IMMEDIATE")
            result_columns = {
                row["name"]
                for row in connection.execute("PRAGMA table_info(execution_results)")
            }
            if "oom" in result_columns:
                connection.execute("ALTER TABLE execution_results DROP COLUMN oom")
            for name, column_type in additions.items():
                if name not in existing:
                    connection.execute(
                        f"ALTER TABLE tool_versions ADD COLUMN {name} {column_type}"
                    )
            if "resolved_dependencies" in existing:
                connection.execute(
                    "ALTER TABLE tool_versions DROP COLUMN resolved_dependencies"
                )
            report_columns = {
                row["name"]
                for row in connection.execute("PRAGMA table_info(validation_reports)")
            }
            if "dependencies" not in report_columns:
                connection.execute(
                    "ALTER TABLE validation_reports ADD COLUMN dependencies TEXT NOT NULL DEFAULT '[]'"
                )
                connection.execute(
                    """UPDATE validation_reports
                       SET dependencies = COALESCE((
                           SELECT dependencies FROM tool_versions AS v
                           WHERE v.tool_id = validation_reports.tool_id
                             AND v.version = validation_reports.version
                       ), '[]')"""
                )
            if "resolved_dependencies" in report_columns:
                connection.execute(
                    "ALTER TABLE validation_reports DROP COLUMN resolved_dependencies"
                )
            legacy_executions = connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'executions'"
            ).fetchone()
            if legacy_executions:
                # The old table never stored input_data; retain NULL for migrated rows.
                connection.execute(
                    """INSERT INTO execution_requests (
                        execution_id, tool_id, version, artifact_hash, environment_id,
                        input_data, purpose, policy_version, created_at
                    ) SELECT execution_id, tool_id, version, artifact_hash,
                             environment_id, NULL, purpose, policy_version, created_at
                      FROM executions"""
                )
                connection.execute(
                    """INSERT INTO execution_results (
                        execution_id, status, output, exit_code, preparation_ms,
                        duration_ms, timeout, bounded_logs, error_type,
                        error_category, created_at
                    ) SELECT execution_id, status, output, exit_code,
                             preparation_ms, duration_ms, timeout,
                             bounded_logs, error_type, error_category, created_at
                      FROM executions"""
                )
                connection.execute("DROP TABLE executions")
            connection.commit()
        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()
