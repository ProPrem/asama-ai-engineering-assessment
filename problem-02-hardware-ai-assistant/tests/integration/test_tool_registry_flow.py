from __future__ import annotations

from pathlib import Path
from typing import Any

from hardware_assistant.parsers.runtime import parse_runtime_environment
from hardware_assistant.schemas.common import (
    HardwareError,
    HardwareErrorCategory,
    HardwareEvidence,
    RuntimeKind,
)
from hardware_assistant.schemas.runtime import RuntimeDetectionInput
from hardware_assistant.security.executor import CommandOutcome
from hardware_assistant.security.files import FileReadOutcome
from hardware_assistant.tools.registry import DEFAULT_TOOL_REGISTRY
from hardware_assistant.tools.service import HardwareToolService

FIXTURES = Path(__file__).parents[1] / "fixtures" / "synthetic"
TOOL_IDS = tuple(definition.tool_id for definition in DEFAULT_TOOL_REGISTRY.definitions)


def _fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


class FixtureExecutor:
    outputs = {
        "cpu.lscpu": "lscpu.json",
        "memory.free_bytes": "free_bytes.txt",
        "ram.dmidecode": "dmidecode_memory.txt",
        "storage.lsblk_json": "lsblk.json",
        "gpu.lspci_vmm": "lspci_vmm.txt",
        "firmware.dmidecode": "dmidecode_firmware.txt",
    }

    def __init__(
        self,
        error: HardwareError | None = None,
        *,
        failed_source_ids: tuple[str, ...] = (),
    ) -> None:
        self.error = error
        self.failed_source_ids = failed_source_ids
        self.calls: list[str] = []

    def execute(self, source: Any, **_kwargs: Any) -> CommandOutcome:
        self.calls.append(source.source_id)
        if self.error is not None and (
            not self.failed_source_ids or source.source_id in self.failed_source_ids
        ):
            return CommandOutcome(error=self.error)
        fixture = self.outputs[source.source_id]
        return CommandOutcome(stdout=_fixture(fixture))


class FixtureFileReader:
    def __init__(self, *, missing_bios_date: bool = False) -> None:
        self.missing_bios_date = missing_bios_date
        self.calls: list[str] = []

    def read_tool(self, tool: Any) -> FileReadOutcome:
        self.calls.append(tool.tool_id)
        if tool.source.source_id == "memory.proc_meminfo":
            return FileReadOutcome(
                values=(("meminfo", _fixture("meminfo.txt").decode()),)
            )
        values = (
            ("board_vendor", "Synthetic Board Vendor"),
            ("board_name", "Example Mainboard"),
            ("board_version", "1.0"),
            ("bios_vendor", "Synthetic Firmware Vendor"),
            ("bios_version", "1.2"),
            ("bios_date", "01/01/2025"),
        )
        errors: tuple[HardwareError, ...] = ()
        if self.missing_bios_date and tool.tool_id == "hardware.bios.inspect":
            values = tuple(item for item in values if item[0] != "bios_date")
            errors = (
                HardwareError(
                    category=HardwareErrorCategory.MISSING_APPROVED_FILE,
                    message="An approved hardware information file is unavailable.",
                ),
            )
        return FileReadOutcome(values=values, errors=errors)


def _native_runtime() -> Any:
    return parse_runtime_environment(RuntimeDetectionInput(native_linux_confirmed=True))


def test_every_registered_tool_returns_normalized_evidence_from_fixtures() -> None:
    executor = FixtureExecutor()
    file_reader = FixtureFileReader()
    service = HardwareToolService(
        executor=executor,  # type: ignore[arg-type]
        file_reader=file_reader,  # type: ignore[arg-type]
        platform_name="linux",
        runtime_probe=_native_runtime,
    )

    responses = {tool_id: service.invoke({"tool_id": tool_id}) for tool_id in TOOL_IDS}

    assert len(responses) == 10
    for tool_id, response in responses.items():
        assert isinstance(response, HardwareEvidence), tool_id
        assert response.source_id
        assert response.collected_at is not None
        assert response.runtime == RuntimeKind.NATIVE_LINUX
        assert response.data is not None
        assert response.status.value in {"success", "partial"}
        assert response.error is None
    assert len(executor.calls) == 6
    assert "hardware.memory.proc_inspect" in file_reader.calls
    assert "hardware.motherboard.inspect" in file_reader.calls
    assert "hardware.bios.inspect" in file_reader.calls


def test_command_failure_and_malformed_output_remain_structured() -> None:
    command_error = HardwareError(
        category=HardwareErrorCategory.PERMISSION_DENIED,
        message="Permission was denied while starting an approved utility.",
    )
    failing_service = HardwareToolService(
        executor=FixtureExecutor(error=command_error),  # type: ignore[arg-type]
        file_reader=FixtureFileReader(),  # type: ignore[arg-type]
        platform_name="linux",
        runtime_probe=_native_runtime,
    )
    failed = failing_service.invoke({"tool_id": "hardware.ram.inspect"})

    assert isinstance(failed, HardwareEvidence)
    assert failed.data is None
    assert failed.error == command_error

    class MalformedExecutor:
        def execute(self, *_args: Any, **_kwargs: Any) -> CommandOutcome:
            return CommandOutcome(stdout=b'{"lscpu": [')

    malformed_service = HardwareToolService(
        executor=MalformedExecutor(),  # type: ignore[arg-type]
        file_reader=FixtureFileReader(),  # type: ignore[arg-type]
        platform_name="linux",
        runtime_probe=_native_runtime,
    )
    malformed = malformed_service.invoke({"tool_id": "hardware.cpu.inspect"})
    assert isinstance(malformed, HardwareEvidence)
    assert malformed.data is None
    assert malformed.error is not None


def test_wsl_and_missing_files_are_reported_as_partial_evidence() -> None:
    wsl_runtime = parse_runtime_environment(
        RuntimeDetectionInput(
            kernel_release="6.6.1-microsoft-standard-WSL2",
            wsl_interop_present=True,
        )
    )
    wsl_service = HardwareToolService(
        executor=FixtureExecutor(),  # type: ignore[arg-type]
        file_reader=FixtureFileReader(),  # type: ignore[arg-type]
        platform_name="linux",
        runtime_probe=lambda: wsl_runtime,
    )
    wsl_result = wsl_service.invoke({"tool_id": "hardware.cpu.inspect"})

    assert isinstance(wsl_result, HardwareEvidence)
    assert wsl_result.runtime == RuntimeKind.WSL2
    assert wsl_result.status.value == "partial"
    assert any(
        "physical hardware is unverified" in item for item in wsl_result.warnings
    )
    assert wsl_result.data is not None

    partial_service = HardwareToolService(
        executor=FixtureExecutor(),  # type: ignore[arg-type]
        file_reader=FixtureFileReader(missing_bios_date=True),  # type: ignore[arg-type]
        platform_name="linux",
        runtime_probe=_native_runtime,
    )
    partial = partial_service.invoke({"tool_id": "hardware.bios.inspect"})

    assert isinstance(partial, HardwareEvidence)
    assert partial.data is not None
    assert partial.status.value == "partial"
    assert partial.warnings


def test_permission_limited_ram_does_not_block_other_registered_tools() -> None:
    permission_error = HardwareError(
        category=HardwareErrorCategory.PERMISSION_DENIED,
        message="Permission was denied while starting an approved utility.",
    )
    service = HardwareToolService(
        executor=FixtureExecutor(
            error=permission_error,
            failed_source_ids=("ram.dmidecode",),
        ),  # type: ignore[arg-type]
        file_reader=FixtureFileReader(),  # type: ignore[arg-type]
        platform_name="linux",
        runtime_probe=_native_runtime,
    )

    ram = service.invoke({"tool_id": "hardware.ram.inspect"})
    cpu = service.invoke({"tool_id": "hardware.cpu.inspect"})

    assert isinstance(ram, HardwareEvidence)
    assert ram.error == permission_error
    assert isinstance(cpu, HardwareEvidence)
    assert cpu.data is not None
    assert cpu.error is None
