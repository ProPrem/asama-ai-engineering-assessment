from __future__ import annotations

import json
import re
from decimal import Decimal, InvalidOperation

from pydantic import ValidationError

from hardware_assistant.parsers.common import (
    failure_payload,
    normalize_text,
    parse_non_negative_integer,
    reject_duplicate_json_keys,
    validate_text_input,
)
from hardware_assistant.schemas.common import (
    EvidenceStatus,
    HardwareCategory,
    HardwareError,
    HardwareErrorCategory,
    HardwareEvidence,
)
from hardware_assistant.schemas.cpu import CPUFrequency, CPUInfo

SOURCE_ID = "cpu.lscpu"

_ALIASES = {
    "architecture": "architecture",
    "vendor id": "vendor",
    "vendor": "vendor",
    "model name": "model",
    "cpu(s)": "logical_processors",
    "logical cpu(s)": "logical_processors",
    "core(s) per socket": "cores_per_socket",
    "socket(s)": "socket_count",
    "thread(s) per core": "threads_per_core",
    "cpu max mhz": "maximum_mhz",
    "cpu min mhz": "minimum_mhz",
    "cpu mhz": "current_mhz",
    "virtualization": "virtualization",
    "flags": "flags",
}
_VIRTUALIZATION_FLAGS = {"svm", "vmx", "vt-x", "amd-v"}
_NUMBER_PATTERN = re.compile(r"^[0-9]+(?:\.[0-9]+)?$")


def _failure(
    error: HardwareError,
    *,
    source_id: str = SOURCE_ID,
) -> HardwareEvidence[CPUInfo]:
    return HardwareEvidence[CPUInfo](
        **failure_payload(
            source_id=source_id,
            category=HardwareCategory.CPU,
            error=error,
        )
    )


def _extract_json_fields(payload: object) -> tuple[dict[str, str], list[str]]:
    if not isinstance(payload, dict):
        raise ValueError("lscpu JSON root must be an object")

    raw_rows = payload.get("lscpu")
    if raw_rows is None:
        raw_rows = payload
    if isinstance(raw_rows, dict):
        rows = [{"field": key, "data": value} for key, value in raw_rows.items()]
    elif isinstance(raw_rows, list):
        rows = raw_rows
    else:
        raise ValueError("lscpu JSON fields have an unsupported shape")

    fields: dict[str, str] = {}
    warnings: list[str] = []
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("lscpu JSON contains a non-object field")
        key = row.get("field")
        value = row.get("data")
        if key is None:
            if isinstance(raw_rows, dict):
                raise ValueError("lscpu JSON field name is missing")
            raise ValueError("lscpu JSON row is missing its field")
        key_text = normalize_text(key)
        if key_text is None:
            raise ValueError("lscpu JSON field name is empty")
        value_text = normalize_text(value, maximum_length=16_384)
        normalized_key = key_text.rstrip(":").strip().casefold()
        if normalized_key in fields:
            if fields[normalized_key] != (value_text or ""):
                raise ValueError("lscpu JSON contains conflicting duplicate fields")
            warnings.append("Duplicate lscpu fields were ignored.")
            continue
        fields[normalized_key] = value_text or ""
    return fields, warnings


def _extract_text_fields(raw: str) -> tuple[dict[str, str], list[str]]:
    fields: dict[str, str] = {}
    warnings: list[str] = []
    for line in raw.splitlines():
        if not line.strip():
            continue
        if ":" not in line:
            raise ValueError("lscpu text contains a line without a field separator")
        key, value = line.split(":", 1)
        key_text = normalize_text(key)
        if key_text is None:
            raise ValueError("lscpu field name is empty")
        value_text = normalize_text(value, maximum_length=16_384) or ""
        normalized_key = key_text.casefold()
        if normalized_key in fields:
            if fields[normalized_key] != value_text:
                raise ValueError("lscpu text contains conflicting duplicate fields")
            warnings.append("Duplicate lscpu fields were ignored.")
            continue
        fields[normalized_key] = value_text
    return fields, warnings


def _mhz_to_hz(value: str | None, *, field_name: str) -> int | None:
    if not value:
        return None
    normalized = value.strip()
    if normalized.casefold() in {"unknown", "n/a", "not available"}:
        return None
    if not _NUMBER_PATTERN.fullmatch(normalized):
        raise ValueError(f"{field_name} is not a valid frequency")
    try:
        result = Decimal(normalized) * Decimal(1_000_000)
    except InvalidOperation as error:
        raise ValueError(f"{field_name} is not a valid frequency") from error
    if result != result.to_integral_value() or result < 0:
        raise ValueError(f"{field_name} is outside the supported frequency range")
    return int(result)


def parse_cpu(raw: str, *, source_id: str = SOURCE_ID) -> HardwareEvidence[CPUInfo]:
    input_error = validate_text_input(
        raw,
    )
    if input_error is not None:
        return _failure(input_error, source_id=source_id)

    try:
        if raw.lstrip().startswith("{"):
            fields, warnings = _extract_json_fields(
                json.loads(raw, object_pairs_hook=reject_duplicate_json_keys)
            )
        else:
            fields, warnings = _extract_text_fields(raw)

        values: dict[str, str] = {}
        unknown_count = 0
        virtualization_evidence: list[str] = []
        flags = ""
        for field, value in fields.items():
            mapped = _ALIASES.get(field.rstrip(":").strip().casefold())
            if mapped is None:
                unknown_count += 1
                continue
            if mapped == "flags":
                flags = value
                continue
            if mapped == "virtualization":
                normalized = normalize_text(value)
                if normalized is not None:
                    virtualization_evidence.append(normalized)
                continue
            values[mapped] = value

        flag_tokens = set(re.split(r"[\s,]+", flags.casefold()))
        virtualization_evidence.extend(sorted(flag_tokens & _VIRTUALIZATION_FLAGS))

        socket_count = parse_non_negative_integer(
            values.get("socket_count"),
            field_name="socket count",
        )
        cores_per_socket = parse_non_negative_integer(
            values.get("cores_per_socket"),
            field_name="cores per socket",
        )
        logical_processors = parse_non_negative_integer(
            values.get("logical_processors"),
            field_name="logical processor count",
        )
        if socket_count == 0 or cores_per_socket == 0 or logical_processors == 0:
            raise ValueError("CPU topology counts must be greater than zero")

        physical_cores = (
            socket_count * cores_per_socket
            if socket_count is not None and cores_per_socket is not None
            else None
        )
        virtualization_supported: bool | None = None
        if "virtualization" in fields:
            virtualization_supported = bool(virtualization_evidence)
        elif virtualization_evidence:
            virtualization_supported = True

        frequency = CPUFrequency(
            minimum_hz=_mhz_to_hz(
                values.get("minimum_mhz"), field_name="minimum frequency"
            ),
            maximum_hz=_mhz_to_hz(
                values.get("maximum_mhz"), field_name="maximum frequency"
            ),
            current_hz=_mhz_to_hz(
                values.get("current_mhz"), field_name="current frequency"
            ),
        )
        threads_per_core = parse_non_negative_integer(
            values.get("threads_per_core"),
            field_name="threads per core",
        )
        has_recognized_value = any(
            normalize_text(values.get(field)) is not None
            for field in ("model", "vendor", "architecture")
        ) or any(
            value is not None
            for value in (
                socket_count,
                cores_per_socket,
                logical_processors,
                threads_per_core,
                frequency.minimum_hz,
                frequency.maximum_hz,
                frequency.current_hz,
                virtualization_supported,
            )
        )
        if not has_recognized_value:
            return _failure(
                HardwareError(
                    category=HardwareErrorCategory.UNAVAILABLE_HARDWARE_INFORMATION,
                    message="The supplied lscpu output contains no usable CPU values.",
                ),
                source_id=source_id,
            )
        cpu = CPUInfo(
            model=normalize_text(values.get("model")),
            vendor=normalize_text(values.get("vendor")),
            architecture=normalize_text(values.get("architecture")),
            physical_cores=physical_cores,
            logical_processors=logical_processors,
            socket_count=socket_count,
            cores_per_socket=cores_per_socket,
            threads_per_core=threads_per_core,
            frequency=frequency
            if any(
                item is not None
                for item in (
                    frequency.minimum_hz,
                    frequency.maximum_hz,
                    frequency.current_hz,
                )
            )
            else None,
            virtualization_supported=virtualization_supported,
            virtualization_evidence=tuple(dict.fromkeys(virtualization_evidence)),
        )
    except (
        json.JSONDecodeError,
        ValueError,
        TypeError,
        ValidationError,
        RecursionError,
    ):
        return _failure(
            HardwareError(
                category=HardwareErrorCategory.MALFORMED_OUTPUT,
                message="The supplied lscpu output could not be normalized.",
            ),
            source_id=source_id,
        )

    if unknown_count:
        warnings.append(f"Ignored {unknown_count} unrecognized lscpu field(s).")
    if cpu.model is None:
        warnings.append("Processor model was not reported.")
    if cpu.physical_cores is None or cpu.logical_processors is None:
        warnings.append("CPU topology is incomplete.")

    return HardwareEvidence[CPUInfo](
        source_id=source_id,
        category=HardwareCategory.CPU,
        data=cpu,
        status=EvidenceStatus.PARTIAL if warnings else EvidenceStatus.SUCCESS,
        warnings=tuple(dict.fromkeys(warnings)),
    )
