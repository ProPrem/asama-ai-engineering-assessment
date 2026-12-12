from __future__ import annotations

from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest
from pydantic import ValidationError

from hardware_assistant.parsers.cpu import parse_cpu
from hardware_assistant.parsers.firmware import (
    parse_dmi_sysfs,
    parse_dmidecode_firmware,
)
from hardware_assistant.parsers.gpu import parse_lspci_vmm
from hardware_assistant.parsers.memory import parse_free_bytes, parse_meminfo
from hardware_assistant.parsers.ram import parse_dmidecode_memory
from hardware_assistant.parsers.runtime import parse_runtime_environment
from hardware_assistant.parsers.sources import SOURCE_DEFINITIONS
from hardware_assistant.parsers.storage import parse_lsblk_json
from hardware_assistant.schemas.common import (
    EvidenceStatus,
    HardwareErrorCategory,
    RuntimeKind,
)
from hardware_assistant.schemas.memory import MemoryMetricSemantics
from hardware_assistant.schemas.runtime import RuntimeDetectionInput
from hardware_assistant.schemas.storage import (
    StorageClassification,
    StorageDeviceKind,
)

FIXTURES = Path(__file__).parents[1] / "fixtures" / "synthetic"


def _fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def test_cpu_json_parser_normalizes_topology_and_frequency() -> None:
    result = parse_cpu(_fixture("lscpu.json"))

    assert result.status == EvidenceStatus.SUCCESS
    assert result.data is not None
    assert result.data.model == "Synthetic Example CPU"
    assert result.data.physical_cores == 4
    assert result.data.logical_processors == 8
    assert result.data.frequency is not None
    assert result.data.frequency.maximum_hz == 4_200_000_000
    assert result.data.virtualization_supported is True


def test_cpu_parser_rejects_duplicate_json_fields() -> None:
    result = parse_cpu('{"lscpu":[{"field":"CPU(s):","data":"2","data":"3"}]}')

    assert result.status == EvidenceStatus.MALFORMED
    assert result.error is not None
    assert result.error.category == HardwareErrorCategory.MALFORMED_OUTPUT


def test_cpu_parser_reports_unrecognized_output_as_unavailable() -> None:
    result = parse_cpu("Unrecognized field: value\n")

    assert result.status == EvidenceStatus.UNAVAILABLE
    assert result.error is not None
    assert (
        result.error.category == HardwareErrorCategory.UNAVAILABLE_HARDWARE_INFORMATION
    )


def test_memory_parsers_preserve_metric_semantics_and_units() -> None:
    free_result = parse_free_bytes(_fixture("free_bytes.txt"))
    meminfo_result = parse_meminfo(_fixture("meminfo.txt"))

    assert free_result.data is not None
    assert free_result.data.used_bytes == 4_000_000
    assert free_result.data.used_semantics == MemoryMetricSemantics.SOURCE_REPORTED
    assert free_result.data.available_bytes == 12_000_000
    assert meminfo_result.data is not None
    assert meminfo_result.data.total_bytes == 16_777_216_000
    assert meminfo_result.data.used_bytes == 4_194_304_000
    assert (
        meminfo_result.data.used_semantics
        == MemoryMetricSemantics.DERIVED_TOTAL_MINUS_AVAILABLE
    )


def test_memory_parser_returns_structured_error_for_invalid_numbers() -> None:
    result = parse_free_bytes("total used free\nMem: invalid 2 3\nSwap: 0 0 0\n")

    assert result.status == EvidenceStatus.MALFORMED
    assert result.error is not None
    assert result.error.category == HardwareErrorCategory.MALFORMED_OUTPUT


def test_ram_parser_reports_slots_without_retaining_sensitive_values() -> None:
    result = parse_dmidecode_memory(_fixture("dmidecode_memory.txt"))

    assert result.status == EvidenceStatus.SUCCESS
    assert result.data is not None
    assert result.data.arrays[0].reported_device_count == 2
    assert result.data.modules[0].status.value == "installed"
    assert result.data.modules[0].capacity_bytes == 16 * 1024**3
    assert result.data.modules[1].status.value == "empty"
    assert "SYNTHETIC-SERIAL-DO-NOT-RETAIN" not in result.model_dump_json()


def test_storage_parser_classifies_conservatively_and_preserves_tree() -> None:
    result = parse_lsblk_json(_fixture("lsblk.json"))

    assert result.data is not None
    nvme, sata, scsi = result.data.devices
    assert nvme.kind == StorageDeviceKind.PHYSICAL_DISK
    assert nvme.classification == StorageClassification.NVME
    assert nvme.children[0].parent_name == "nvme0n1"
    assert nvme.children[0].kind == StorageDeviceKind.PARTITION
    assert sata.classification == StorageClassification.SATA_SSD
    assert scsi.classification == StorageClassification.NON_ROTATIONAL_UNCLASSIFIED
    assert "SYNTHETIC-SERIAL-DO-NOT-RETAIN" not in result.model_dump_json()


def test_storage_parser_rejects_duplicate_fields_and_empty_inventory() -> None:
    duplicate = parse_lsblk_json(
        '{"blockdevices":[{"name":"sda","name":"sdb","type":"disk"}]}'
    )
    empty = parse_lsblk_json('{"blockdevices":[]}')

    assert duplicate.status == EvidenceStatus.MALFORMED
    assert empty.status == EvidenceStatus.UNAVAILABLE
    assert empty.error is not None
    assert (
        empty.error.category == HardwareErrorCategory.UNAVAILABLE_HARDWARE_INFORMATION
    )


def test_gpu_parser_extracts_multiple_display_controllers() -> None:
    result = parse_lspci_vmm(_fixture("lspci_vmm.txt"))

    assert result.status == EvidenceStatus.SUCCESS
    assert result.data is not None
    assert len(result.data.devices) == 2
    assert result.data.devices[0].vendor == "NVIDIA Corporation"
    assert result.data.devices[0].model == "Synthetic Graphics Adapter"
    assert result.data.devices[0].pci_class_code == "0300"
    assert result.data.devices[1].controller_type.value == "3d"


def test_firmware_parsers_ignore_unique_identifiers() -> None:
    from_dmidecode = parse_dmidecode_firmware(_fixture("dmidecode_firmware.txt"))
    from_sysfs = parse_dmi_sysfs(
        {
            "board_vendor": "Synthetic Board Vendor",
            "board_name": "Example Mainboard",
            "bios_vendor": "Synthetic Firmware Vendor",
            "board_serial": "SYNTHETIC-SERIAL-DO-NOT-RETAIN",
        }
    )

    assert from_dmidecode.data is not None
    assert from_dmidecode.data.motherboard is not None
    assert from_dmidecode.data.motherboard.product_name == "Example Mainboard"
    assert from_sysfs.data is not None
    assert "SYNTHETIC-SERIAL-DO-NOT-RETAIN" not in from_dmidecode.model_dump_json()
    assert "SYNTHETIC-SERIAL-DO-NOT-RETAIN" not in from_sysfs.model_dump_json()


def test_runtime_parser_never_claims_physical_hardware_verified() -> None:
    wsl = parse_runtime_environment(
        RuntimeDetectionInput(
            kernel_release="6.6.1-microsoft-standard-WSL2",
            wsl_interop_present=True,
        )
    )
    native = parse_runtime_environment(
        RuntimeDetectionInput(native_linux_confirmed=True)
    )
    unknown = parse_runtime_environment(RuntimeDetectionInput())

    assert wsl.runtime == RuntimeKind.WSL2
    assert native.runtime == RuntimeKind.NATIVE_LINUX
    assert unknown.runtime == RuntimeKind.UNKNOWN
    for result in (wsl, native, unknown):
        assert result.data is not None
        assert result.data.physical_hardware_verified is False


def test_source_definitions_are_immutable_and_use_fixed_arguments() -> None:
    assert len({source.source_id for source in SOURCE_DEFINITIONS}) == len(
        SOURCE_DEFINITIONS
    )
    source = next(item for item in SOURCE_DEFINITIONS if item.source_id == "cpu.lscpu")
    assert source.arguments == ("--json",)
    with pytest.raises(FrozenInstanceError):
        source.executable = "untrusted"


def test_hardware_models_reject_extra_fields_and_are_frozen() -> None:
    from hardware_assistant.schemas.cpu import CPUInfo

    with pytest.raises(ValidationError):
        CPUInfo(model="Example", unexpected="value")

    cpu = CPUInfo(model="Example")
    with pytest.raises(ValidationError):
        cpu.model = "Changed"

    with pytest.raises(ValidationError):
        from hardware_assistant.schemas.memory import MemoryUsage

        MemoryUsage(
            total_bytes=100,
            available_bytes=80,
            used_bytes=10,
            used_semantics=MemoryMetricSemantics.DERIVED_TOTAL_MINUS_AVAILABLE,
        )


def test_gpu_parser_reports_no_display_controller_as_unavailable() -> None:
    result = parse_lspci_vmm("Slot:\t0000:00:00.0\nClass:\tHost bridge\n")

    assert result.status == EvidenceStatus.UNAVAILABLE
    assert result.error is not None
    assert (
        result.error.category == HardwareErrorCategory.UNAVAILABLE_HARDWARE_INFORMATION
    )


def test_storage_output_limit_is_reported_without_parsing_partial_data() -> None:
    from hardware_assistant.parsers.common import MAX_INPUT_CHARS

    result = parse_lsblk_json(" " * (MAX_INPUT_CHARS + 1))

    assert result.status == EvidenceStatus.MALFORMED
    assert result.error is not None
    assert result.error.category == HardwareErrorCategory.OUTPUT_LIMIT_EXCEEDED
