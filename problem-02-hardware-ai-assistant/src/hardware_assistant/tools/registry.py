from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Any

from hardware_assistant.parsers.cpu import parse_cpu
from hardware_assistant.parsers.firmware import (
    parse_dmi_sysfs,
    parse_dmidecode_firmware,
)
from hardware_assistant.parsers.gpu import parse_lspci_vmm
from hardware_assistant.parsers.memory import parse_free_bytes, parse_meminfo
from hardware_assistant.parsers.ram import parse_dmidecode_memory
from hardware_assistant.parsers.runtime import parse_runtime_environment
from hardware_assistant.parsers.sources import SOURCE_DEFINITIONS, SourceDefinition
from hardware_assistant.parsers.storage import parse_lsblk_json
from hardware_assistant.schemas.common import (
    HardwareCategory,
    HardwareEvidence,
    RuntimeKind,
)
from hardware_assistant.schemas.tools import EmptyToolArguments

ToolParser = Callable[[Any], HardwareEvidence[Any]]


class ToolInputMode(StrEnum):
    COMMAND_TEXT = "command_text"
    FILE_TEXT = "file_text"
    FILE_MAPPING = "file_mapping"
    RUNTIME_MARKERS = "runtime_markers"


class PermissionRequirement(StrEnum):
    UNPRIVILEGED = "unprivileged"
    MAY_BE_RESTRICTED = "may_be_restricted"


@dataclass(frozen=True, slots=True)
class ToolDefinition:
    tool_id: str
    description: str
    category: HardwareCategory
    arguments_schema: type[EmptyToolArguments]
    source: SourceDefinition
    parser: ToolParser
    input_mode: ToolInputMode
    file_fields: tuple[tuple[str, str], ...] = ()
    timeout_seconds: float = 3.0
    output_limit_bytes: int = 262_144
    permission: PermissionRequirement = PermissionRequirement.UNPRIVILEGED
    supported_platforms: tuple[str, ...] = ("linux",)
    supported_runtimes: tuple[RuntimeKind, ...] = (
        RuntimeKind.NATIVE_LINUX,
        RuntimeKind.WSL2,
        RuntimeKind.VIRTUAL_MACHINE,
        RuntimeKind.UNKNOWN,
    )

    def __post_init__(self) -> None:
        if not re.fullmatch(r"[a-z][a-z0-9_.-]{1,63}", self.tool_id):
            raise ValueError("tool identifier is invalid")
        if not self.description.strip():
            raise ValueError("tool description must not be empty")
        if self.category != self.source.category and not (
            self.category == HardwareCategory.FIRMWARE
            and self.source.category == HardwareCategory.FIRMWARE
        ):
            raise ValueError("tool category must match its source definition")
        if not callable(self.parser):
            raise ValueError("tool parser must be callable")
        if not 0 < self.timeout_seconds <= 30:
            raise ValueError("tool timeout is outside the permitted range")
        if not 0 < self.output_limit_bytes <= 1_048_576:
            raise ValueError("tool output limit is outside the permitted range")
        if self.input_mode == ToolInputMode.COMMAND_TEXT:
            if self.source.executable is None or self.file_fields:
                raise ValueError("command tools require one fixed executable source")
        elif self.source.executable is not None:
            raise ValueError("file tools must not define an executable")
        if self.input_mode in {
            ToolInputMode.FILE_TEXT,
            ToolInputMode.FILE_MAPPING,
            ToolInputMode.RUNTIME_MARKERS,
        }:
            if not self.file_fields:
                raise ValueError("file tools require fixed approved source fields")
            allowed = set(self.source.approved_paths)
            if any(path not in allowed for _, path in self.file_fields):
                raise ValueError(
                    "tool file fields must come from the source allow-list"
                )
            if len({key for key, _ in self.file_fields}) != len(self.file_fields):
                raise ValueError("tool file field keys must be unique")
        if self.input_mode == ToolInputMode.FILE_TEXT and len(self.file_fields) != 1:
            raise ValueError("single-file tools must define exactly one file field")


_SOURCE_BY_ID = {source.source_id: source for source in SOURCE_DEFINITIONS}
_EMPTY_ARGUMENTS = EmptyToolArguments
_ALL_RUNTIME_KINDS = (
    RuntimeKind.NATIVE_LINUX,
    RuntimeKind.WSL2,
    RuntimeKind.VIRTUAL_MACHINE,
    RuntimeKind.UNKNOWN,
)

DEFAULT_TOOL_DEFINITIONS = (
    ToolDefinition(
        tool_id="hardware.cpu.inspect",
        description="Read and normalize the Linux CPU summary.",
        category=HardwareCategory.CPU,
        arguments_schema=_EMPTY_ARGUMENTS,
        source=_SOURCE_BY_ID["cpu.lscpu"],
        parser=parse_cpu,
        input_mode=ToolInputMode.COMMAND_TEXT,
        timeout_seconds=3.0,
        output_limit_bytes=128_000,
        supported_runtimes=_ALL_RUNTIME_KINDS,
    ),
    ToolDefinition(
        tool_id="hardware.memory.inspect",
        description="Read OS-visible memory and swap usage in bytes.",
        category=HardwareCategory.MEMORY,
        arguments_schema=_EMPTY_ARGUMENTS,
        source=_SOURCE_BY_ID["memory.free_bytes"],
        parser=parse_free_bytes,
        input_mode=ToolInputMode.COMMAND_TEXT,
        timeout_seconds=3.0,
        output_limit_bytes=32_000,
        supported_runtimes=_ALL_RUNTIME_KINDS,
    ),
    ToolDefinition(
        tool_id="hardware.memory.proc_inspect",
        description="Read approved kernel memory fields from procfs.",
        category=HardwareCategory.MEMORY,
        arguments_schema=_EMPTY_ARGUMENTS,
        source=_SOURCE_BY_ID["memory.proc_meminfo"],
        parser=parse_meminfo,
        input_mode=ToolInputMode.FILE_TEXT,
        file_fields=(("meminfo", "/proc/meminfo"),),
        output_limit_bytes=64_000,
        supported_runtimes=_ALL_RUNTIME_KINDS,
    ),
    ToolDefinition(
        tool_id="hardware.ram.inspect",
        description=(
            "Read SMBIOS RAM array and module slot evidence without unique identifiers."
        ),
        category=HardwareCategory.MEMORY_MODULES,
        arguments_schema=_EMPTY_ARGUMENTS,
        source=_SOURCE_BY_ID["ram.dmidecode"],
        parser=parse_dmidecode_memory,
        input_mode=ToolInputMode.COMMAND_TEXT,
        timeout_seconds=5.0,
        output_limit_bytes=128_000,
        permission=PermissionRequirement.MAY_BE_RESTRICTED,
        supported_runtimes=_ALL_RUNTIME_KINDS,
    ),
    ToolDefinition(
        tool_id="hardware.storage.inspect",
        description=(
            "Read block-device hierarchy, capacity, transport and rotation evidence."
        ),
        category=HardwareCategory.STORAGE,
        arguments_schema=_EMPTY_ARGUMENTS,
        source=_SOURCE_BY_ID["storage.lsblk_json"],
        parser=parse_lsblk_json,
        input_mode=ToolInputMode.COMMAND_TEXT,
        timeout_seconds=5.0,
        output_limit_bytes=256_000,
        supported_runtimes=_ALL_RUNTIME_KINDS,
    ),
    ToolDefinition(
        tool_id="hardware.gpu.inspect",
        description="Read PCI display-controller information.",
        category=HardwareCategory.GPU,
        arguments_schema=_EMPTY_ARGUMENTS,
        source=_SOURCE_BY_ID["gpu.lspci_vmm"],
        parser=parse_lspci_vmm,
        input_mode=ToolInputMode.COMMAND_TEXT,
        timeout_seconds=5.0,
        output_limit_bytes=128_000,
        supported_runtimes=_ALL_RUNTIME_KINDS,
    ),
    ToolDefinition(
        tool_id="hardware.motherboard.inspect",
        description=(
            "Read approved motherboard manufacturer, product and version fields."
        ),
        category=HardwareCategory.FIRMWARE,
        arguments_schema=_EMPTY_ARGUMENTS,
        source=_SOURCE_BY_ID["firmware.dmi_sysfs"],
        parser=parse_dmi_sysfs,
        input_mode=ToolInputMode.FILE_MAPPING,
        file_fields=(
            ("board_vendor", "/sys/class/dmi/id/board_vendor"),
            ("board_name", "/sys/class/dmi/id/board_name"),
            ("board_version", "/sys/class/dmi/id/board_version"),
        ),
        output_limit_bytes=32_000,
        supported_runtimes=_ALL_RUNTIME_KINDS,
    ),
    ToolDefinition(
        tool_id="hardware.bios.inspect",
        description="Read approved BIOS vendor, version and release-date fields.",
        category=HardwareCategory.FIRMWARE,
        arguments_schema=_EMPTY_ARGUMENTS,
        source=_SOURCE_BY_ID["firmware.dmi_sysfs"],
        parser=parse_dmi_sysfs,
        input_mode=ToolInputMode.FILE_MAPPING,
        file_fields=(
            ("bios_vendor", "/sys/class/dmi/id/bios_vendor"),
            ("bios_version", "/sys/class/dmi/id/bios_version"),
            ("bios_date", "/sys/class/dmi/id/bios_date"),
        ),
        output_limit_bytes=32_000,
        supported_runtimes=_ALL_RUNTIME_KINDS,
    ),
    ToolDefinition(
        tool_id="hardware.firmware.smbios_inspect",
        description=(
            "Read BIOS and motherboard SMBIOS fields without unique identifiers."
        ),
        category=HardwareCategory.FIRMWARE,
        arguments_schema=_EMPTY_ARGUMENTS,
        source=_SOURCE_BY_ID["firmware.dmidecode"],
        parser=parse_dmidecode_firmware,
        input_mode=ToolInputMode.COMMAND_TEXT,
        timeout_seconds=5.0,
        output_limit_bytes=128_000,
        permission=PermissionRequirement.MAY_BE_RESTRICTED,
        supported_runtimes=_ALL_RUNTIME_KINDS,
    ),
    ToolDefinition(
        tool_id="hardware.runtime.inspect",
        description=(
            "Classify Linux, WSL or VM markers without verifying physical hardware."
        ),
        category=HardwareCategory.RUNTIME,
        arguments_schema=_EMPTY_ARGUMENTS,
        source=_SOURCE_BY_ID["runtime.markers"],
        parser=parse_runtime_environment,
        input_mode=ToolInputMode.RUNTIME_MARKERS,
        file_fields=(
            ("kernel_release", "/proc/sys/kernel/osrelease"),
            ("proc_version", "/proc/version"),
            ("sys_vendor", "/sys/class/dmi/id/sys_vendor"),
            ("product_name", "/sys/class/dmi/id/product_name"),
        ),
        output_limit_bytes=64_000,
        supported_runtimes=_ALL_RUNTIME_KINDS,
    ),
)


class ToolRegistry:
    def __init__(
        self,
        definitions: tuple[ToolDefinition, ...] = DEFAULT_TOOL_DEFINITIONS,
    ) -> None:
        tool_map: dict[str, ToolDefinition] = {}
        for definition in definitions:
            if definition.tool_id in tool_map:
                raise ValueError("tool identifiers must be unique")
            canonical_source = _SOURCE_BY_ID.get(definition.source.source_id)
            if canonical_source != definition.source:
                raise ValueError("tool source must be a registered immutable source")
            tool_map[definition.tool_id] = definition
        self._definitions = tuple(definitions)
        self._tool_map = MappingProxyType(tool_map)

    @property
    def definitions(self) -> tuple[ToolDefinition, ...]:
        return self._definitions

    def lookup(self, tool_id: str) -> ToolDefinition | None:
        return self._tool_map.get(tool_id)


DEFAULT_TOOL_REGISTRY = ToolRegistry()
