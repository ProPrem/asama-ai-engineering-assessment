from __future__ import annotations

from typing import Any

from hardware_assistant.schemas.common import (
    EvidenceStatus,
    HardwareCategory,
    HardwareError,
    HardwareErrorCategory,
)

MAX_INPUT_CHARS = 1_000_000
MAX_RECORDS = 2_048
MAX_TREE_DEPTH = 32

_PLACEHOLDERS = {
    "",
    "n/a",
    "na",
    "none",
    "not available",
    "not specified",
    "unknown",
    "undefined",
    "to be filled by o.e.m.",
    "to be filled by oem",
}


def validate_text_input(
    raw: object,
) -> HardwareError | None:
    if not isinstance(raw, str):
        return HardwareError(
            category=HardwareErrorCategory.MALFORMED_OUTPUT,
            message="Parser input must be text.",
        )
    if len(raw) > MAX_INPUT_CHARS:
        return HardwareError(
            category=HardwareErrorCategory.OUTPUT_LIMIT_EXCEEDED,
            message="Parser input exceeded the one-megacharacter limit.",
        )
    if any(ord(char) < 32 and char not in "\r\n\t" for char in raw) or "\x7f" in raw:
        return HardwareError(
            category=HardwareErrorCategory.MALFORMED_OUTPUT,
            message="Parser input contains unsupported control characters.",
        )
    return None


def normalize_text(value: object, *, maximum_length: int = 256) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("text value has an unsupported type")
    normalized = value.strip()
    if len(normalized) > maximum_length:
        raise ValueError("text value exceeds the field length limit")
    if any(ord(char) < 32 for char in normalized) or "\x7f" in normalized:
        raise ValueError("text value contains control characters")
    if normalized.casefold() in _PLACEHOLDERS:
        return None
    return normalized or None


def parse_non_negative_integer(value: object, *, field_name: str) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool):
        raise ValueError(f"{field_name} is not an integer")
    if isinstance(value, int):
        parsed = value
    elif isinstance(value, str):
        normalized = value.strip()
        if normalized.casefold() in _PLACEHOLDERS:
            return None
        if not normalized.isascii() or not normalized.isdecimal():
            raise ValueError(f"{field_name} is not a non-negative integer")
        parsed = int(normalized)
    else:
        raise ValueError(f"{field_name} is not an integer")
    if parsed < 0 or parsed > 2**64 - 1:
        raise ValueError(f"{field_name} is outside the supported integer range")
    return parsed


def reject_duplicate_json_keys(
    pairs: list[tuple[str, Any]],
) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("JSON object contains a duplicate field")
        result[key] = value
    return result


def failure_status(error: HardwareError) -> EvidenceStatus:
    if error.category in {
        HardwareErrorCategory.MISSING_UTILITY,
        HardwareErrorCategory.UNTRUSTED_EXECUTABLE,
        HardwareErrorCategory.PERMISSION_DENIED,
        HardwareErrorCategory.EXECUTION_TIMEOUT,
        HardwareErrorCategory.EXECUTION_FAILED,
        HardwareErrorCategory.NON_ZERO_EXIT,
        HardwareErrorCategory.MISSING_APPROVED_FILE,
        HardwareErrorCategory.UNTRUSTED_FILE_SOURCE,
        HardwareErrorCategory.UNAVAILABLE_HARDWARE_INFORMATION,
    }:
        return EvidenceStatus.UNAVAILABLE
    if error.category in {
        HardwareErrorCategory.UNSUPPORTED_OPERATING_SYSTEM,
        HardwareErrorCategory.UNSUPPORTED_RUNTIME,
    }:
        return EvidenceStatus.UNSUPPORTED
    return EvidenceStatus.MALFORMED


def failure_payload(
    *,
    source_id: str,
    category: HardwareCategory,
    error: HardwareError,
) -> dict[str, Any]:
    return {
        "source_id": source_id,
        "category": category,
        "data": None,
        "status": failure_status(error),
        "error": error,
    }


def permission_error_from_text(raw: str) -> HardwareError | None:
    lowered = raw.casefold()
    if "permission denied" in lowered or "operation not permitted" in lowered:
        return HardwareError(
            category=HardwareErrorCategory.PERMISSION_DENIED,
            message=(
                "The supplied fixture reports permission-limited hardware information."
            ),
        )
    return None


def make_warnings(*items: str | None) -> tuple[str, ...]:
    return tuple(item for item in items if item)
