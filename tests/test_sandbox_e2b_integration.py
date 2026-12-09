"""Opt-in integration checks that create real, short-lived E2B sandboxes."""

import os
import time
from datetime import UTC, datetime
from threading import Event, Thread
from uuid import uuid4

import pytest
from dotenv import load_dotenv

from forge.registry.integrity import compute_hash
from forge.sandbox.config import SandboxConfig
from forge.sandbox.providers.eb2 import E2BProvider
from forge.schemas import ExecutionRequest, ToolProposal, ToolSpec

load_dotenv()
pytestmark = pytest.mark.skipif(
    os.getenv("FORGE_RUN_E2B_TESTS") != "1" or not os.getenv("E2B_API_KEY"),
    reason="set FORGE_RUN_E2B_TESTS=1 and E2B_API_KEY to run remote integration tests",
)


def request(source_code: str, *, dependencies=None, input_data=None):
    proposal = ToolProposal(
        name="synthetic_probe",
        description="Execute a benign synthetic sandbox probe.",
        tags=[],
        input_schema={"type": "object"},
        output_schema={"type": "object"},
        source_code=source_code,
        dependencies=dependencies or [],
    )
    code_hash, tool_hash = compute_hash(
        proposal,
        policy_version="test-v1",
        runner_version="runner-v1",
        runtime_version="python-3.12",
    )
    tool = ToolSpec(
        **proposal.model_dump(),
        tool_id=uuid4(),
        version=1,
        code_hash=code_hash,
        tool_hash=tool_hash,
        status="CANDIDATE",
        created_at=datetime.now(UTC),
        policy_version="test-v1",
        runner_version="runner-v1",
        runtime_version="python-3.12",
    )
    return ExecutionRequest(
        execution_id=uuid4(),
        tool=tool,
        artifact_hash=tool_hash,
        input_data=input_data or {},
        purpose="TEST",
        policy_version="test-v1",
    )


@pytest.fixture
def provider(monkeypatch):
    instance = E2BProvider(SandboxConfig())
    original_create = instance._create_sandbox
    created = []

    def track_sandbox(execution):
        sandbox = original_create(execution)
        created.append(sandbox)
        return sandbox

    monkeypatch.setattr(instance, "_create_sandbox", track_sandbox)
    yield instance
    assert created, "the integration test must create at least one sandbox"
    assert all(not sandbox.is_running() for sandbox in created)


def test_real_success(provider):
    execution = request(
        'def run(payload):\n    return {"total": sum(payload["values"])}\n',
        input_data={"values": [1, 2, 3]},
    )
    result = provider.execute(execution)
    assert result.status == "SUCCESS"
    assert result.output == {"total": 6}


def test_real_runtime_error_and_invalid_output(provider):
    failed = provider.execute(request('def run(payload):\n    raise ValueError("bad input")\n'))
    assert failed.status == "RUNTIME_ERROR"
    assert failed.error_type == "ValueError"

    invalid = provider.execute(request("def run(payload):\n    return [1, 2]\n"))
    assert invalid.status == "INVALID_OUTPUT"


def test_real_installed_package_and_blocked_network(provider):
    execution = request(
        "import importlib.metadata\n"
        "import socket\n"
        "import ssl\n"
        "def run(payload):\n"
        "    try:\n"
        "        with socket.create_connection(('1.1.1.1', 443), timeout=2) as raw:\n"
        "            with ssl.create_default_context().wrap_socket(raw, server_hostname='one.one.one.one'):\n"
        "                blocked = False\n"
        "    except Exception:\n"
        "        blocked = True\n"
        "    return {'version': importlib.metadata.version('sampleproject'), "
        "'network_blocked': blocked}\n",
        dependencies=[{"name": "sampleproject", "version": "4.0.0"}],
    )
    result = provider.execute(execution)
    assert result.status == "SUCCESS", result.model_dump()
    assert result.output == {"version": "4.0.0", "network_blocked": True}


def test_real_timeout(provider):
    execution = request(
        "import time\ndef run(payload):\n    time.sleep(30)\n    return {}\n"
    )
    result = provider.execute(execution)
    assert result.status == "TIMEOUT"
    assert result.timeout is True


def test_real_missing_dependency_fails_before_tool_runs(provider):
    execution = request(
        'def run(payload):\n    return {"ran": True}\n',
        dependencies=[{"name": "sampleproject", "version": "9999.0.0"}],
    )
    with pytest.raises(RuntimeError, match="dependency installation failed"):
        provider.execute(execution)


def test_real_cancellation_closes_running_sandbox(provider, monkeypatch):
    execution = request(
        "import time\ndef run(payload):\n    time.sleep(30)\n    return {}\n"
    )
    entering_run = Event()
    original_run = provider._run_tool

    def track_run():
        entering_run.set()
        return original_run()

    monkeypatch.setattr(provider, "_run_tool", track_run)
    results = []
    errors = []

    def execute():
        try:
            results.append(provider.execute(execution))
        except Exception as exc:  # noqa: BLE001 - preserve worker failure for assertion
            errors.append(exc)

    thread = Thread(target=execute)
    thread.start()
    try:
        assert entering_run.wait(15)
        time.sleep(0.5)
        assert provider.cancel() is True
    finally:
        thread.join(20)

    assert not thread.is_alive()
    assert not errors, errors
    assert results[0].status == "CANCELLED"
    assert provider.cancel() is False
