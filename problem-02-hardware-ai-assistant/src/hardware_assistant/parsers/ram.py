from __future__ import annotations

import re

from pydantic import ValidationError

from hardware_assistant.parsers.common import (
    failure_payload,
    normalize_text,
    parse_non_negative_integer,
    permission_error_from_text,
    validate_text_input,
)
from hardware_assistant.parsers.dmi import split_dmi_records
from hardware_assistant.schemas.common import (
    EvidenceStatus,
    HardwareCategory,
    HardwareError,
    HardwareErrorCategory,
    HardwareEvidence,
)
from hardware_assistant.schemas.ram import (
    MemoryArray,
    MemoryModule,
    MemoryModuleStatus,
    RamInventory,
)

SOURCE_ID = "ram.dmidecode"
_CAPACITY = re.compile(
    r"^\s*([0-9]+(?:\.[0-9]+)?)\s*(bytes?|B|kB|KB|KiB|MB|MiB|GB|GiB|TB|TiB)\s*$",
    flags=re.IGNORECASE,
)
_SPEED = re.compile(r"^\s*([0-9]+)\s*(MT/s)\s*$", flags=re.IGNORECASE)
_SENSITIVE_FIELDS = {"serial number", "asset tag", "part number", "sku number"}
_ARRAY_FIELDS = {
    "location",
    "use",
    "maximum capacity",
    "extended maximum capacity",
    "number of devices",
    "error correction type",
}
_MODULE_FIELDS = {
    "array handle",
    "locator",
    "bank locator",
    "size",
    "type",
    "form factor",
    "speed",
    "configured memory speed",
    "configured clock speed",
    "manufacturer",
}


def _failure(
    error: HardwareError,
    *,
    source_id: str = SOURCE_ID,
) -> HardwareEvidence[RamInventory]:
    return HardwareEvidence[RamInventory](
        **failure_payload(
            source_id=source_id,
            category=HardwareCategory.MEMORY_MODULES,
            error=error,
        )
    )


def _capacity_bytes(value: str | None, *, field_name: str) -> int | None:
    if value is None:
        return None
    normalized = value.strip()
    if normalized.casefold() in {"unknown", "not specified", "not installed"}:
        return None
    match = _CAPACITY.fullmatch(normalized)
    if match is None:
        raise ValueError(f"{field_name} has an unsupported capacity format")
    number = parse_non_negative_integer(
        match.group(1).split(".", 1)[0], field_name=field_name
    )
    if number is None:
        return None
    if "." in match.group(1):
        raise ValueError(f"{field_name} must be an integer quantity")
    unit = match.group(2).casefold()
    multipliers = {
        "b": 1,
        "byte": 1,
        "bytes": 1,
        "kb": 1024,
        "kib": 1024,
        "mb": 1024**2,
        "mib": 1024**2,
        "gb": 1024**3,
        "gib": 1024**3,
        "tb": 1024**4,
        "tib": 1024**4,
    }
    return number * multipliers[unit]


def _speed_mts(value: str | None) -> int | None:
    if value is None:
        return None
    normalized = value.strip()
    if normalized.casefold() in {"unknown", "not specified", "not available"}:
        return None
    match = _SPEED.fullmatch(normalized)
    if match is None:
        raise ValueError("memory speed does not use MT/s")
    speed = parse_non_negative_integer(match.group(1), field_name="memory speed")
    return speed or None


def _array_id_for_handle(index: int) -> str:
    return f"array-{index + 1}"


def parse_dmidecode_memory(
    raw: str,
    *,
    source_id: str = SOURCE_ID,
) -> HardwareEvidence[RamInventory]:
    input_error = validate_text_input(raw)
    if input_error is not None:
        return _failure(input_error, source_id=source_id)
    permission_error = permission_error_from_text(raw)
    if permission_error is not None:
        return _failure(permission_error, source_id=source_id)

    try:
        records = split_dmi_records(raw)
        array_records = [
            (record.handle, dict(record.fields))
            for record in records
            if record.record_type == 16
        ]
        module_records = [
            (record.handle, dict(record.fields))
            for record in records
            if record.record_type == 17
        ]
        if not array_records and not module_records:
            return _failure(
                HardwareError(
                    category=HardwareErrorCategory.UNAVAILABLE_HARDWARE_INFORMATION,
                    message=(
                        "The supplied dmidecode text contains no Type 16 or "
                        "Type 17 records."
                    ),
                ),
                source_id=source_id,
            )

        arrays: list[MemoryArray] = []
        handle_to_array_id: dict[str, str] = {}
        warnings: list[str] = []
        for index, (handle, fields) in enumerate(array_records):
            array_id = _array_id_for_handle(index)
            handle_to_array_id[handle] = array_id
            extended = fields.get("extended maximum capacity")
            maximum = fields.get("maximum capacity")
            capacity_source = None
            capacity_bytes = None
            if extended and extended.casefold() not in {"unknown", "not provided"}:
                capacity_bytes = _capacity_bytes(
                    extended,
                    field_name="extended maximum capacity",
                )
                capacity_source = "extended maximum capacity"
            elif maximum and maximum.casefold() not in {"unknown", "not provided"}:
                capacity_bytes = _capacity_bytes(maximum, field_name="maximum capacity")
                capacity_source = "maximum capacity"
            count = parse_non_negative_integer(
                fields.get("number of devices"),
                field_name="reported memory device count",
            )
            arrays.append(
                MemoryArray(
                    array_id=array_id,
                    reported_maximum_capacity_bytes=capacity_bytes,
                    maximum_capacity_source=capacity_source,
                    reported_device_count=count,
                    location=normalize_text(fields.get("location")),
                    use=normalize_text(fields.get("use")),
                    error_correction=normalize_text(
                        fields.get("error correction type")
                    ),
                )
            )
            if capacity_bytes is None:
                warnings.append(
                    "A physical memory array has no reported maximum capacity."
                )
            if count is None:
                warnings.append("A physical memory array has no reported device count.")
            unknown = set(fields) - _ARRAY_FIELDS
            unknown -= _SENSITIVE_FIELDS
            if unknown:
                warnings.append("Unrecognized Type 16 fields were ignored.")

        modules: list[MemoryModule] = []
        for _, fields in module_records:
            raw_size = fields.get("size")
            if raw_size is None or raw_size.casefold() in {
                "unknown",
                "not specified",
                "not installed",
            }:
                status = MemoryModuleStatus.UNKNOWN
                capacity = None
                warnings.append(
                    "A memory device has an unknown installed status or capacity."
                )
            elif raw_size.casefold() in {"no module installed", "no module"}:
                status = MemoryModuleStatus.EMPTY
                capacity = None
            else:
                capacity = _capacity_bytes(raw_size, field_name="memory module size")
                if capacity is None or capacity == 0:
                    status = MemoryModuleStatus.UNKNOWN
                    capacity = None
                    warnings.append("A memory device reports no usable capacity value.")
                else:
                    status = MemoryModuleStatus.INSTALLED

            array_handle = fields.get("array handle", "").casefold()
            modules.append(
                MemoryModule(
                    array_id=handle_to_array_id.get(array_handle),
                    device_locator=normalize_text(fields.get("locator")),
                    bank_locator=normalize_text(fields.get("bank locator")),
                    status=status,
                    capacity_bytes=capacity,
                    memory_type=normalize_text(fields.get("type")),
                    form_factor=normalize_text(fields.get("form factor")),
                    configured_speed_mts=_speed_mts(
                        fields.get("configured memory speed")
                        or fields.get("configured clock speed")
                    ),
                    reported_speed_mts=_speed_mts(fields.get("speed")),
                    manufacturer=normalize_text(fields.get("manufacturer")),
                )
            )
            if array_handle and array_handle not in handle_to_array_id:
                warnings.append(
                    "A memory device references an array not present in the input."
                )
            unknown = set(fields) - _MODULE_FIELDS
            unknown -= _SENSITIVE_FIELDS
            if unknown:
                warnings.append("Unrecognized Type 17 fields were ignored.")

        inventory = RamInventory(arrays=tuple(arrays), modules=tuple(modules))
    except OverflowError:
        return _failure(
            HardwareError(
                category=HardwareErrorCategory.OUTPUT_LIMIT_EXCEEDED,
                message="The supplied dmidecode text contains too many memory records.",
            ),
            source_id=source_id,
        )
    except (ValueError, TypeError, ValidationError):
        return _failure(
            HardwareError(
                category=HardwareErrorCategory.MALFORMED_OUTPUT,
                message=(
                    "The supplied dmidecode memory records could not be normalized."
                ),
            ),
            source_id=source_id,
        )

    if not arrays:
        warnings.append("No physical memory array capacity information was supplied.")
    if not modules:
        warnings.append("No physical memory module records were supplied.")
    return HardwareEvidence[RamInventory](
        source_id=source_id,
        category=HardwareCategory.MEMORY_MODULES,
        data=inventory,
        status=EvidenceStatus.PARTIAL if warnings else EvidenceStatus.SUCCESS,
        warnings=tuple(dict.fromkeys(warnings)),
    )
