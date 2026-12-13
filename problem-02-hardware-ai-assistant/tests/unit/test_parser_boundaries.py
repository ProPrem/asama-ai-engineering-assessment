from __future__ import annotations

import json
from pathlib import Path

import pytest

from hardware_assistant.parsers.gpu import parse_lspci_vmm
from hardware_assistant.parsers.memory import parse_free_bytes, parse_meminfo
from hardware_assistant.parsers.ram import parse_dmidecode_memory
from hardware_assistant.parsers.storage import parse_lsblk_json
from hardware_assistant.schemas.common import EvidenceStatus, HardwareErrorCategory

FIXTURES = Path(__file__).parents[1] / "fixtures" / "synthetic"


@pytest.mark.parametrize(
    "raw",
    [
        "total used free\nMem: 10 5 5\nMem: 10 5 5\n",
        "total used free\nMem: 10 5 5\nSwap: 2 0 2\nSwap: 2 0 2\n",
    ],
)
def test_free_parser_rejects_duplicate_resource_rows(raw: str) -> None:
    result = parse_free_bytes(raw)

    assert result.status == EvidenceStatus.MALFORMED
    assert result.error is not None
    assert result.error.category == HardwareErrorCategory.MALFORMED_OUTPUT


def test_meminfo_rejects_duplicate_and_invalid_unit_fields() -> None:
    duplicate = parse_meminfo("MemTotal: 10 kB\nMemTotal: 20 kB\n")
    invalid_unit = parse_meminfo("MemTotal: 10 MB\n")

    assert duplicate.status == EvidenceStatus.MALFORMED
    assert invalid_unit.status == EvidenceStatus.MALFORMED


def test_ram_parser_rejects_malformed_capacity_and_ignores_sensitive_fields() -> None:
    raw = (FIXTURES / "dmidecode_memory.txt").read_text(encoding="utf-8")
    result = parse_dmidecode_memory(
        raw.replace("Size: 16 GB", "Size: 32.5 GB").replace(
            "SYNTHETIC-SERIAL-DO-NOT-RETAIN", "PRIVATE-123"
        )
    )

    assert result.status == EvidenceStatus.MALFORMED
    assert result.error is not None
    assert "PRIVATE-123" not in result.model_dump_json()


def test_gpu_parser_rejects_duplicate_tags() -> None:
    result = parse_lspci_vmm(
        "Slot:\t0000:01:00.0\n"
        "Class:\tVGA compatible controller\n"
        "Vendor:\tExample Vendor\n"
        "Device:\tFirst\n"
        "Device:\tSecond\n"
    )

    assert result.status == EvidenceStatus.MALFORMED
    assert result.error is not None


def test_storage_parser_rejects_excessive_nesting() -> None:
    nested: dict[str, object] = {
        "name": "disk",
        "type": "disk",
        "size": "1000",
    }
    node = nested
    for index in range(34):
        child: dict[str, object] = {
            "name": f"node{index}",
            "type": "part",
            "size": "100",
        }
        node["children"] = [child]
        node = child

    result = parse_lsblk_json(json.dumps({"blockdevices": [nested]}))

    assert result.status == EvidenceStatus.MALFORMED
    assert result.error is not None


def test_storage_parser_rejects_excessive_device_records() -> None:
    devices = [
        {"name": f"disk{index}", "type": "disk", "size": "100"}
        for index in range(2_049)
    ]

    result = parse_lsblk_json(json.dumps({"blockdevices": devices}))

    assert result.status == EvidenceStatus.MALFORMED
    assert result.error is not None
    assert result.error.category == HardwareErrorCategory.OUTPUT_LIMIT_EXCEEDED
