from __future__ import annotations

import json
import re
from typing import Any

from pydantic import ValidationError

from hardware_assistant.parsers.common import (
    MAX_RECORDS,
    MAX_TREE_DEPTH,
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
from hardware_assistant.schemas.storage import (
    StorageClassification,
    StorageDevice,
    StorageDeviceKind,
    StorageInventory,
)

SOURCE_ID = "storage.lsblk_json"
_NVME_DISK_NAME = re.compile(r"^nvme[0-9]+n[0-9]+$", re.IGNORECASE)
_VIRTUAL_MODEL = re.compile(
    r"\b(virtual|vmware|qemu|virtualbox|virtio|xen|hyper-v)\b", re.I
)
_PHYSICAL_TRANSPORTS = {"ata", "fc", "firewire", "nvme", "sata", "sas", "scsi", "usb"}
_VIRTUAL_TYPES = {
    "crypt",
    "dm",
    "lvm",
    "raid",
    "raid0",
    "raid1",
    "raid5",
    "raid6",
    "raid10",
    "zram",
}
_RECOGNIZED_FIELDS = {
    "name",
    "type",
    "size",
    "model",
    "tran",
    "rota",
    "pkname",
    "path",
    "fstype",
    "children",
    "mountpoint",
    "mountpoints",
    "maj:min",
    "maj_min",
    "serial",
    "wwn",
    "uuid",
}
_SENSITIVE_FIELDS = {"serial", "wwn", "uuid"}


def _failure(
    error: HardwareError,
    *,
    source_id: str = SOURCE_ID,
) -> HardwareEvidence[StorageInventory]:
    return HardwareEvidence[StorageInventory](
        **failure_payload(
            source_id=source_id,
            category=HardwareCategory.STORAGE,
            error=error,
        )
    )


def _boolean_value(value: object, *, field_name: str) -> bool | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, int) and value in {0, 1}:
        return bool(value)
    if isinstance(value, str):
        normalized = value.strip().casefold()
        if normalized in {"0", "false", "no"}:
            return False
        if normalized in {"1", "true", "yes"}:
            return True
    raise ValueError(f"{field_name} is not a recognized boolean")


def _classify_device(
    *,
    name: str,
    device_type: str | None,
    model: str | None,
    transport: str | None,
    rotational: bool | None,
) -> tuple[StorageDeviceKind, StorageClassification, tuple[str, ...]]:
    normalized_type = device_type.casefold() if device_type else ""
    normalized_transport = transport.casefold() if transport else ""
    evidence: list[str] = []
    model_is_virtual = bool(model and _VIRTUAL_MODEL.search(model))
    transport_is_virtual = normalized_transport in {"virtio", "vmbus"}

    if normalized_type == "part":
        kind = StorageDeviceKind.PARTITION
        evidence.append("lsblk reports TYPE=part")
    elif normalized_type == "loop":
        kind = StorageDeviceKind.LOOP_DEVICE
        evidence.append("lsblk reports TYPE=loop")
    elif normalized_type in _VIRTUAL_TYPES or model_is_virtual or transport_is_virtual:
        kind = StorageDeviceKind.VIRTUAL_DEVICE
        evidence.append("virtual-device type, transport, or model marker was reported")
    elif normalized_type == "disk":
        if normalized_transport in _PHYSICAL_TRANSPORTS or _NVME_DISK_NAME.fullmatch(
            name
        ):
            kind = StorageDeviceKind.PHYSICAL_DISK
            evidence.append(
                "lsblk reports a disk with an identifiable transport or "
                "NVMe device name"
            )
        else:
            kind = StorageDeviceKind.UNKNOWN
            evidence.append(
                "disk type was reported without enough transport evidence "
                "to classify it"
            )
    elif normalized_type:
        kind = StorageDeviceKind.OTHER
        evidence.append(f"lsblk reports TYPE={normalized_type}")
    else:
        kind = StorageDeviceKind.UNKNOWN

    classification = StorageClassification.UNKNOWN
    if kind == StorageDeviceKind.PHYSICAL_DISK:
        if normalized_transport == "nvme" or _NVME_DISK_NAME.fullmatch(name):
            classification = StorageClassification.NVME
            evidence.append("explicit NVMe transport or whole-device name was reported")
        elif rotational is True:
            classification = StorageClassification.HDD
            evidence.append("lsblk reports ROTA=1")
        elif rotational is False and normalized_transport in {"ata", "sata"}:
            classification = StorageClassification.SATA_SSD
            evidence.append("lsblk reports a non-rotational SATA/ATA device")
        elif rotational is False:
            classification = StorageClassification.NON_ROTATIONAL_UNCLASSIFIED
            evidence.append("lsblk reports ROTA=0; protocol does not establish NVMe")
        else:
            evidence.append(
                "storage protocol or rotational status is insufficient "
                "for classification"
            )
    elif kind in {StorageDeviceKind.LOOP_DEVICE, StorageDeviceKind.VIRTUAL_DEVICE}:
        classification = StorageClassification.OTHER

    return kind, classification, tuple(evidence)


def _build_device(
    raw: object,
    *,
    parent_name: str | None,
    depth: int,
    counter: list[int],
    warnings: list[str],
) -> StorageDevice:
    if depth > MAX_TREE_DEPTH:
        raise OverflowError("lsblk hierarchy exceeds the supported depth")
    if not isinstance(raw, dict):
        raise ValueError("lsblk device entry must be an object")
    counter[0] += 1
    if counter[0] > MAX_RECORDS:
        raise OverflowError("lsblk hierarchy contains too many devices")

    fields = {str(key).casefold(): value for key, value in raw.items()}
    name = normalize_text(fields.get("name"))
    if name is None:
        raise ValueError("lsblk device entry has no name")
    device_type = normalize_text(fields.get("type"))
    model = normalize_text(fields.get("model"))
    transport = normalize_text(fields.get("tran"))
    size = parse_non_negative_integer(fields.get("size"), field_name="storage capacity")
    rotational = _boolean_value(fields.get("rota"), field_name="rotational status")
    path = normalize_text(fields.get("path"))
    filesystem_type = normalize_text(fields.get("fstype"))
    reported_parent = normalize_text(fields.get("pkname")) or parent_name

    raw_children = fields.get("children", [])
    if raw_children is None:
        raw_children = []
    if not isinstance(raw_children, list):
        raise ValueError("lsblk children field must be a list")
    children = tuple(
        _build_device(
            child,
            parent_name=name,
            depth=depth + 1,
            counter=counter,
            warnings=warnings,
        )
        for child in raw_children
    )

    kind, classification, classification_evidence = _classify_device(
        name=name,
        device_type=device_type,
        model=model,
        transport=transport,
        rotational=rotational,
    )
    unknown = set(fields) - _RECOGNIZED_FIELDS
    if unknown:
        warnings.append("Unrecognized lsblk fields were ignored.")
    if size is None:
        warnings.append("A storage device has no reported byte capacity.")

    return StorageDevice(
        name=name,
        device_type=device_type,
        model=model,
        capacity_bytes=size,
        transport=transport,
        rotational=rotational,
        path=path,
        filesystem_type=filesystem_type,
        parent_name=reported_parent,
        kind=kind,
        classification=classification,
        classification_evidence=classification_evidence,
        children=children,
    )


def parse_lsblk_json(
    raw: str,
    *,
    source_id: str = SOURCE_ID,
) -> HardwareEvidence[StorageInventory]:
    input_error = validate_text_input(raw)
    if input_error is not None:
        return _failure(input_error, source_id=source_id)

    try:
        payload: Any = json.loads(raw, object_pairs_hook=reject_duplicate_json_keys)
        if not isinstance(payload, dict) or not isinstance(
            payload.get("blockdevices"), list
        ):
            raise ValueError("lsblk JSON must contain a blockdevices list")
        warnings: list[str] = []
        counter = [0]
        devices = tuple(
            _build_device(
                item,
                parent_name=None,
                depth=0,
                counter=counter,
                warnings=warnings,
            )
            for item in payload["blockdevices"]
        )
        if not devices:
            return _failure(
                HardwareError(
                    category=HardwareErrorCategory.UNAVAILABLE_HARDWARE_INFORMATION,
                    message="The supplied lsblk output contains no block devices.",
                ),
                source_id=source_id,
            )
        inventory = StorageInventory(devices=devices)
    except OverflowError:
        return _failure(
            HardwareError(
                category=HardwareErrorCategory.OUTPUT_LIMIT_EXCEEDED,
                message="The supplied lsblk hierarchy exceeds its size limits.",
            ),
            source_id=source_id,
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
                message="The supplied lsblk JSON could not be normalized.",
            ),
            source_id=source_id,
        )

    if warnings:
        warnings.append(
            "Capacity is reported per block device; parent and child sizes "
            "are not summed."
        )
    return HardwareEvidence[StorageInventory](
        source_id=source_id,
        category=HardwareCategory.STORAGE,
        data=inventory,
        status=EvidenceStatus.PARTIAL if warnings else EvidenceStatus.SUCCESS,
        warnings=tuple(dict.fromkeys(warnings)),
    )
