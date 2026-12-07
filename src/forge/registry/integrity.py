"""Canonical hashes for a proposed tool version."""

import hashlib
import json

from ..schemas.ToolProposal import ToolProposal
from ..schemas.ToolSpec import ToolSpec


def compute_hash(
    proposal: ToolProposal,
    *,
    policy_version: str,
    runner_version: str,
    runtime_version: str,
) -> tuple[str, str]:
    """Return source SHA-256 and artifact SHA-256 for one implementation."""
    code_hash = hashlib.sha256(proposal.source_code.encode("utf-8")).hexdigest()
    payload = proposal.model_dump(mode="json", include=set(ToolProposal.model_fields))
    payload.pop("source_code")
    payload.update(
        source_sha256=code_hash,
        policy_version=policy_version,
        runner_version=runner_version,
        runtime_version=runtime_version,
    )
    serialized = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )
    return code_hash, hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def verify_code_hash(tool: ToolSpec) -> bool:
    code_hash, tool_hash = compute_hash(
        tool,
        policy_version=tool.policy_version,
        runner_version=tool.runner_version,
        runtime_version=tool.runtime_version,
    )
    return code_hash == tool.code_hash and tool_hash == tool.tool_hash
