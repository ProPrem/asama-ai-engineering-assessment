from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from hardware_assistant.agent.contracts import (
    AgentError,
    AgentErrorCode,
    EvidenceReference,
)
from hardware_assistant.schemas.common import (
    HardwareCategory,
    HardwareErrorCategory,
    HardwareEvidence,
    RuntimeKind,
)
from hardware_assistant.schemas.cpu import CPUInfo
from hardware_assistant.schemas.firmware import FirmwareInfo
from hardware_assistant.schemas.gpu import GPUInventory
from hardware_assistant.schemas.memory import MemoryUsage
from hardware_assistant.schemas.ram import (
    MemoryModuleStatus,
    RamInventory,
)
from hardware_assistant.schemas.runtime import RuntimeEnvironment
from hardware_assistant.schemas.storage import StorageDevice, StorageInventory
from hardware_assistant.schemas.tools import ToolInvocationError, ToolResponse
from hardware_assistant.tools.registry import DEFAULT_TOOL_REGISTRY

_RAM_PATTERN = (
    r"\b(ram|dimms?|memory modules?|memory slots?|installed (?:physical )?memory|"
    r"memory (?:is )?installed)\b"
)
_STORAGE_PATTERN = r"\b(storage|disks?|drives?|ssds?|hdds?|nvme|sata|block devices?)\b"
_INTENT_PATTERNS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        r"\b(cpus?|processors?|cores?|threads?|architecture)\b",
        ("hardware.cpu.inspect",),
    ),
    (
        r"\b(memory|ram|dimms?|swap|meminfo|available memory|free memory)\b",
        ("hardware.memory.inspect",),
    ),
    (
        _RAM_PATTERN,
        (
            "hardware.ram.inspect",
            "hardware.runtime.inspect",
        ),
    ),
    (
        _STORAGE_PATTERN,
        ("hardware.storage.inspect",),
    ),
    (
        r"\b(gpu|graphics|video card|display adapter)\b",
        ("hardware.gpu.inspect",),
    ),
    (
        r"\b(motherboard|mainboard)\b",
        ("hardware.motherboard.inspect",),
    ),
    (
        r"\b(bios|firmware|smbios)\b",
        ("hardware.bios.inspect", "hardware.firmware.smbios_inspect"),
    ),
    (
        r"\b(runtime|wsl|linux|virtual machine|virtualized|vm)\b",
        ("hardware.runtime.inspect",),
    ),
)
_UPGRADE_PATTERN = re.compile(
    r"\b(upgrad(?:e[sd]?|ing|e?able|e?ability)|maximum capacity|per[- ]slot)\b",
    re.IGNORECASE,
)
_BROAD_HARDWARE_PATTERN = re.compile(
    r"\b(hardware|system specs|specifications|specs)\b",
    re.IGNORECASE,
)
_GENERIC_DEVICE_PATTERN = re.compile(r"\b(laptop|computer|pc|machine|system)\b", re.I)


@dataclass(frozen=True, slots=True)
class CollectedEvidence:
    reference: EvidenceReference
    response: ToolResponse


def required_tool_ids(question: str) -> tuple[str, ...]:
    lowered = question.casefold()
    ram_upgrade = _is_ram_upgrade(lowered)
    storage_upgrade = _is_storage_upgrade(lowered)
    selected: set[str] = set()
    for pattern, tool_ids in _INTENT_PATTERNS:
        if re.search(pattern, lowered):
            selected.update(tool_ids)
    if storage_upgrade and not ram_upgrade:
        selected.difference_update(
            {
                "hardware.motherboard.inspect",
                "hardware.bios.inspect",
                "hardware.firmware.smbios_inspect",
                "hardware.runtime.inspect",
            }
        )
    if ram_upgrade:
        selected.update(
            {
                "hardware.ram.inspect",
                "hardware.memory.inspect",
                "hardware.motherboard.inspect",
                "hardware.bios.inspect",
                "hardware.firmware.smbios_inspect",
                "hardware.runtime.inspect",
            }
        )
    if (
        not selected
        and not _UPGRADE_PATTERN.search(lowered)
        and (
            _BROAD_HARDWARE_PATTERN.search(lowered)
            or _GENERIC_DEVICE_PATTERN.search(lowered)
        )
    ):
        selected.update(
            definition.tool_id for definition in DEFAULT_TOOL_REGISTRY.definitions
        )
    return tuple(
        definition.tool_id
        for definition in DEFAULT_TOOL_REGISTRY.definitions
        if definition.tool_id in selected
    )


def _is_ram_upgrade(question: str) -> bool:
    return bool(
        _UPGRADE_PATTERN.search(question)
        and (re.search(_RAM_PATTERN, question) or re.search(r"\bmemory\b", question))
    )


def _is_storage_upgrade(question: str) -> bool:
    return bool(
        _UPGRADE_PATTERN.search(question) and re.search(_STORAGE_PATTERN, question)
    )


def compose_grounded_answer(
    *,
    question: str,
    evidence: tuple[CollectedEvidence, ...],
    required_ids: tuple[str, ...],
    missing_ids: tuple[str, ...],
    errors: tuple[AgentError, ...] = (),
) -> str:
    relevant = tuple(
        item for item in evidence if item.reference.tool_id in required_ids
    )
    lines: list[str] = []
    lines.extend(_question_summaries(question, relevant, required_ids))
    if not lines:
        if relevant:
            lines.append("The inspection returned no usable normalized evidence.")
        elif missing_ids:
            lines.append("No hardware inspection result was returned.")
        else:
            lines.append("No relevant normalized hardware evidence was collected.")

    lines.extend(_inspection_issues(errors, relevant))
    notes = _unique_notes(relevant)
    if notes:
        lines.append("Additional notes: " + " ".join(notes))

    if _has_hardware_data(relevant) and not _physical_hardware_verified(relevant):
        if not any(
            "physical" in line.casefold()
            and any(term in line.casefold() for term in ("verify", "verified"))
            for line in lines
        ):
            lines.append("Physical hardware has not been independently verified.")
    elif not _has_hardware_data(relevant):
        lines.append("Physical hardware was not assessed.")
    return "\n".join(lines)


def _question_summaries(
    question: str,
    evidence: tuple[CollectedEvidence, ...],
    required_ids: tuple[str, ...],
) -> list[str]:
    lowered = question.casefold()
    ram_upgrade = _is_ram_upgrade(lowered)
    storage_upgrade = _is_storage_upgrade(lowered)
    if ram_upgrade or storage_upgrade:
        summaries = [_upgradeability_answer(evidence)] if ram_upgrade else []
        if storage_upgrade:
            storage = _data_for(evidence, HardwareCategory.STORAGE)
            if isinstance(storage, StorageInventory):
                summaries.append(_storage_summary(storage, evidence))
            summaries.append(
                "Storage upgrade compatibility is unverified. The current evidence "
                "does not establish the physical connector, motherboard support, "
                "or an available slot."
            )
            if _runtime_kind(evidence) in {
                RuntimeKind.WSL2,
                RuntimeKind.VIRTUAL_MACHINE,
            }:
                summaries.append(
                    "Storage visible to this environment may be virtual and cannot "
                    "verify physical drive compatibility."
                )
        return summaries

    if "hardware.ram.inspect" in required_ids and re.search(
        r"\b(installed|modules?|slots?)\b", lowered
    ):
        ram = _data_for(evidence, HardwareCategory.MEMORY_MODULES)
        memory = _data_for(evidence, HardwareCategory.MEMORY)
        complete = isinstance(ram, RamInventory) and _has_complete_module_inventory(ram)
        comparison = re.search(r"\b(compare|versus|vs)\b", lowered)
        summaries = []
        if isinstance(memory, MemoryUsage) and (comparison or not complete):
            summaries.append(_memory_summary(question, memory, evidence))
        if isinstance(ram, RamInventory):
            summaries.append(_ram_summary(ram))
        if not complete:
            summaries.append("Physically installed RAM cannot be verified.")
        return summaries

    summaries: list[str] = []
    for tool_id in required_ids:
        definition = DEFAULT_TOOL_REGISTRY.lookup(tool_id)
        if definition is None:
            continue
        data = _data_for(evidence, definition.category)
        if data is None:
            continue
        if definition.category == HardwareCategory.CPU and isinstance(data, CPUInfo):
            summaries.append(_cpu_summary(question, data, evidence))
        elif definition.category == HardwareCategory.MEMORY and isinstance(
            data, MemoryUsage
        ):
            summaries.append(_memory_summary(question, data, evidence))
        elif definition.category == HardwareCategory.MEMORY_MODULES and isinstance(
            data, RamInventory
        ):
            summaries.append(_ram_summary(data))
        elif definition.category == HardwareCategory.STORAGE and isinstance(
            data, StorageInventory
        ):
            summaries.append(_storage_summary(data, evidence))
        elif definition.category == HardwareCategory.GPU and isinstance(
            data, GPUInventory
        ):
            summaries.append(_gpu_summary(data, evidence))
        elif definition.category == HardwareCategory.FIRMWARE and isinstance(
            data, FirmwareInfo
        ):
            summaries.append(_firmware_summary(data))
        elif definition.category == HardwareCategory.RUNTIME and isinstance(
            data, RuntimeEnvironment
        ):
            summaries.append(
                f"The inspected environment is classified as {data.kind.value}."
            )
    return list(dict.fromkeys(summaries))


def _data_for(
    evidence: tuple[CollectedEvidence, ...],
    category: HardwareCategory,
) -> Any | None:
    return next(
        (
            item.response.data
            for item in evidence
            if isinstance(item.response, HardwareEvidence)
            and item.response.category == category
            and item.response.data is not None
        ),
        None,
    )


def _runtime_kind(evidence: tuple[CollectedEvidence, ...]) -> RuntimeKind:
    runtime = _data_for(evidence, HardwareCategory.RUNTIME)
    if isinstance(runtime, RuntimeEnvironment):
        return runtime.kind
    return next(
        (
            item.reference.runtime
            for item in evidence
            if item.reference.runtime != RuntimeKind.UNKNOWN
        ),
        RuntimeKind.UNKNOWN,
    )


def _environment_name(evidence: tuple[CollectedEvidence, ...]) -> str:
    runtime = _runtime_kind(evidence)
    return {
        RuntimeKind.NATIVE_LINUX: "native Linux",
        RuntimeKind.WSL2: "WSL",
        RuntimeKind.VIRTUAL_MACHINE: "virtual-machine",
        RuntimeKind.UNKNOWN: "Linux",
    }[runtime]


def _cpu_summary(
    question: str,
    data: CPUInfo,
    evidence: tuple[CollectedEvidence, ...],
) -> str:
    environment = _environment_name(evidence)
    lowered = question.casefold()
    wants_cores = re.search(r"\b(core|cores)\b", lowered) is not None
    wants_architecture = "architecture" in lowered
    wants_model = any(term in lowered for term in ("model", "processor", "cpu"))
    if re.search(
        r"\blogical (?:processors?|cpus?|cores?|threads?)\b", lowered
    ) and not (wants_architecture or "model" in lowered or "physical" in lowered):
        if data.logical_processors is None:
            return "The logical processor count is unavailable."
        return (
            f"Your {environment} environment reports "
            f"{data.logical_processors} logical processors."
        )
    if wants_cores and not wants_architecture and not wants_model:
        if data.physical_cores is not None and data.logical_processors is not None:
            return (
                f"Your {environment} environment reports {data.physical_cores} CPU "
                f"cores and {data.logical_processors} logical processors."
            )
        if data.logical_processors is not None:
            return (
                f"Your {environment} environment reports "
                f"{data.logical_processors} logical processors; the CPU core count "
                "is unavailable."
            )
        if data.physical_cores is not None:
            return (
                f"Your {environment} environment reports {data.physical_cores} CPU "
                "cores; the logical processor count is unavailable."
            )
        return "The CPU core and logical processor counts are unavailable."
    if wants_architecture and wants_model:
        details = []
        if data.model is not None:
            details.append(f"CPU model {data.model}")
        if data.architecture is not None:
            details.append(f"architecture {data.architecture}")
        if details:
            return (
                f"Your {environment} environment reports "
                + " with ".join(details)
                + "."
            )
    if wants_architecture and not wants_model:
        if data.architecture is None:
            return "The CPU architecture was not reported by this inspection."
        return (
            f"Your {environment} environment reports CPU architecture "
            f"{data.architecture}."
        )
    if wants_model and not wants_architecture and not wants_cores:
        if data.model is not None:
            return f"Your {environment} environment reports CPU model {data.model}."
    if wants_cores:
        values = []
        if data.physical_cores is not None:
            values.append(f"{data.physical_cores} CPU cores")
        if data.logical_processors is not None:
            values.append(f"{data.logical_processors} logical processors")
        if not values:
            return "The CPU core and logical processor counts are unavailable."
        return f"Your {environment} environment reports " + " and ".join(values) + "."
    values = [
        f"model {data.model}" if data.model is not None else None,
        f"architecture {data.architecture}" if data.architecture is not None else None,
        f"{data.physical_cores} CPU cores" if data.physical_cores is not None else None,
        f"{data.logical_processors} logical processors"
        if data.logical_processors is not None
        else None,
    ]
    observed = [value for value in values if value is not None]
    return (
        f"Your {environment} environment reports " + ", ".join(observed) + "."
        if observed
        else "CPU details were not reported by this inspection."
    )


def _memory_summary(
    question: str,
    data: MemoryUsage,
    evidence: tuple[CollectedEvidence, ...],
) -> str:
    environment = _environment_name(evidence)
    lowered = question.casefold()
    if "available" in lowered and data.available_bytes is not None:
        answer = (
            f"Your {environment} environment currently reports "
            f"{_format_bytes(data.available_bytes)} of OS-visible available memory."
        )
        if data.total_bytes is not None:
            answer += f" Total OS-visible memory is {_format_bytes(data.total_bytes)}."
        return answer
    if "free" in lowered and data.free_bytes is not None:
        return (
            f"Your {environment} environment reports "
            f"{_format_bytes(data.free_bytes)} of OS-visible free memory."
        )
    if data.total_bytes is not None:
        return (
            f"Your {environment} environment can access "
            f"{_format_bytes(data.total_bytes)} of OS-visible RAM. Physically "
            "installed RAM cannot be verified from this reading."
        )
    if data.available_bytes is not None:
        return (
            f"Your {environment} environment reports "
            f"{_format_bytes(data.available_bytes)} of OS-visible available memory; "
            "the total is unavailable."
        )
    return "OS-visible memory totals were not reported by this inspection."


def _has_complete_module_inventory(data: RamInventory) -> bool:
    return (
        bool(data.modules)
        and all(module.status != MemoryModuleStatus.UNKNOWN for module in data.modules)
        and all(
            array.reported_device_count is None
            or sum(module.array_id == array.array_id for module in data.modules)
            == array.reported_device_count
            for array in data.arrays
        )
    )


def _ram_summary(data: RamInventory) -> str:
    installed = tuple(
        module
        for module in data.modules
        if module.status == MemoryModuleStatus.INSTALLED
    )
    details: list[str] = []
    if installed and _has_complete_module_inventory(data):
        total_bytes = sum(module.capacity_bytes or 0 for module in installed)
        details.append(
            f"SMBIOS reports {len(installed)} installed RAM module(s), totaling "
            f"{_format_bytes(total_bytes)}."
        )
    elif _has_complete_module_inventory(data) and all(
        module.status == MemoryModuleStatus.EMPTY for module in data.modules
    ):
        details.append("SMBIOS reports no installed RAM modules.")
    else:
        details.append("SMBIOS did not establish installed module details.")
    slots = [
        array.reported_device_count
        for array in data.arrays
        if array.reported_device_count is not None
    ]
    capacities = [
        array.reported_maximum_capacity_bytes
        for array in data.arrays
        if array.reported_maximum_capacity_bytes is not None
    ]
    details.append(
        f"SMBIOS reports {sum(slots)} memory slots."
        if slots
        else "The reported slot count is unavailable."
    )
    details.append(
        f"Firmware-reported maximum capacity is {_format_bytes(sum(capacities))}."
        if capacities
        else "Firmware-reported maximum capacity is unavailable."
    )
    return "\n".join(details)


def _upgradeability_answer(evidence: tuple[CollectedEvidence, ...]) -> str:
    runtime = _runtime_kind(evidence)
    if runtime == RuntimeKind.WSL2:
        return (
            "I cannot verify your laptop's physical RAM slots or maximum supported "
            "capacity from WSL. Native Linux or manufacturer specifications are "
            "needed."
        )
    if runtime in {RuntimeKind.VIRTUAL_MACHINE, RuntimeKind.UNKNOWN}:
        return (
            "I cannot verify physical RAM slots or maximum supported capacity from "
            "this runtime. Native Linux or manufacturer specifications are needed."
        )
    return (
        "The available evidence does not establish per-slot limits and module "
        "compatibility, so I cannot confirm RAM upgradeability."
    )


def _storage_summary(
    data: StorageInventory,
    evidence: tuple[CollectedEvidence, ...],
) -> str:
    devices = tuple(_flatten_devices(data.devices))
    if not devices:
        return "No storage devices were reported by this inspection."
    summaries = []
    for device in devices:
        details = [device.name, device.classification.value]
        if device.model is not None:
            details.append(device.model)
        if device.capacity_bytes is not None:
            details.append(_format_bytes(device.capacity_bytes))
        summaries.append(" ".join(details))
    return (
        f"Your {_environment_name(evidence)} environment reports "
        f"{len(devices)} storage device(s): " + "; ".join(summaries) + "."
    )


def _gpu_summary(
    data: GPUInventory,
    evidence: tuple[CollectedEvidence, ...],
) -> str:
    if not data.devices:
        return "No display controllers were reported by this inspection."
    devices = [
        " ".join(
            value
            for value in (item.vendor, item.model, item.controller_type.value)
            if value
        )
        for item in data.devices
    ]
    return (
        f"Your {_environment_name(evidence)} environment reports "
        f"{len(devices)} display controller(s): " + "; ".join(devices) + "."
    )


def _firmware_summary(data: FirmwareInfo) -> str:
    details: list[str] = []
    if data.motherboard is not None:
        values = (
            data.motherboard.manufacturer,
            data.motherboard.product_name,
            data.motherboard.version,
        )
        board = " ".join(value for value in values if value)
        if board:
            details.append(f"motherboard {board}")
    if data.bios is not None:
        values = (data.bios.vendor, data.bios.version, data.bios.release_date)
        bios = " ".join(value for value in values if value)
        if bios:
            details.append(f"BIOS {bios}")
    return (
        "Firmware reports " + "; ".join(details) + "."
        if details
        else "No motherboard or BIOS details were reported."
    )


def _inspection_issues(
    errors: tuple[AgentError, ...],
    evidence: tuple[CollectedEvidence, ...],
) -> list[str]:
    issues: list[str] = []
    reported_references: set[str] = set()
    for item in evidence:
        response_error = (
            item.response.error
            if isinstance(item.response, (HardwareEvidence, ToolInvocationError))
            else None
        )
        if response_error is None:
            continue
        reported_references.add(item.reference.reference_id)
        if (
            response_error.category
            == HardwareErrorCategory.UNAVAILABLE_HARDWARE_INFORMATION
        ):
            issues.append(
                "Hardware information was unavailable: " + response_error.message
            )
        else:
            issues.append(
                f"Inspection could not complete ({response_error.category.value}): "
                + response_error.message
            )

    for error in errors:
        if error.evidence_reference in reported_references:
            continue
        if error.code == AgentErrorCode.HARDWARE_EVIDENCE_UNAVAILABLE:
            if any(issue.endswith(error.message) for issue in issues):
                continue
        if error.code == AgentErrorCode.MISSING_REQUIRED_EVIDENCE:
            if any(
                issue.startswith(
                    (
                        "Hardware information was unavailable:",
                        "Inspection could not complete",
                    )
                )
                for issue in issues
            ):
                continue
            issues.append("Inspection was not dispatched: " + error.message)
        else:
            issues.append("Request issue: " + error.message)
    return list(dict.fromkeys(issues))


def _unique_notes(evidence: tuple[CollectedEvidence, ...]) -> list[str]:
    notes: list[str] = []
    for item in evidence:
        if not isinstance(item.response, HardwareEvidence):
            continue
        for warning in item.response.warnings:
            normalized = warning.casefold()
            if "physical hardware" in normalized or "physical laptop" in normalized:
                continue
            notes.append(warning)
    return list(dict.fromkeys(notes))


def _has_hardware_data(evidence: tuple[CollectedEvidence, ...]) -> bool:
    return any(
        isinstance(item.response, HardwareEvidence) and item.response.data is not None
        for item in evidence
    )


def _physical_hardware_verified(evidence: tuple[CollectedEvidence, ...]) -> bool:
    return any(
        isinstance(item.response, HardwareEvidence)
        and isinstance(item.response.data, RuntimeEnvironment)
        and item.response.data.physical_hardware_verified
        for item in evidence
    )


def _flatten_devices(devices: tuple[StorageDevice, ...]) -> list[StorageDevice]:
    flattened: list[StorageDevice] = []
    for device in devices:
        flattened.append(device)
        flattened.extend(_flatten_devices(device.children))
    return flattened


def _format_bytes(value: int) -> str:
    gib = value / (1024**3)
    return f"{gib:.2f} GiB"
