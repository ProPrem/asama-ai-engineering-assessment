from __future__ import annotations

import re

from pydantic import ValidationError

from hardware_assistant.parsers.common import (
    MAX_RECORDS,
    failure_payload,
    normalize_text,
    validate_text_input,
)
from hardware_assistant.schemas.common import (
    EvidenceStatus,
    HardwareCategory,
    HardwareError,
    HardwareErrorCategory,
    HardwareEvidence,
)
from hardware_assistant.schemas.gpu import (
    GPUControllerType,
    GPUInfo,
    GPUInventory,
)

SOURCE_ID = "gpu.lspci_vmm"
_PCI_ID_SUFFIX = re.compile(r"\s+\[([0-9a-fA-F]{4})\]\s*$")
_PCI_ADDRESS = re.compile(r"^(?:[0-9a-fA-F]{4}:)?[0-9a-fA-F]{2}:[0-9a-fA-F]{2}\.[0-7]$")
_KNOWN_TAGS = {
    "slot",
    "class",
    "vendor",
    "device",
    "svendor",
    "sdevice",
    "rev",
    "progif",
    "driver",
    "module",
    "physlot",
    "numanode",
    "iommugroup",
}


def _failure(
    error: HardwareError,
    *,
    source_id: str = SOURCE_ID,
) -> HardwareEvidence[GPUInventory]:
    return HardwareEvidence[GPUInventory](
        **failure_payload(
            source_id=source_id,
            category=HardwareCategory.GPU,
            error=error,
        )
    )


def _tag_value(value: str) -> tuple[str | None, str | None]:
    normalized = normalize_text(value)
    if normalized is None:
        return None, None
    match = _PCI_ID_SUFFIX.search(normalized)
    if match is None:
        return normalized, None
    return normalized[: match.start()].strip() or None, match.group(1).casefold()


def _controller_type(
    class_name: str | None, class_code: str | None
) -> GPUControllerType:
    if class_code == "0300":
        return GPUControllerType.VGA
    if class_code == "0302":
        return GPUControllerType.THREE_D
    if class_code and class_code.startswith("03"):
        return GPUControllerType.DISPLAY
    normalized = class_name.casefold() if class_name else ""
    if "vga" in normalized:
        return GPUControllerType.VGA
    if "3d" in normalized:
        return GPUControllerType.THREE_D
    if "display" in normalized:
        return GPUControllerType.DISPLAY
    return GPUControllerType.UNKNOWN


def parse_lspci_vmm(
    raw: str,
    *,
    source_id: str = SOURCE_ID,
) -> HardwareEvidence[GPUInventory]:
    input_error = validate_text_input(raw)
    if input_error is not None:
        return _failure(input_error, source_id=source_id)

    records: list[dict[str, str]] = []
    current: dict[str, str] = {}
    warnings: list[str] = []
    try:
        for line in raw.splitlines() + [""]:
            if not line.strip():
                if current:
                    records.append(current)
                    current = {}
                    if len(records) > MAX_RECORDS:
                        raise OverflowError("lspci record limit exceeded")
                continue
            if "\t" in line:
                key, value = line.split("\t", 1)
            elif ":" in line:
                key, value = line.split(":", 1)
            else:
                raise ValueError("lspci machine-readable line has no tag separator")
            key = key.strip()
            normalized_key = key.rstrip(":").casefold()
            if not key or normalized_key in current:
                raise ValueError("lspci record contains a duplicate or empty tag")
            current[normalized_key] = value.strip()

        devices: list[GPUInfo] = []
        for record in records:
            class_name, class_code = _tag_value(record.get("class", ""))
            controller_type = _controller_type(class_name, class_code)
            if controller_type == GPUControllerType.UNKNOWN:
                continue
            address, _ = _tag_value(record.get("slot", ""))
            if address is not None and not _PCI_ADDRESS.fullmatch(address):
                raise ValueError("lspci slot has an invalid PCI address")
            vendor, _ = _tag_value(record.get("vendor", ""))
            model, _ = _tag_value(record.get("device", ""))
            devices.append(
                GPUInfo(
                    vendor=vendor,
                    model=model,
                    pci_class=class_name,
                    pci_class_code=class_code,
                    pci_address=address,
                    controller_type=controller_type,
                )
            )
            unknown = set(record) - _KNOWN_TAGS
            if unknown:
                warnings.append(
                    "Unrecognized lspci machine-readable tags were ignored."
                )
            if vendor is None or model is None:
                warnings.append(
                    "A display controller has incomplete vendor or model information."
                )

        inventory = GPUInventory(devices=tuple(devices))
    except OverflowError:
        return _failure(
            HardwareError(
                category=HardwareErrorCategory.OUTPUT_LIMIT_EXCEEDED,
                message="The supplied lspci output contains too many device records.",
            ),
            source_id=source_id,
        )
    except (ValueError, TypeError, ValidationError):
        return _failure(
            HardwareError(
                category=HardwareErrorCategory.MALFORMED_OUTPUT,
                message=(
                    "The supplied lspci machine-readable output could not be "
                    "normalized."
                ),
            ),
            source_id=source_id,
        )

    if not devices:
        return _failure(
            HardwareError(
                category=HardwareErrorCategory.UNAVAILABLE_HARDWARE_INFORMATION,
                message=(
                    "The supplied lspci output contains no recognized display "
                    "controllers."
                ),
            ),
            source_id=source_id,
        )
    return HardwareEvidence[GPUInventory](
        source_id=source_id,
        category=HardwareCategory.GPU,
        data=inventory,
        status=EvidenceStatus.PARTIAL if warnings else EvidenceStatus.SUCCESS,
        warnings=tuple(dict.fromkeys(warnings)),
    )
