"""Provider independent checks for the execution supervisor."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from threading import Event, Lock
from types import SimpleNamespace
from uuid import uuid4

from forge.schemas import ExecutionResult
from forge.services.execution_service import ExecutionSupervisor


class RequestStub:
    def __init__(self):
        self.execution_id = uuid4()
        self.tool = SimpleNamespace(tool_id=uuid4(), version=1, environment_id=None)
        self.artifact_hash = "a" * 64
        self.input_data = {}
        self.purpose = "TEST"
        self.policy_version = "test-v1"

    def model_copy(self, *, deep=False):
        return self


class DatabaseStub:
    @contextmanager
    def transaction(self):
        yield None


def test_supervisor_limits_concurrent_provider_calls(monkeypatch):
    entered = 0
    peak = 0
    lock = Lock()
    first_batch_ready = Event()
    release = Event()
    recorded_requests = []
    recorded_results = []

    def execute(_request):
        nonlocal entered, peak
        with lock:
            entered += 1
            peak = max(peak, entered)
            if entered == 3:
                first_batch_ready.set()
        assert release.wait(5), "provider calls were never released"
        with lock:
            entered -= 1
        return ExecutionResult(status="SUCCESS", output={}, duration_ms=1)

    config = SimpleNamespace(
        max_concurrent_executions=3,
        max_output_bytes=1024,
        execution_timeout=5,
        sandbox_timeout=10,
    )
    supervisor = ExecutionSupervisor(
        SimpleNamespace(execute=execute), config, DatabaseStub(), policy_version="test-v1"
    )
    monkeypatch.setattr(supervisor, "validate_request", lambda request: None)
    monkeypatch.setattr(supervisor, "check_authorization", lambda request: None)
    monkeypatch.setattr(
        "forge.services.execution_service.repository.insert_execution_request",
        lambda connection, record: recorded_requests.append(record),
    )
    monkeypatch.setattr(
        "forge.services.execution_service.repository.insert_execution_result",
        lambda connection, record: recorded_results.append(record),
    )

    with ThreadPoolExecutor(max_workers=7) as pool:
        futures = [pool.submit(supervisor.execute, RequestStub()) for _ in range(7)]
        try:
            assert first_batch_ready.wait(5), "three provider calls did not start"
            with lock:
                assert peak == 3
        finally:
            release.set()
        assert all(future.result().status == "SUCCESS" for future in futures)

    assert peak == 3
    assert len(recorded_requests) == len(recorded_results) == 7
