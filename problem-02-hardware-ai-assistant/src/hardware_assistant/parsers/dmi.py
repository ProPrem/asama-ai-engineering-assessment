from __future__ import annotations

import re
from dataclasses import dataclass

from hardware_assistant.parsers.common import MAX_RECORDS, normalize_text

_RECORD_HEADER = re.compile(r"^\s*Handle\s+(0x[0-9a-fA-F]+),\s+DMI type\s+(\d+)")
_SENSITIVE_FIELDS = {
    "serial number",
    "asset tag",
    "part number",
    "sku number",
    "uuid",
    "system uuid",
    "baseboard serial number",
    "chassis serial number",
}


@dataclass(frozen=True, slots=True)
class DMIRecord:
    record_type: int
    handle: str
    title: str
    fields: tuple[tuple[str, str], ...]


def split_dmi_records(raw: str) -> tuple[DMIRecord, ...]:
    records: list[DMIRecord] = []
    seen_handles: set[str] = set()
    current_handle: str | None = None
    current_type: int | None = None
    current_lines: list[str] = []

    def finish() -> None:
        if current_handle is None or current_type is None:
            return
        if current_handle in seen_handles:
            raise ValueError("dmidecode input contains a duplicate record handle")
        seen_handles.add(current_handle)
        title = next(
            (
                line.strip()
                for line in current_lines
                if line.strip() and ":" not in line
            ),
            "",
        )
        if not title:
            return
        fields: dict[str, str] = {}
        for line in current_lines:
            if ":" not in line:
                continue
            key, value = line.split(":", 1)
            normalized_key = key.strip().casefold()
            if normalized_key in _SENSITIVE_FIELDS:
                continue
            normalized_value = normalize_text(value, maximum_length=16_384) or ""
            if normalized_key in fields and fields[normalized_key] != normalized_value:
                raise ValueError(
                    "dmidecode record contains conflicting duplicate fields"
                )
            fields[normalized_key] = normalized_value
        records.append(
            DMIRecord(
                record_type=current_type,
                handle=current_handle,
                title=title,
                fields=tuple(fields.items()),
            )
        )
        if len(records) > MAX_RECORDS:
            raise OverflowError("dmidecode record limit exceeded")

    for line in raw.splitlines():
        match = _RECORD_HEADER.match(line)
        if match is not None:
            finish()
            current_handle = match.group(1).casefold()
            current_type = int(match.group(2))
            current_lines = []
        elif current_handle is not None:
            current_lines.append(line)
    finish()
    return tuple(records)
