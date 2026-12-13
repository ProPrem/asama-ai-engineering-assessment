from __future__ import annotations

import re

from pydantic import ValidationError

from hardware_assistant.parsers.common import (
    failure_payload,
    parse_non_negative_integer,
    validate_text_input,
)
from hardware_assistant.schemas.common import (
    EvidenceStatus,
    HardwareCategory,
    HardwareError,
    HardwareErrorCategory,
    HardwareEvidence,
)
from hardware_assistant.schemas.memory import MemoryMetricSemantics, MemoryUsage

FREE_SOURCE_ID = "memory.free_bytes"
MEMINFO_SOURCE_ID = "memory.proc_meminfo"

_MEMINFO_KEYS = {
    "MemTotal": "total_bytes",
    "MemFree": "free_bytes",
    "MemAvailable": "available_bytes",
    "SwapTotal": "swap_total_bytes",
    "SwapFree": "swap_free_bytes",
}


def _failure(source_id: str, error: HardwareError) -> HardwareEvidence[MemoryUsage]:
    return HardwareEvidence[MemoryUsage](
        **failure_payload(
            source_id=source_id,
            category=HardwareCategory.MEMORY,
            error=error,
        )
    )


def _make_memory_usage(values: dict[str, int | None]) -> MemoryUsage:
    total = values.get("total_bytes")
    available = values.get("available_bytes")
    swap_total = values.get("swap_total_bytes")
    swap_free = values.get("swap_free_bytes")
    used = values.get("used_bytes")
    swap_used = values.get("swap_used_bytes")
    used_semantics = MemoryMetricSemantics.UNAVAILABLE
    swap_used_semantics = MemoryMetricSemantics.UNAVAILABLE

    if used is not None:
        used_semantics = MemoryMetricSemantics.SOURCE_REPORTED
    elif total is not None and available is not None:
        if available > total:
            raise ValueError("available memory exceeds the reported total")
        used = total - available
        used_semantics = MemoryMetricSemantics.DERIVED_TOTAL_MINUS_AVAILABLE

    if swap_used is not None:
        swap_used_semantics = MemoryMetricSemantics.SOURCE_REPORTED
    elif swap_total is not None and swap_free is not None:
        if swap_free > swap_total:
            raise ValueError("free swap exceeds the reported total")
        swap_used = swap_total - swap_free
        swap_used_semantics = MemoryMetricSemantics.DERIVED_TOTAL_MINUS_FREE

    if total is not None and any(
        value is not None and value > total
        for value in (used, values.get("free_bytes"), available)
    ):
        raise ValueError("a memory metric exceeds the reported total")
    if swap_total is not None and any(
        value is not None and value > swap_total for value in (swap_used, swap_free)
    ):
        raise ValueError("a swap metric exceeds the reported total")

    return MemoryUsage(
        total_bytes=total,
        used_bytes=used,
        free_bytes=values.get("free_bytes"),
        available_bytes=available,
        swap_total_bytes=swap_total,
        swap_used_bytes=swap_used,
        swap_free_bytes=swap_free,
        used_semantics=used_semantics,
        swap_used_semantics=swap_used_semantics,
    )


def parse_free_bytes(
    raw: str,
    *,
    source_id: str = FREE_SOURCE_ID,
) -> HardwareEvidence[MemoryUsage]:
    input_error = validate_text_input(raw)
    if input_error is not None:
        return _failure(source_id, input_error)

    lines = [line.split() for line in raw.splitlines() if line.strip()]
    header_index = next(
        (
            index
            for index, row in enumerate(lines)
            if {"total", "used", "free"}.issubset({column.casefold() for column in row})
        ),
        None,
    )
    if header_index is None:
        return _failure(
            source_id,
            HardwareError(
                category=HardwareErrorCategory.MALFORMED_OUTPUT,
                message="The supplied free output has no recognized byte-unit header.",
            ),
        )

    header = [column.casefold() for column in lines[header_index]]
    values: dict[str, int | None] = {}
    warnings: list[str] = []
    row_names = {"mem": "memory", "swap": "swap"}
    seen_resources: set[str] = set()
    for row in lines[header_index + 1 :]:
        if not row:
            continue
        label = row[0].rstrip(":").casefold()
        if label not in row_names:
            continue
        resource = row_names[label]
        if resource in seen_resources:
            return _failure(
                source_id,
                HardwareError(
                    category=HardwareErrorCategory.MALFORMED_OUTPUT,
                    message="The supplied free output contains duplicate memory rows.",
                ),
            )
        seen_resources.add(resource)
        columns = row[1:]
        expected = 3 if resource == "swap" else len(header)
        if len(columns) != expected:
            return _failure(
                source_id,
                HardwareError(
                    category=HardwareErrorCategory.MALFORMED_OUTPUT,
                    message=(
                        f"The supplied free {resource} row has an unexpected "
                        "number of columns."
                    ),
                ),
            )
        row_header = header[:3] if resource == "swap" else header
        for column, value in zip(row_header, columns, strict=True):
            field = f"{resource}_{column.replace('/', '_')}"
            try:
                parsed = parse_non_negative_integer(value, field_name=field)
            except ValueError:
                return _failure(
                    source_id,
                    HardwareError(
                        category=HardwareErrorCategory.MALFORMED_OUTPUT,
                        message=(
                            "The supplied free output contains a non-integer "
                            "memory value."
                        ),
                    ),
                )
            if resource == "memory":
                field_map = {
                    "total": "total_bytes",
                    "used": "used_bytes",
                    "free": "free_bytes",
                    "available": "available_bytes",
                }
                if column in field_map:
                    values[field_map[column]] = parsed
            else:
                field_map = {
                    "total": "swap_total_bytes",
                    "used": "swap_used_bytes",
                    "free": "swap_free_bytes",
                }
                if column in field_map:
                    values[field_map[column]] = parsed

    if not values:
        return _failure(
            source_id,
            HardwareError(
                category=HardwareErrorCategory.UNAVAILABLE_HARDWARE_INFORMATION,
                message="The supplied free output contains no memory or swap rows.",
            ),
        )

    try:
        memory = _make_memory_usage(values)
    except (ValueError, ValidationError):
        return _failure(
            source_id,
            HardwareError(
                category=HardwareErrorCategory.MALFORMED_OUTPUT,
                message="The supplied free output contains invalid memory values.",
            ),
        )
    if memory.total_bytes is None:
        warnings.append("OS-visible memory total was not reported.")
    if memory.available_bytes is None:
        warnings.append("Available memory was not reported.")
    if memory.swap_total_bytes is None:
        warnings.append("Swap information was not reported.")
    return HardwareEvidence[MemoryUsage](
        source_id=source_id,
        category=HardwareCategory.MEMORY,
        data=memory,
        status=EvidenceStatus.PARTIAL if warnings else EvidenceStatus.SUCCESS,
        warnings=tuple(warnings),
    )


def parse_meminfo(
    raw: str,
    *,
    source_id: str = MEMINFO_SOURCE_ID,
) -> HardwareEvidence[MemoryUsage]:
    input_error = validate_text_input(
        raw,
    )
    if input_error is not None:
        return _failure(source_id, input_error)

    values: dict[str, int | None] = {}
    warnings: list[str] = []
    seen: set[str] = set()
    for line in raw.splitlines():
        if ":" not in line:
            if line.strip():
                warnings.append("Ignored a meminfo line without a field separator.")
            continue
        key, raw_value = line.split(":", 1)
        mapped = _MEMINFO_KEYS.get(key.strip())
        if mapped is None:
            continue
        if mapped in seen:
            return _failure(
                source_id,
                HardwareError(
                    category=HardwareErrorCategory.MALFORMED_OUTPUT,
                    message=(
                        "The supplied meminfo data contains duplicate memory fields."
                    ),
                ),
            )
        seen.add(mapped)
        match = re.fullmatch(r"\s*([0-9]+)\s+kB\s*", raw_value, flags=re.IGNORECASE)
        if match is None:
            return _failure(
                source_id,
                HardwareError(
                    category=HardwareErrorCategory.MALFORMED_OUTPUT,
                    message=(
                        "A recognized meminfo value does not use the "
                        "documented kB unit."
                    ),
                ),
            )
        kibibytes = parse_non_negative_integer(match.group(1), field_name=key)
        if kibibytes is None:
            values[mapped] = None
        else:
            values[mapped] = kibibytes * 1024

    if not values:
        return _failure(
            source_id,
            HardwareError(
                category=HardwareErrorCategory.UNAVAILABLE_HARDWARE_INFORMATION,
                message=(
                    "The supplied meminfo data contains no recognized memory fields."
                ),
            ),
        )

    try:
        memory = _make_memory_usage(values)
    except (ValueError, ValidationError):
        return _failure(
            source_id,
            HardwareError(
                category=HardwareErrorCategory.MALFORMED_OUTPUT,
                message="The supplied meminfo data contains invalid memory values.",
            ),
        )
    if memory.total_bytes is None:
        warnings.append("OS-visible memory total was not reported.")
    if memory.available_bytes is None:
        warnings.append("Available memory was not reported.")
    if memory.swap_total_bytes is None:
        warnings.append("Swap information was not reported.")
    return HardwareEvidence[MemoryUsage](
        source_id=source_id,
        category=HardwareCategory.MEMORY,
        data=memory,
        status=EvidenceStatus.PARTIAL if warnings else EvidenceStatus.SUCCESS,
        warnings=tuple(dict.fromkeys(warnings)),
    )
