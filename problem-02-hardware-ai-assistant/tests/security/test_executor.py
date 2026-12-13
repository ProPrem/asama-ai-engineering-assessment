from __future__ import annotations

import io
import signal
import subprocess
import threading
from pathlib import Path
from typing import Any

import pytest

from hardware_assistant.parsers.sources import SOURCE_DEFINITIONS
from hardware_assistant.schemas.common import HardwareError, HardwareErrorCategory
from hardware_assistant.security.executor import SecureCommandExecutor

CPU_SOURCE = next(
    source for source in SOURCE_DEFINITIONS if source.source_id == "cpu.lscpu"
)
RAM_SOURCE = next(
    source for source in SOURCE_DEFINITIONS if source.source_id == "ram.dmidecode"
)


class FixedResolver:
    def __init__(self, value: str | HardwareError = "/trusted/lscpu") -> None:
        self.value = value
        self.calls = 0

    def resolve(self, _source: Any) -> str | HardwareError:
        self.calls += 1
        return self.value


class FakeProcess:
    pid = 1234

    def __init__(
        self,
        *,
        stdout: bytes = b"cpu output",
        stderr: bytes = b"",
        returncode: int | None = 0,
    ) -> None:
        self.stdout = io.BytesIO(stdout)
        self.stderr = io.BytesIO(stderr)
        self.returncode = returncode
        self.wait_calls: list[float | None] = []

    def poll(self) -> int | None:
        return self.returncode

    def wait(self, timeout: float | None = None) -> int:
        self.wait_calls.append(timeout)
        if self.returncode is None:
            raise subprocess.TimeoutExpired("lscpu", timeout)
        return self.returncode

    def terminate(self) -> None:
        self.returncode = -signal.SIGTERM

    def kill(self) -> None:
        self.returncode = -signal.SIGKILL


def test_executor_uses_fixed_args_shell_false_and_secret_free_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("API_SECRET", "must-not-be-forwarded")
    process = FakeProcess()
    captured: dict[str, Any] = {}

    def factory(command: list[str], **kwargs: Any) -> FakeProcess:
        captured["command"] = command
        captured.update(kwargs)
        return process

    resolver = FixedResolver()
    executor = SecureCommandExecutor(
        resolver=resolver,  # type: ignore[arg-type]
        process_factory=factory,  # type: ignore[arg-type]
        platform_name="linux",
    )
    result = executor.execute(
        CPU_SOURCE,
        timeout_seconds=2,
        output_limit_bytes=128,
    )

    assert result.stdout == b"cpu output"
    assert captured["command"] == ["/trusted/lscpu", "--json"]
    assert captured["shell"] is False
    assert captured["stdin"] == subprocess.DEVNULL
    assert captured["cwd"] == "/"
    assert "LANG" in captured["env"]
    assert "PATH" in captured["env"]
    assert "API_SECRET" not in captured["env"]


def test_executor_enforces_one_combined_stdout_and_stderr_limit() -> None:
    process = FakeProcess(stdout=b"1234", stderr=b"5678")
    executor = SecureCommandExecutor(
        resolver=FixedResolver(),  # type: ignore[arg-type]
        process_factory=lambda *_args, **_kwargs: process,  # type: ignore[arg-type]
        platform_name="linux",
    )

    result = executor.execute(
        CPU_SOURCE,
        timeout_seconds=2,
        output_limit_bytes=6,
    )

    assert result.error is not None
    assert result.error.category == HardwareErrorCategory.OUTPUT_LIMIT_EXCEEDED


def test_output_limit_is_rechecked_after_process_exit_and_kills_process_group() -> None:
    output_read = threading.Event()

    class SignalingOutput(io.BytesIO):
        def read(self, size: int = -1) -> bytes:
            chunk = super().read(size)
            if chunk:
                output_read.set()
            return chunk

    class CompletedProcess(FakeProcess):
        def __init__(self) -> None:
            super().__init__(returncode=0)
            self.stdout = SignalingOutput(b"oversized output")

        def wait(self, timeout: float | None = None) -> int:
            self.wait_calls.append(timeout)
            if not output_read.wait(timeout):
                raise subprocess.TimeoutExpired("lscpu", timeout)
            return self.returncode or 0

    process = CompletedProcess()
    signals: list[int] = []

    def send_signal(_pid: int, signum: int) -> None:
        signals.append(signum)

    executor = SecureCommandExecutor(
        resolver=FixedResolver(),  # type: ignore[arg-type]
        process_factory=lambda *_args, **_kwargs: process,  # type: ignore[arg-type]
        platform_name="linux",
        signal_process_group=send_signal,
    )

    result = executor.execute(
        CPU_SOURCE,
        timeout_seconds=2,
        output_limit_bytes=6,
    )

    assert result.error is not None
    assert result.error.category == HardwareErrorCategory.OUTPUT_LIMIT_EXCEEDED
    assert signals == [signal.SIGTERM, getattr(signal, "SIGKILL", 9)]


def test_executor_terminates_and_reaps_timed_out_process() -> None:
    process = FakeProcess(returncode=None)
    signals: list[int] = []

    def send_signal(_pid: int, signum: int) -> None:
        signals.append(signum)
        if signum == getattr(signal, "SIGKILL", 9):
            process.returncode = -signum

    executor = SecureCommandExecutor(
        resolver=FixedResolver(),  # type: ignore[arg-type]
        process_factory=lambda *_args, **_kwargs: process,  # type: ignore[arg-type]
        platform_name="linux",
        signal_process_group=send_signal,
    )
    result = executor.execute(
        CPU_SOURCE,
        timeout_seconds=0.01,
        output_limit_bytes=128,
    )

    assert result.error is not None
    assert result.error.category == HardwareErrorCategory.EXECUTION_TIMEOUT
    assert signals == [signal.SIGTERM, getattr(signal, "SIGKILL", 9)]
    assert process.wait_calls


def test_executor_sanitizes_permission_and_nonzero_exit_errors() -> None:
    permission_executor = SecureCommandExecutor(
        resolver=FixedResolver(),  # type: ignore[arg-type]
        process_factory=lambda *_args, **_kwargs: FakeProcess(
            stderr=b"Permission denied: private path",
            returncode=1,
        ),  # type: ignore[arg-type]
        platform_name="linux",
    )
    permission = permission_executor.execute(
        CPU_SOURCE,
        timeout_seconds=2,
        output_limit_bytes=128,
    )
    assert permission.error is not None
    assert permission.error.category == HardwareErrorCategory.PERMISSION_DENIED
    assert "private path" not in permission.error.message

    failing_executor = SecureCommandExecutor(
        resolver=FixedResolver(),  # type: ignore[arg-type]
        process_factory=lambda *_args, **_kwargs: FakeProcess(
            stderr=b"sensitive diagnostic",
            returncode=1,
        ),  # type: ignore[arg-type]
        platform_name="linux",
    )
    failing = failing_executor.execute(
        CPU_SOURCE,
        timeout_seconds=2,
        output_limit_bytes=128,
    )
    assert failing.error is not None
    assert failing.error.category == HardwareErrorCategory.NON_ZERO_EXIT
    assert "sensitive diagnostic" not in failing.error.message


def test_dmidecode_permission_failure_never_invokes_sudo() -> None:
    process = FakeProcess(
        stderr=b"Permission denied while accessing firmware data",
        returncode=1,
    )
    captured: dict[str, Any] = {}

    def factory(command: list[str], **kwargs: Any) -> FakeProcess:
        captured["command"] = command
        captured.update(kwargs)
        return process

    executor = SecureCommandExecutor(
        resolver=FixedResolver("/trusted/dmidecode"),  # type: ignore[arg-type]
        process_factory=factory,  # type: ignore[arg-type]
        platform_name="linux",
    )
    result = executor.execute(
        RAM_SOURCE,
        timeout_seconds=5,
        output_limit_bytes=128,
    )

    assert result.error is not None
    assert result.error.category == HardwareErrorCategory.PERMISSION_DENIED
    assert captured["command"] == ["/trusted/dmidecode", "--type", "16,17"]
    assert "sudo" not in captured["command"]


def test_executor_rejects_windows_before_resolution_or_process_creation() -> None:
    resolver = FixedResolver()

    def fail_factory(*_args: Any, **_kwargs: Any) -> None:
        raise AssertionError("Windows must not create a process.")

    executor = SecureCommandExecutor(
        resolver=resolver,  # type: ignore[arg-type]
        process_factory=fail_factory,  # type: ignore[arg-type]
        platform_name="win32",
    )
    result = executor.execute(
        CPU_SOURCE,
        timeout_seconds=2,
        output_limit_bytes=128,
    )

    assert result.error is not None
    assert result.error.category == HardwareErrorCategory.UNSUPPORTED_OPERATING_SYSTEM
    assert resolver.calls == 0


def test_untrusted_or_missing_executable_never_reaches_process_factory() -> None:
    error = HardwareError(
        category=HardwareErrorCategory.MISSING_UTILITY,
        message="An approved hardware utility is not installed.",
    )
    resolver = FixedResolver(error)

    def fail_factory(*_args: Any, **_kwargs: Any) -> None:
        raise AssertionError("An unresolved executable must not start.")

    executor = SecureCommandExecutor(
        resolver=resolver,  # type: ignore[arg-type]
        process_factory=fail_factory,  # type: ignore[arg-type]
        platform_name="linux",
    )
    result = executor.execute(
        CPU_SOURCE,
        timeout_seconds=2,
        output_limit_bytes=128,
    )

    assert result.error == error
    assert resolver.calls == 1


@pytest.mark.parametrize(
    ("exception", "category"),
    [
        (FileNotFoundError(), HardwareErrorCategory.MISSING_UTILITY),
        (PermissionError(), HardwareErrorCategory.PERMISSION_DENIED),
    ],
)
def test_process_creation_errors_are_structured(
    exception: OSError,
    category: HardwareErrorCategory,
) -> None:
    def fail_factory(*_args: Any, **_kwargs: Any) -> None:
        raise exception

    executor = SecureCommandExecutor(
        resolver=FixedResolver(),  # type: ignore[arg-type]
        process_factory=fail_factory,  # type: ignore[arg-type]
        platform_name="linux",
    )
    result = executor.execute(
        CPU_SOURCE,
        timeout_seconds=2,
        output_limit_bytes=128,
    )

    assert result.error is not None
    assert result.error.category == category


def test_modified_executable_source_is_rejected_before_resolution(
    tmp_path: Path,
) -> None:
    from dataclasses import replace

    resolver = FixedResolver()
    executor = SecureCommandExecutor(
        resolver=resolver,  # type: ignore[arg-type]
        process_factory=lambda *_args, **_kwargs: None,  # type: ignore[arg-type]
        platform_name="linux",
    )
    modified = replace(CPU_SOURCE, executable=str(tmp_path / "lscpu"))

    result = executor.execute(
        modified,
        timeout_seconds=2,
        output_limit_bytes=128,
    )

    assert result.error is not None
    assert result.error.category == HardwareErrorCategory.UNTRUSTED_EXECUTABLE
    assert resolver.calls == 0
