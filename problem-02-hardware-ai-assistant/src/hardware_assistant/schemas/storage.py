from __future__ import annotations

from enum import StrEnum

from pydantic import model_validator

from hardware_assistant.schemas.common import (
    NonNegativeInt,
    SafeText,
    StrictHardwareModel,
)


class StorageDeviceKind(StrEnum):
    PHYSICAL_DISK = "physical_disk"
    PARTITION = "partition"
    LOOP_DEVICE = "loop_device"
    VIRTUAL_DEVICE = "virtual_device"
    OTHER = "other"
    UNKNOWN = "unknown"


class StorageClassification(StrEnum):
    NVME = "nvme"
    SATA_SSD = "sata_ssd"
    HDD = "hdd"
    NON_ROTATIONAL_UNCLASSIFIED = "non_rotational_unclassified"
    OTHER = "other"
    UNKNOWN = "unknown"


class StorageDevice(StrictHardwareModel):
    name: SafeText
    device_type: SafeText | None = None
    model: SafeText | None = None
    capacity_bytes: NonNegativeInt | None = None
    transport: SafeText | None = None
    rotational: bool | None = None
    path: SafeText | None = None
    filesystem_type: SafeText | None = None
    parent_name: SafeText | None = None
    kind: StorageDeviceKind = StorageDeviceKind.UNKNOWN
    classification: StorageClassification = StorageClassification.UNKNOWN
    classification_evidence: tuple[SafeText, ...] = ()
    children: tuple[StorageDevice, ...] = ()


class StorageInventory(StrictHardwareModel):
    devices: tuple[StorageDevice, ...]

    @model_validator(mode="after")
    def require_devices(self) -> StorageInventory:
        if not self.devices:
            raise ValueError("storage inventory must contain at least one device")
        return self
