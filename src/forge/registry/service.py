"""
Reglas de negocio
"""

import json
import copy
import sqlite3
from datetime import UTC, datetime
from uuid import UUID, uuid4

from ..schemas import Approval, ToolProposal, ToolSpec, ToolStatus
from ..schemas.RegistryRecords import ApprovalRecord
from ..validation import validate_tool_proposal
from . import repository
from .integrity import compute_hash
from .integrity import verify_code_hash
from .repository import get_tool, get_version, list_versions, insert_tool, insert_version, get_latest_version


def register_tool(
    conn: sqlite3.Connection,
    proposal: ToolProposal,
    *,
    policy_version: str,
    runner_version: str,
    runtime_version: str,
) -> ToolSpec:
    validate_tool_proposal(proposal)
    tool_id = uuid4()
    created_at = datetime.now(UTC)
    code_hash, tool_hash = compute_hash(
        proposal,
        policy_version=policy_version,
        runner_version=runner_version,
        runtime_version=runtime_version,
    )
    tool = ToolSpec(
        **proposal.model_dump(),
        tool_id=tool_id,
        version=1,
        code_hash=code_hash,
        tool_hash=tool_hash,
        status=ToolStatus.CANDIDATE,
        created_at=created_at,
        policy_version=policy_version,
        runner_version=runner_version,
        runtime_version=runtime_version,
    )
    insert_tool(conn, tool)
    insert_version(conn, tool)
    return tool


def register_version(
    conn: sqlite3.Connection, tool: ToolSpec, proposal: ToolProposal
) -> ToolSpec:

    new_tool = copy.copy(tool)
    proposal.name = tool.name   # Just in case the proposal's name differs from the tool's

    for atributo in vars(proposal):
        setattr(new_tool, atributo, getattr(proposal, atributo))
    
    new_tool.code_hash, new_tool.tool_hash = compute_hash(
            proposal,
            policy_version=tool.policy_version,
            runner_version=tool.runner_version,
            runtime_version=tool.runtime_version,
    )

    new_tool.status = ToolStatus.CANDIDATE
    new_tool.version = get_latest_tool_version(conn, new_tool.tool_id).version + 1
    new_tool.created_at = datetime.now(UTC)
    new_tool.parent_version = tool.version
    new_tool.validation_report_id = None
    new_tool.approval_id = None
    new_tool.resolved_dependencies = None
    new_tool.environment_id = None

    insert_version(conn, new_tool)
    return new_tool

def get_tool_version(conn: sqlite3.Connection, tool_id, version) -> ToolSpec:
    row = get_version(conn, tool_id, version)
    if row is None:
        raise LookupError(f"Tool {tool_id}, versión {version}, no encontrada")

    data = dict(row)

    for field in ("tags", "input_schema", "output_schema",
                  "dependencies", "resolved_dependencies"):
        if data[field] is not None:
            data[field] = json.loads(data[field])

    return ToolSpec.model_validate(data)

def get_latest_tool_version(conn: sqlite3.Connection, tool_id) -> ToolSpec:
    row = get_latest_version(conn, tool_id)
    if row is None:
        data = dict(get_tool(conn, tool_id))
        return ToolSpec.model_validate(data)

    data = dict(row)

    for field in ("tags", "input_schema", "output_schema",
                  "dependencies", "resolved_dependencies"):
        if data[field] is not None:
            data[field] = json.loads(data[field])

    return ToolSpec.model_validate(data)

def list_tool_versions(conn: sqlite3.Connection, tool_id, active = False) -> list[ToolSpec]:
    rows = list_versions(conn, tool_id)

    if rows is None:
        data = dict(get_tool(conn, tool_id))
        return ToolSpec.model_validate(data)

    versions = []

    for row in rows:
        data = dict(row)

        for field in ("tags", "input_schema", "output_schema",
                        "dependencies", "resolved_dependencies"):
            if data[field] is not None:
                data[field] = json.loads(data[field])

        versions.append(ToolSpec.model_validate(data))

    return versions

def _tool_spec_from_row(row: sqlite3.Row) -> ToolSpec:
    """Convert rows used by the new listing operations."""
    data = dict(row)
    for field in ("tags", "input_schema", "output_schema", "dependencies", "resolved_dependencies"):
        if data[field] is not None:
            data[field] = json.loads(data[field])
    return ToolSpec.model_validate(data)

def list_tools(conn: sqlite3.Connection) -> list[ToolSpec]:
    """List the newest version of each tool, including unapproved versions."""
    return [_tool_spec_from_row(row) for row in repository.list_latest_versions(conn)]

def get_active_tools(conn: sqlite3.Connection) -> list[ToolSpec]:
    """List each tool's newest version with matching approval and report."""
    return [_tool_spec_from_row(row) for row in repository.list_approved_versions(conn)]

def update_status(
    conn: sqlite3.Connection,
    tool_id: UUID | str,
    version: int,
    target_status: ToolStatus,
) -> ToolSpec:
    current = get_tool_version(conn, tool_id, version)
    target = ToolStatus(target_status)
    if not repository.set_status(conn, tool_id, version, current.status.value, target.value):
        raise RuntimeError("tool version status changed before update")
    return get_tool_version(conn, tool_id, version)


def verify_integrity(conn: sqlite3.Connection, tool_id: UUID | str, version: int) -> bool:
    try:
        tool = get_tool_version(conn, tool_id, version)
    except (LookupError, ValueError):
        return False
    return verify_code_hash(tool)


def is_executable(conn: sqlite3.Connection, tool_id: UUID | str, version: int) -> bool:
    row = repository.get_version(conn, tool_id, version)
    if row is None or row["status"] in ("REVOKED", "DEPRECATED"):
        return False
    if not verify_integrity(conn, tool_id, version):
        return False
    if row["approval_id"] is None or row["validation_report_id"] is None:
        return False

    approval = repository.get_approval(conn, row["approval_id"])
    report = repository.get_validation_report(conn, row["validation_report_id"])
    return bool(
        approval is not None
        and report is not None
        and approval["decision"] == "APPROVE"
        and approval["tool_id"] == row["tool_id"]
        and approval["version"] == row["version"]
        and approval["artifact_hash"] == row["tool_hash"]
        and approval["report_id"] == report["report_id"]
        and report["verdict"] == "PASS"
        and report["tool_id"] == row["tool_id"]
        and report["version"] == row["version"]
        and report["artifact_hash"] == row["tool_hash"]
    )

def get_latest_approved_version(
    conn: sqlite3.Connection, tool_id: UUID | str
) -> ToolSpec | None:
    row = repository.get_latest_approved_version(conn, tool_id)
    return _tool_spec_from_row(row) if row is not None else None

def get_approval(
    conn: sqlite3.Connection, approval_id: UUID | str
) -> ApprovalRecord | None:
    row = repository.get_approval(conn, approval_id)
    if row is None:
        return None
    data = dict(row)
    data["timestamp"] = data.pop("created_at")
    return ApprovalRecord.model_validate(data)
