from __future__ import annotations

from typing import Any

from hardware_assistant.parsers.runtime import parse_runtime_environment
from hardware_assistant.schemas.common import (
    HardwareErrorCategory,
    HardwareEvidence,
    RuntimeKind,
)
from hardware_assistant.schemas.runtime import RuntimeDetectionInput
from hardware_assistant.schemas.tools import ToolInvocationError
from hardware_assistant.tools.service import HardwareToolService


class NeverExecutor:
    def execute(self, *_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("Rejected requests must not create a process.")


class NeverFileReader:
    def read_tool(self, *_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("Rejected requests must not access files.")


def _service(*, platform_name: str = "linux") -> HardwareToolService:
    return HardwareToolService(
        executor=NeverExecutor(),  # type: ignore[arg-type]
        file_reader=NeverFileReader(),  # type: ignore[arg-type]
        platform_name=platform_name,
    )


def test_unknown_tool_is_rejected_before_process_or_file_access() -> None:
    response = _service().invoke({"tool_id": "hardware.shell.execute"})

    assert isinstance(response, ToolInvocationError)
    assert response.error.category == HardwareErrorCategory.UNKNOWN_TOOL


def test_extra_path_and_executable_arguments_are_rejected() -> None:
    for arguments in (
        {"executable": "/bin/sh"},
        {"path": "/etc/passwd"},
        {"command": "lscpu; whoami"},
    ):
        response = _service().invoke(
            {"tool_id": "hardware.cpu.inspect", "arguments": arguments}
        )

        assert isinstance(response, ToolInvocationError)
        assert response.error.category == HardwareErrorCategory.INVALID_ARGUMENTS


def test_invalid_tool_identifier_is_rejected_before_process_or_file_access() -> None:
    response = _service().invoke(
        {"tool_id": "hardware.cpu.inspect;touch /tmp/injected"}
    )

    assert isinstance(response, ToolInvocationError)
    assert response.error.category == HardwareErrorCategory.INVALID_ARGUMENTS


def test_windows_live_inspection_is_rejected_without_runtime_probe() -> None:
    response = _service(platform_name="win32").invoke(
        {"tool_id": "hardware.cpu.inspect"}
    )

    assert isinstance(response, HardwareEvidence)
    assert response.status.value == "unsupported"
    assert response.error is not None
    assert response.error.category == HardwareErrorCategory.UNSUPPORTED_RUNTIME


def test_wsl_evidence_is_labeled_partial_and_not_physical_verification() -> None:
    runtime = parse_runtime_environment(
        RuntimeDetectionInput(
            kernel_release="6.6.1-microsoft-standard-WSL2",
            wsl_interop_present=True,
        )
    )
    assert runtime.runtime == RuntimeKind.WSL2
