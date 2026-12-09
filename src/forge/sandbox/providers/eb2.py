"""E2B implementation of Forge's sandbox provider contract."""

import json
import shlex
import time
from pathlib import Path
from threading import Event, Lock

from e2b import (
    ALL_TRAFFIC,
    CommandExitException,
    CommandResult,
    Sandbox,
    TimeoutException,
)

from ...schemas.ExecutionRequest import ExecutionRequest
from ...schemas.ExecutionResult import ExecutionResult
from ..config import SandboxConfig
from ..provider import SandboxProvider

_SANDBOX_DIR = "/home/user/files"
_RESULT_PATH = f"{_SANDBOX_DIR}/result.json"
_PACKAGE_HOSTS = ["pypi.org", "files.pythonhosted.org"]


class E2BProvider(SandboxProvider):
    def __init__(self, config: SandboxConfig):
        self.config = config
        self.runner_path = Path(__file__).resolve().parents[1] / "runner.py"
        self._sandbox = None
        self._state_lock = Lock()
        self._kill_lock = Lock()
        self._cancel_requested = Event()
        self._active = False
        self._command_finished = False
        self._result_ready = False
        self._sandbox_closed = False

    def _create_sandbox(self, request: ExecutionRequest) -> Sandbox:
        network = {
            "allow_out": _PACKAGE_HOSTS if request.tool.dependencies else [],
            "deny_out": [ALL_TRAFFIC],
            "allow_public_traffic": False,
        }
        return Sandbox.create(
            timeout=self.config.sandbox_timeout,
            network=network,
            lifecycle={
                "on_timeout": "kill" # Default value, but remains specified here
            }
        )

    def _disable_network(self) -> None:
        """Require confirmed deny-all egress before uploading tool code."""
        self._sandbox.update_network(
            {"allow_out": [], "deny_out": [ALL_TRAFFIC], "allow_internet_access": False}
        )
        info = self._sandbox.get_info()
        network = info.network
        if (
            network is None
            or info.allow_internet_access is True
            or network.get("allow_out")
            or ALL_TRAFFIC not in network.get("deny_out", [])
        ):
            raise RuntimeError("sandbox outbound network is not confirmed disabled")

    def _prepare_environment(self, request: ExecutionRequest) -> None:
        packages = [
            shlex.quote(f"{dep.name}=={dep.version}")
            for dep in request.tool.dependencies
        ]
        if packages:
            command = (
                "python -m pip --isolated install --index-url https://pypi.org/simple "
                "--no-input --disable-pip-version-check --only-binary=:all: "
                f"-- {' '.join(packages)}"
            )
            try:
                self._sandbox.commands.run(
                    command,
                    timeout=self.config.sandbox_timeout - self.config.execution_timeout,
                    retain_output=False,
                )
            except CommandExitException as exc:
                raise RuntimeError("authorized dependency installation failed") from exc

        self._disable_network()
        self._sandbox.files.write(f"{_SANDBOX_DIR}/tool.py", request.tool.source_code)
        self._sandbox.files.write(
            f"{_SANDBOX_DIR}/request.json", json.dumps(request.input_data)
        )
        self._sandbox.files.write(
            f"{_SANDBOX_DIR}/runner.py",
            self.runner_path.read_text(encoding="utf-8"),
        )

    def _run_tool(self) -> tuple[CommandResult, str]:
        """Stream logs into a fixed byte budget instead of retaining SDK output."""
        log_limit = min(self.config.max_output_bytes, 8192)
        collected = bytearray()

        def append(label: str, chunk: str) -> None:
            remaining = log_limit - len(collected)
            if remaining > 0:
                collected.extend(f"{label}: {chunk}".encode()[:remaining])

        try:
            command_result = self._sandbox.commands.run(
                "python runner.py",
                cwd=_SANDBOX_DIR,
                timeout=self.config.execution_timeout,
                retain_output=False,
                on_stdout=lambda chunk: append("STDOUT", chunk),
                on_stderr=lambda chunk: append("STDERR", chunk),
            )
        except CommandExitException as exc:
            command_result = exc
        return command_result, collected.decode("utf-8", errors="ignore")

    def _read_result(self) -> dict:
        """Stop reading before an untrusted result exhausts host memory."""
        limit = self.config.max_output_bytes + 1024
        content = bytearray()
        with self._sandbox.files.read(
            _RESULT_PATH,
            format="stream",
            request_timeout=self.config.sandbox_timeout,
        ) as stream:
            for chunk in stream:
                if len(content) + len(chunk) > limit:
                    raise ValueError("result file exceeds the configured byte limit")
                content.extend(chunk)
        parsed = json.loads(content.decode("utf-8"))
        if not isinstance(parsed, dict):
            raise TypeError("result must be a JSON object")
        return parsed

    def _collect_result(
        self,
        command_result: CommandResult,
        duration_ms: int,
        logs: str,
    ) -> ExecutionResult:
        try:
            envelope = self._read_result()
        except (UnicodeError, ValueError, TypeError) as exc:
            return ExecutionResult(
                status="INVALID_OUTPUT",
                exit_code=command_result.exit_code,
                duration_ms=duration_ms,
                bounded_logs=logs,
                error_type=type(exc).__name__,
            )

        status = envelope.get("status")
        output = envelope.get("output")
        error_type = envelope.get("error_type")
        if duration_ms > self.config.execution_timeout * 1000:
            status = "TIMEOUT"
        elif command_result.exit_code != 0:
            status = "RUNTIME_ERROR"
        elif command_result.error is not None:
            status = "INFRA_ERROR"
        elif status not in ("SUCCESS", "RUNTIME_ERROR", "INVALID_OUTPUT") or (
            status == "SUCCESS" and not isinstance(output, dict)
        ):
            status = "INVALID_OUTPUT"

        return ExecutionResult(
            status=status,
            output=output if status == "SUCCESS" else None,
            exit_code=command_result.exit_code,
            duration_ms=duration_ms,
            timeout=status == "TIMEOUT",
            bounded_logs=logs,
            error_type=error_type if isinstance(error_type, str) else None,
        )

    def execute(self, request: ExecutionRequest) -> ExecutionResult:
        with self._state_lock:
            if self._active:
                raise RuntimeError("E2BProvider handles one execution at a time")
            self._active = True
            self._command_finished = False
            self._result_ready = False
            self._sandbox = None
            self._sandbox_closed = False
            self._cancel_requested.clear()

        started = time.monotonic()
        sandbox = None
        try:
            sandbox = self._create_sandbox(request)
            with self._state_lock:
                self._sandbox = sandbox
            
            if self._cancel_requested.is_set():
                return self._finalize_result(self._cancelled_result(started), started)
            
            self._prepare_environment(request)
            if self._cancel_requested.is_set():
                return self._finalize_result(self._cancelled_result(started), started)
            
            try:
                command_result, logs = self._run_tool()
            except TimeoutException:
                if self._cancel_requested.is_set():
                    return self._finalize_result(self._cancelled_result(started), started)
                
                return self._finalize_result(
                    ExecutionResult(
                        status="TIMEOUT",
                        duration_ms=int((time.monotonic() - started) * 1000),
                        timeout=True,
                        error_type="TimeoutException",
                    ),
                    started,
                )
            
            with self._state_lock:
                self._command_finished = True
                cancelled = self._cancel_requested.is_set()
            
            if cancelled:
                return self._finalize_result(self._cancelled_result(started), started)
            
            duration_ms = int((time.monotonic() - started) * 1000)
            result = self._collect_result(command_result, duration_ms, logs)
            return self._finalize_result(result, started)
        
        except Exception:
            if self._cancel_requested.is_set():
                return self._finalize_result(self._cancelled_result(started), started)
            raise
        
        finally:
            try:
                if sandbox is not None:
                    self._kill_sandbox(sandbox)
            
            finally:
                with self._state_lock:
                    self._sandbox = None
                    self._active = False

    def _cancelled_result(self, started: float) -> ExecutionResult:
        return ExecutionResult(
            status="CANCELLED",
            duration_ms=int((time.monotonic() - started) * 1000),
        )

    def _finalize_result(self, result: ExecutionResult, started: float) -> ExecutionResult:
        with self._state_lock:
            if self._cancel_requested.is_set():
                result = self._cancelled_result(started)
            self._result_ready = True
        return result

    def _kill_sandbox(self, sandbox: Sandbox) -> None:
        with self._kill_lock:
            with self._state_lock:
                if sandbox is not self._sandbox or self._sandbox_closed:
                    return
            sandbox.kill()
            with self._state_lock:
                self._sandbox_closed = True

    def cancel(self) -> bool:
        """Stop the active sandbox; execute() owns the final CANCELLED result."""
        with self._state_lock:
            if not self._active or self._command_finished or self._result_ready:
                return False
            self._cancel_requested.set()
            sandbox = self._sandbox
        if sandbox is not None:
            self._kill_sandbox(sandbox)
        return True
