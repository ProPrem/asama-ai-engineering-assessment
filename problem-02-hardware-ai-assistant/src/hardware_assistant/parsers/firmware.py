from __future__ import annotations

from collections.abc import Mapping

from pydantic import ValidationError

from hardware_assistant.parsers.common import (
    MAX_INPUT_CHARS,
    failure_payload,
    normalize_text,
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
from hardware_assistant.schemas.firmware import BIOSInfo, FirmwareInfo, MotherboardInfo

DMIDECODE_SOURCE_ID = "firmware.dmidecode"
DMI_SYSFS_SOURCE_ID = "firmware.dmi_sysfs"
_BOARD_FIELDS = ("manufacturer", "product_name", "version")
_BIOS_FIELDS = ("vendor", "version", "release_date")
_SYSFS_FIELDS = {
    "board_vendor": ("motherboard", "manufacturer"),
    "board_name": ("motherboard", "product_name"),
    "board_version": ("motherboard", "version"),
    "bios_vendor": ("bios", "vendor"),
    "bios_version": ("bios", "version"),
    "bios_date": ("bios", "release_date"),
}
_SENSITIVE_SYSFS_FIELDS = {
    "board_serial",
    "product_serial",
    "product_uuid",
    "chassis_serial",
    "chassis_asset_tag",
}


def _failure(
    error: HardwareError,
    *,
    source_id: str,
) -> HardwareEvidence[FirmwareInfo]:
    return HardwareEvidence[FirmwareInfo](
        **failure_payload(
            source_id=source_id,
            category=HardwareCategory.FIRMWARE,
            error=error,
        )
    )


def _has_values(model: MotherboardInfo | BIOSInfo) -> bool:
    return any(value is not None for value in model.model_dump().values())


def parse_dmidecode_firmware(
    raw: str,
    *,
    source_id: str = DMIDECODE_SOURCE_ID,
) -> HardwareEvidence[FirmwareInfo]:
    input_error = validate_text_input(raw)
    if input_error is not None:
        return _failure(input_error, source_id=source_id)
    permission_error = permission_error_from_text(raw)
    if permission_error is not None:
        return _failure(permission_error, source_id=source_id)

    warnings: list[str] = []
    try:
        records = split_dmi_records(raw)
        board_records = [
            dict(record.fields) for record in records if record.record_type == 2
        ]
        bios_records = [
            dict(record.fields) for record in records if record.record_type == 0
        ]
        board: MotherboardInfo | None = None
        bios: BIOSInfo | None = None

        if board_records:
            fields = board_records[0]
            board = MotherboardInfo(
                manufacturer=normalize_text(fields.get("manufacturer")),
                product_name=normalize_text(fields.get("product name")),
                version=normalize_text(fields.get("version")),
            )
            if len(board_records) > 1:
                warnings.append(
                    "Multiple baseboard records were supplied; "
                    "only the first was normalized."
                )
            if not _has_values(board):
                board = None
        if bios_records:
            fields = bios_records[0]
            bios = BIOSInfo(
                vendor=normalize_text(fields.get("vendor")),
                version=normalize_text(fields.get("version")),
                release_date=normalize_text(fields.get("release date")),
            )
            if len(bios_records) > 1:
                warnings.append(
                    "Multiple BIOS records were supplied; "
                    "only the first was normalized."
                )
            if not _has_values(bios):
                bios = None
        if board is None and bios is None:
            return _failure(
                HardwareError(
                    category=HardwareErrorCategory.UNAVAILABLE_HARDWARE_INFORMATION,
                    message=(
                        "The supplied dmidecode text contains no usable BIOS "
                        "or baseboard fields."
                    ),
                ),
                source_id=source_id,
            )

        firmware = FirmwareInfo(motherboard=board, bios=bios)
        if board is not None and any(
            getattr(board, field) is None for field in _BOARD_FIELDS
        ):
            warnings.append("Some motherboard fields were not reported.")
        if bios is not None and any(
            getattr(bios, field) is None for field in _BIOS_FIELDS
        ):
            warnings.append("Some BIOS fields were not reported.")
    except OverflowError:
        return _failure(
            HardwareError(
                category=HardwareErrorCategory.OUTPUT_LIMIT_EXCEEDED,
                message="The supplied dmidecode text contains too many records.",
            ),
            source_id=source_id,
        )
    except (ValueError, TypeError, ValidationError):
        return _failure(
            HardwareError(
                category=HardwareErrorCategory.MALFORMED_OUTPUT,
                message=(
                    "The supplied dmidecode firmware records could not be normalized."
                ),
            ),
            source_id=source_id,
        )

    return HardwareEvidence[FirmwareInfo](
        source_id=source_id,
        category=HardwareCategory.FIRMWARE,
        data=firmware,
        status=EvidenceStatus.PARTIAL if warnings else EvidenceStatus.SUCCESS,
        warnings=tuple(dict.fromkeys(warnings)),
    )


def parse_dmi_sysfs(
    values: Mapping[str, str],
    *,
    source_id: str = DMI_SYSFS_SOURCE_ID,
) -> HardwareEvidence[FirmwareInfo]:
    if not isinstance(values, Mapping):
        return _failure(
            HardwareError(
                category=HardwareErrorCategory.MALFORMED_OUTPUT,
                message=(
                    "DMI sysfs parser input must be a mapping of approved field values."
                ),
            ),
            source_id=source_id,
        )
    if len(values) > 64 or any(
        not isinstance(key, str) or not isinstance(value, str)
        for key, value in values.items()
    ):
        return _failure(
            HardwareError(
                category=HardwareErrorCategory.MALFORMED_OUTPUT,
                message="DMI sysfs field names and values must be text.",
            ),
            source_id=source_id,
        )
    if sum(len(key) + len(value) for key, value in values.items()) > MAX_INPUT_CHARS:
        return _failure(
            HardwareError(
                category=HardwareErrorCategory.OUTPUT_LIMIT_EXCEEDED,
                message="DMI sysfs parser input exceeds its size limit.",
            ),
            source_id=source_id,
        )

    warnings: list[str] = []
    fields: dict[str, str | None] = {}
    for key, value in values.items():
        if not isinstance(key, str):
            return _failure(
                HardwareError(
                    category=HardwareErrorCategory.MALFORMED_OUTPUT,
                    message="DMI sysfs field names must be text.",
                ),
                source_id=source_id,
            )
        normalized_key = key.strip().casefold()
        if normalized_key in _SENSITIVE_SYSFS_FIELDS:
            continue
        if normalized_key not in _SYSFS_FIELDS:
            warnings.append("Unapproved or unrecognized DMI sysfs fields were ignored.")
            continue
        try:
            fields[normalized_key] = normalize_text(value)
        except ValueError:
            return _failure(
                HardwareError(
                    category=HardwareErrorCategory.MALFORMED_OUTPUT,
                    message="A DMI sysfs field contains invalid text.",
                ),
                source_id=source_id,
            )

    board = MotherboardInfo(
        manufacturer=fields.get("board_vendor"),
        product_name=fields.get("board_name"),
        version=fields.get("board_version"),
    )
    bios = BIOSInfo(
        vendor=fields.get("bios_vendor"),
        version=fields.get("bios_version"),
        release_date=fields.get("bios_date"),
    )
    motherboard = board if _has_values(board) else None
    bios_info = bios if _has_values(bios) else None
    if motherboard is None and bios_info is None:
        return _failure(
            HardwareError(
                category=HardwareErrorCategory.UNAVAILABLE_HARDWARE_INFORMATION,
                message="No usable approved DMI sysfs fields were supplied.",
            ),
            source_id=source_id,
        )
    try:
        firmware = FirmwareInfo(motherboard=motherboard, bios=bios_info)
    except ValidationError:
        return _failure(
            HardwareError(
                category=HardwareErrorCategory.MALFORMED_OUTPUT,
                message="The supplied DMI sysfs fields could not be normalized.",
            ),
            source_id=source_id,
        )

    if motherboard is not None and any(
        getattr(motherboard, field) is None
        for field in ("manufacturer", "product_name", "version")
    ):
        warnings.append("Some motherboard fields were not supplied.")
    if bios_info is not None and any(
        getattr(bios_info, field) is None
        for field in ("vendor", "version", "release_date")
    ):
        warnings.append("Some BIOS fields were not supplied.")
    return HardwareEvidence[FirmwareInfo](
        source_id=source_id,
        category=HardwareCategory.FIRMWARE,
        data=firmware,
        status=EvidenceStatus.PARTIAL if warnings else EvidenceStatus.SUCCESS,
        warnings=tuple(dict.fromkeys(warnings)),
    )
