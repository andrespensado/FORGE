"""Local checks for the E2B adapter without creating remote sandboxes."""

import json
from contextlib import nullcontext
from threading import Event, Thread
from types import SimpleNamespace

import pytest
from e2b import CommandResult

from forge.sandbox import runner
from forge.sandbox.providers.eb2 import E2BProvider
from forge.schemas import ExecutionResult


def config():
    return SimpleNamespace(
        execution_timeout=5,
        sandbox_timeout=20,
        max_output_bytes=1024,
        max_input_bytes=4096,
    )


def command_result(exit_code=0, error=None):
    return CommandResult(stdout=None, stderr=None, exit_code=exit_code, error=error)


def test_runner_emits_consistent_envelopes(monkeypatch):
    written = []
    monkeypatch.setattr(runner, "load_request", lambda: {"amounts": [1, 2]})
    monkeypatch.setattr(
        runner, "load_tool", lambda: lambda payload: {"sum": sum(payload["amounts"])}
    )
    monkeypatch.setattr(runner, "write_result", written.append)
    runner.main()
    assert written[-1] == {
        "status": "SUCCESS",
        "output": {"sum": 3},
        "error_type": None,
    }

    monkeypatch.setattr(runner, "load_tool", lambda: lambda payload: object())
    runner.main()
    assert written[-1]["status"] == "INVALID_OUTPUT"

    def failed(payload):
        raise ValueError("bad input")

    monkeypatch.setattr(runner, "load_tool", lambda: failed)
    runner.main()
    assert written[-1] == {
        "status": "RUNTIME_ERROR",
        "output": None,
        "error_type": "ValueError",
    }


def test_provider_reads_bounded_structured_result():
    provider = E2BProvider(config())
    envelope = json.dumps({"status": "SUCCESS", "output": {"sum": 3}}).encode()
    sandbox = SimpleNamespace(
        files=SimpleNamespace(
            read=lambda *args, **kwargs: nullcontext(iter([envelope]))
        )
    )
    provider._sandbox = sandbox
    result = provider._collect_result(command_result(), 12, "")
    assert result.status == "SUCCESS"
    assert result.output == {"sum": 3}

    oversized = b"x" * (config().max_output_bytes + 1025)
    sandbox.files.read = lambda *args, **kwargs: nullcontext(iter([oversized]))
    result = provider._collect_result(command_result(), 12, "")
    assert result.status == "INVALID_OUTPUT"


def test_provider_writes_files_at_runner_paths():
    provider = E2BProvider(config())
    written = {}
    network_updates = []
    sandbox = SimpleNamespace(
        files=SimpleNamespace(
            write=lambda path, content: written.setdefault(path, content)
        ),
        commands=SimpleNamespace(
            run=lambda *args, **kwargs: pytest.fail("unexpected install")
        ),
        update_network=network_updates.append,
        get_info=lambda: SimpleNamespace(
            network={"allow_out": [], "deny_out": ["0.0.0.0/0"]},
            allow_internet_access=False,
        ),
    )
    request = SimpleNamespace(
        tool=SimpleNamespace(
            dependencies=[], source_code="def run(payload): return payload"
        ),
        input_data={"value": 3},
    )
    provider._sandbox = sandbox
    provider._prepare_environment(request)
    assert network_updates == [
        {"allow_out": [], "deny_out": ["0.0.0.0/0"], "allow_internet_access": False}
    ]
    assert set(written) == {
        "/home/user/files/tool.py",
        "/home/user/files/request.json",
        "/home/user/files/runner.py",
    }
    assert json.loads(written["/home/user/files/request.json"]) == {"value": 3}


def test_provider_opens_only_package_hosts_during_preparation(monkeypatch):
    provider = E2BProvider(config())
    monkeypatch.setattr(
        "forge.sandbox.providers.eb2.Sandbox.create", lambda **kwargs: kwargs
    )
    request = SimpleNamespace(
        tool=SimpleNamespace(dependencies=[SimpleNamespace(name="pandas", version="2.2.3")])
    )
    created = provider._create_sandbox(request)
    assert created["network"] == {
        "allow_out": ["pypi.org", "files.pythonhosted.org"],
        "deny_out": ["0.0.0.0/0"],
        "allow_public_traffic": False,
    }
    request.tool.dependencies = []
    assert provider._create_sandbox(request)["network"]["allow_out"] == []


def test_install_closes_network_before_uploading_code():
    provider = E2BProvider(config())
    events = []

    def run(command, **kwargs):
        events.append(("install", command))
        return command_result()

    sandbox = SimpleNamespace(
        commands=SimpleNamespace(run=run),
        update_network=lambda policy: events.append(("disable", policy)),
        get_info=lambda: SimpleNamespace(
            network={"allow_out": [], "deny_out": ["0.0.0.0/0"]},
            allow_internet_access=False,
        ),
        files=SimpleNamespace(
            write=lambda path, content: events.append(("upload", path))
        ),
    )
    request = SimpleNamespace(
        tool=SimpleNamespace(
            dependencies=[SimpleNamespace(name="pandas", version="2.2.3")],
            source_code="def run(payload): return payload",
        ),
        input_data={},
    )
    provider._sandbox = sandbox
    provider._prepare_environment(request)
    assert [event[0] for event in events] == [
        "install", "disable", "upload", "upload", "upload"
    ]
    assert "--isolated install --index-url https://pypi.org/simple" in events[0][1]
    assert "pandas==2.2.3" in events[0][1]


def test_preparation_fails_closed_if_network_change_is_unconfirmed():
    provider = E2BProvider(config())
    written = []
    sandbox = SimpleNamespace(
        update_network=lambda policy: None,
        get_info=lambda: SimpleNamespace(
            network={"allow_out": ["pypi.org"], "deny_out": ["0.0.0.0/0"]},
            allow_internet_access=True,
        ),
        files=SimpleNamespace(write=lambda *args: written.append(args)),
    )
    request = SimpleNamespace(
        tool=SimpleNamespace(dependencies=[], source_code="def run(payload): return {}"),
        input_data={},
    )
    with pytest.raises(RuntimeError, match="not confirmed disabled"):
        provider._sandbox = sandbox
        provider._prepare_environment(request)
    assert written == []


def test_provider_streams_logs_with_a_byte_limit():
    provider = E2BProvider(config())

    def run(*args, **kwargs):
        assert kwargs["retain_output"] is False
        kwargs["on_stdout"]("é" * 2000)
        return command_result()

    sandbox = SimpleNamespace(commands=SimpleNamespace(run=run))
    provider._sandbox = sandbox
    result, logs = provider._run_tool()
    assert result.exit_code == 0
    assert len(logs.encode("utf-8")) <= config().max_output_bytes


def test_provider_kills_sandbox_after_preparation_error(monkeypatch):
    provider = E2BProvider(config())
    killed = []
    sandbox = SimpleNamespace(kill=lambda: killed.append(True))
    monkeypatch.setattr(provider, "_create_sandbox", lambda request: sandbox)

    def fail(*args):
        raise RuntimeError("install failed")

    monkeypatch.setattr(provider, "_prepare_environment", fail)
    with pytest.raises(RuntimeError, match="install failed"):
        provider.execute(object())
    assert killed == [True]


@pytest.mark.parametrize("raises", [True, False])
def test_cancel_stops_active_sandbox_and_execute_returns_cancelled(monkeypatch, raises):
    provider = E2BProvider(config())
    running = Event()
    killed = Event()
    kill_calls = []

    def kill():
        kill_calls.append(True)
        killed.set()
        return True

    monkeypatch.setattr(provider, "_create_sandbox", lambda request: SimpleNamespace(kill=kill))
    monkeypatch.setattr(provider, "_prepare_environment", lambda request: None)

    def run_tool():
        running.set()
        assert killed.wait(2)
        if raises:
            raise RuntimeError("sandbox was closed during execution")
        return command_result(exit_code=137), ""

    monkeypatch.setattr(provider, "_run_tool", run_tool)
    results = []
    thread = Thread(target=lambda: results.append(provider.execute(object())))
    thread.start()
    try:
        assert running.wait(2)
        with pytest.raises(RuntimeError, match="one execution at a time"):
            provider.execute(object())
        assert provider.cancel() is True
    finally:
        killed.set()
        thread.join(2)

    assert not thread.is_alive()
    assert results[0].status == "CANCELLED"
    assert results[0].timeout is False
    assert kill_calls == [True]
    assert provider.cancel() is False


def test_cancel_during_creation_closes_sandbox_before_preparation(monkeypatch):
    provider = E2BProvider(config())
    creating = Event()
    release_creation = Event()
    killed = []
    prepared = []

    def create(request):
        creating.set()
        assert release_creation.wait(2)
        return SimpleNamespace(kill=lambda: killed.append(True))

    monkeypatch.setattr(provider, "_create_sandbox", create)
    monkeypatch.setattr(provider, "_prepare_environment", lambda request: prepared.append(True))
    results = []
    thread = Thread(target=lambda: results.append(provider.execute(object())))
    thread.start()
    try:
        assert creating.wait(2)
        assert provider.cancel() is True
    finally:
        release_creation.set()
        thread.join(2)

    assert not thread.is_alive()
    assert results[0].status == "CANCELLED"
    assert killed == [True]
    assert prepared == []


def test_cancel_after_result_is_ready_does_not_change_success(monkeypatch):
    provider = E2BProvider(config())
    closing = Event()
    release_close = Event()

    def kill():
        closing.set()
        assert release_close.wait(2)
        return True

    monkeypatch.setattr(provider, "_create_sandbox", lambda request: SimpleNamespace(kill=kill))
    monkeypatch.setattr(provider, "_prepare_environment", lambda request: None)
    monkeypatch.setattr(provider, "_run_tool", lambda: (command_result(), ""))
    monkeypatch.setattr(
        provider,
        "_collect_result",
        lambda command, duration, logs: ExecutionResult(
            status="SUCCESS", output={}, duration_ms=duration
        ),
    )
    results = []
    thread = Thread(target=lambda: results.append(provider.execute(object())))
    thread.start()
    try:
        assert closing.wait(2)
        assert provider.cancel() is False
    finally:
        release_close.set()
        thread.join(2)

    assert not thread.is_alive()
    assert results[0].status == "SUCCESS"


def test_cancel_after_command_finishes_does_not_interrupt_result_read(monkeypatch):
    provider = E2BProvider(config())
    reading = Event()
    release_read = Event()
    killed = []

    monkeypatch.setattr(
        provider, "_create_sandbox", lambda request: SimpleNamespace(kill=lambda: killed.append(True))
    )
    monkeypatch.setattr(provider, "_prepare_environment", lambda request: None)
    monkeypatch.setattr(provider, "_run_tool", lambda: (command_result(), ""))

    def collect(command, duration, logs):
        reading.set()
        assert release_read.wait(2)
        return ExecutionResult(status="SUCCESS", output={}, duration_ms=duration)

    monkeypatch.setattr(provider, "_collect_result", collect)
    results = []
    thread = Thread(target=lambda: results.append(provider.execute(object())))
    thread.start()
    try:
        assert reading.wait(2)
        assert provider.cancel() is False
    finally:
        release_read.set()
        thread.join(2)

    assert not thread.is_alive()
    assert results[0].status == "SUCCESS"
    assert killed == [True]
