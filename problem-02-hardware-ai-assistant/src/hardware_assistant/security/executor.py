from __future__ import annotations

import errno
import os
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from types import MappingProxyType
from typing import BinaryIO

from hardware_assistant.parsers.sources import SOURCE_DEFINITIONS, SourceDefinition
from hardware_assistant.schemas.common import HardwareError, HardwareErrorCategory
from hardware_assistant.security.resolver import (
    TRUSTED_EXECUTABLE_DIRS,
    TrustedExecutableResolver,
)

_SOURCES_BY_ID = MappingProxyType(
    {source.source_id: source for source in SOURCE_DEFINITIONS}
)
_PERMISSION_TEXT = ("permission denied", "operation not permitted")
_SIGTERM = getattr(signal, "SIGTERM", 15)
_SIGKILL = getattr(signal, "SIGKILL", 9)


@dataclass(frozen=True, slots=True)
class CommandOutcome:
    stdout: bytes | None = None
    stderr: bytes | None = None
    error: HardwareError | None = None


class _OutputBudget:
    def __init__(self, maximum_bytes: int) -> None:
        self._maximum_bytes = maximum_bytes
        self._total_bytes = 0
        self._lock = threading.Lock()
        self.exceeded = threading.Event()
        self.read_failed = threading.Event()
        self.stdout: list[bytes] = []
        self.stderr: list[bytes] = []

    def append(self, destination: list[bytes], chunk: bytes) -> None:
        with self._lock:
            if self._total_bytes + len(chunk) > self._maximum_bytes:
                self.exceeded.set()
                return
            self._total_bytes += len(chunk)
            destination.append(chunk)


def controlled_child_environment() -> dict[str, str]:
    trusted_path = os.pathsep.join(TRUSTED_EXECUTABLE_DIRS)
    return {"LANG": "C", "LC_ALL": "C", "PATH": trusted_path}


def _read_pipe(stream: BinaryIO, budget: _OutputBudget, target: list[bytes]) -> None:
    try:
        while chunk := stream.read(4096):
            budget.append(target, chunk)
    except (OSError, ValueError):
        budget.read_failed.set()


class SecureCommandExecutor:
    def __init__(
        self,
        resolver: TrustedExecutableResolver | None = None,
        *,
        process_factory: Callable[..., subprocess.Popen[bytes]] | None = None,
        platform_name: str | None = None,
        signal_process_group: Callable[[int, int], None] | None = None,
    ) -> None:
        self._resolver = resolver or TrustedExecutableResolver()
        self._process_factory = process_factory or subprocess.Popen
        self._platform_name = platform_name or sys.platform
        self._signal_process_group = signal_process_group or getattr(
            os, "killpg", os.kill
        )

    def execute(
        self,
        source: SourceDefinition,
        *,
        timeout_seconds: float,
        output_limit_bytes: int,
    ) -> CommandOutcome:
        registered = _SOURCES_BY_ID.get(source.source_id)
        if (
            registered != source
            or source.executable is None
            or not 0 < timeout_seconds <= 30
            or not 0 < output_limit_bytes <= 1_048_576
        ):
            return CommandOutcome(
                error=HardwareError(
                    category=HardwareErrorCategory.UNTRUSTED_EXECUTABLE,
                    message="The command request is not an approved fixed source.",
                )
            )
        if self._platform_name != "linux":
            return CommandOutcome(
                error=HardwareError(
                    category=HardwareErrorCategory.UNSUPPORTED_OPERATING_SYSTEM,
                    message="Hardware command execution requires Linux.",
                )
            )

        executable_path = self._resolver.resolve(source)
        if isinstance(executable_path, HardwareError):
            return CommandOutcome(error=executable_path)

        command = [executable_path, *source.arguments]
        try:
            process = self._process_factory(
                command,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                shell=False,
                cwd="/",
                env=controlled_child_environment(),
                close_fds=True,
                start_new_session=True,
                bufsize=0,
            )
        except FileNotFoundError:
            return CommandOutcome(
                error=HardwareError(
                    category=HardwareErrorCategory.MISSING_UTILITY,
                    message="An approved hardware utility is not installed.",
                )
            )
        except PermissionError:
            return CommandOutcome(
                error=HardwareError(
                    category=HardwareErrorCategory.PERMISSION_DENIED,
                    message="Permission was denied while starting an approved utility.",
                )
            )
        except OSError as error:
            category = (
                HardwareErrorCategory.MISSING_UTILITY
                if error.errno == errno.ENOENT
                else HardwareErrorCategory.EXECUTION_FAILED
            )
            return CommandOutcome(
                error=HardwareError(
                    category=category,
                    message="An approved hardware utility could not be started.",
                )
            )

        if process.stdout is None or process.stderr is None:
            self._terminate_and_reap(process)
            return CommandOutcome(
                error=HardwareError(
                    category=HardwareErrorCategory.EXECUTION_FAILED,
                    message=(
                        "The approved utility did not provide bounded output pipes."
                    ),
                )
            )

        budget = _OutputBudget(output_limit_bytes)
        stdout_thread = threading.Thread(
            target=_read_pipe,
            args=(process.stdout, budget, budget.stdout),
            daemon=True,
        )
        stderr_thread = threading.Thread(
            target=_read_pipe,
            args=(process.stderr, budget, budget.stderr),
            daemon=True,
        )
        stdout_thread.start()
        stderr_thread.start()
        deadline = time.monotonic() + timeout_seconds
        timed_out = False
        termination_requested = False

        try:
            while True:
                if budget.exceeded.is_set() or budget.read_failed.is_set():
                    self._terminate_and_reap(process, force_process_group=True)
                    termination_requested = True
                    break
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    timed_out = True
                    self._terminate_and_reap(process, force_process_group=True)
                    termination_requested = True
                    break
                try:
                    process.wait(timeout=min(0.05, remaining))
                    break
                except subprocess.TimeoutExpired:
                    continue
        except OSError:
            self._terminate_and_reap(process, force_process_group=True)
            termination_requested = True
            budget.read_failed.set()

        if timed_out:
            self._close_pipes(process)
            stdout_thread.join(timeout=0.5)
            stderr_thread.join(timeout=0.5)
            return CommandOutcome(
                error=HardwareError(
                    category=HardwareErrorCategory.EXECUTION_TIMEOUT,
                    message="The approved hardware utility exceeded its time limit.",
                )
            )
        stdout_thread.join(timeout=0.5)
        stderr_thread.join(timeout=0.5)
        if stdout_thread.is_alive() or stderr_thread.is_alive():
            self._terminate_and_reap(process, force_process_group=True)
            self._close_pipes(process)
            stdout_thread.join(timeout=0.5)
            stderr_thread.join(timeout=0.5)
            return CommandOutcome(
                error=HardwareError(
                    category=HardwareErrorCategory.EXECUTION_FAILED,
                    message="The approved utility left output streams open.",
                )
            )

        if budget.exceeded.is_set():
            if not termination_requested:
                self._terminate_and_reap(process, force_process_group=True)
            self._close_pipes(process)
            return CommandOutcome(
                error=HardwareError(
                    category=HardwareErrorCategory.OUTPUT_LIMIT_EXCEEDED,
                    message="The approved hardware utility exceeded its output limit.",
                )
            )
        if budget.read_failed.is_set():
            if not termination_requested:
                self._terminate_and_reap(process, force_process_group=True)
            self._close_pipes(process)
            return CommandOutcome(
                error=HardwareError(
                    category=HardwareErrorCategory.EXECUTION_FAILED,
                    message="Output from the approved utility could not be collected.",
                )
            )

        stdout = b"".join(budget.stdout)
        stderr = b"".join(budget.stderr)
        return_code = process.returncode
        if return_code is None:
            self._terminate_and_reap(process)
            return CommandOutcome(
                error=HardwareError(
                    category=HardwareErrorCategory.EXECUTION_FAILED,
                    message="The approved utility did not report an exit status.",
                )
            )
        if return_code != 0:
            lowered_stderr = stderr.decode("utf-8", errors="ignore").casefold()
            if any(marker in lowered_stderr for marker in _PERMISSION_TEXT):
                return CommandOutcome(
                    error=HardwareError(
                        category=HardwareErrorCategory.PERMISSION_DENIED,
                        message=(
                            "The approved utility reported a permission restriction."
                        ),
                        exit_code=return_code,
                    )
                )
            return CommandOutcome(
                error=HardwareError(
                    category=HardwareErrorCategory.NON_ZERO_EXIT,
                    message=(
                        "The approved hardware utility returned a non-zero exit code."
                    ),
                    exit_code=return_code,
                )
            )
        return CommandOutcome(stdout=stdout, stderr=stderr)

    def _terminate_and_reap(
        self,
        process: subprocess.Popen[bytes],
        *,
        force_process_group: bool = False,
    ) -> None:
        if process.poll() is not None and not force_process_group:
            return
        try:
            if self._platform_name == "linux":
                self._signal_process_group(process.pid, _SIGTERM)
            elif process.poll() is None:
                process.terminate()
        except ProcessLookupError:
            pass
        except OSError:
            if process.poll() is None:
                process.terminate()
        if process.poll() is None:
            try:
                process.wait(timeout=0.25)
            except subprocess.TimeoutExpired:
                pass
        if process.poll() is None or force_process_group:
            try:
                if self._platform_name == "linux":
                    self._signal_process_group(process.pid, _SIGKILL)
                elif process.poll() is None:
                    process.kill()
            except ProcessLookupError:
                pass
            except OSError:
                if process.poll() is None:
                    process.kill()
        if process.poll() is None:
            try:
                process.wait(timeout=0.5)
            except subprocess.TimeoutExpired:
                pass

    @staticmethod
    def _close_pipes(process: subprocess.Popen[bytes]) -> None:
        for stream in (process.stdout, process.stderr):
            if stream is not None:
                stream.close()
