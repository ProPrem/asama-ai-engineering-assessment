from __future__ import annotations

from enum import StrEnum

from pydantic import model_validator

from hardware_assistant.schemas.common import (
    NonNegativeInt,
    PositiveInt,
    SafeText,
    StrictHardwareModel,
)


class MemoryModuleStatus(StrEnum):
    INSTALLED = "installed"
    EMPTY = "empty"
    UNKNOWN = "unknown"


class MemoryArray(StrictHardwareModel):
    array_id: SafeText
    reported_maximum_capacity_bytes: NonNegativeInt | None = None
    maximum_capacity_source: SafeText | None = None
    reported_device_count: NonNegativeInt | None = None
    location: SafeText | None = None
    use: SafeText | None = None
    error_correction: SafeText | None = None


class MemoryModule(StrictHardwareModel):
    array_id: SafeText | None = None
    device_locator: SafeText | None = None
    bank_locator: SafeText | None = None
    status: MemoryModuleStatus = MemoryModuleStatus.UNKNOWN
    capacity_bytes: NonNegativeInt | None = None
    memory_type: SafeText | None = None
    form_factor: SafeText | None = None
    configured_speed_mts: PositiveInt | None = None
    reported_speed_mts: PositiveInt | None = None
    manufacturer: SafeText | None = None

    @model_validator(mode="after")
    def validate_status(self) -> MemoryModule:
        if self.status == MemoryModuleStatus.EMPTY and self.capacity_bytes is not None:
            raise ValueError("empty module cannot have a capacity")
        if self.status == MemoryModuleStatus.INSTALLED and self.capacity_bytes is None:
            raise ValueError("installed module must have a reported capacity")
        return self


class RamInventory(StrictHardwareModel):
    arrays: tuple[MemoryArray, ...] = ()
    modules: tuple[MemoryModule, ...] = ()

    @model_validator(mode="after")
    def require_inventory_content(self) -> RamInventory:
        if not self.arrays and not self.modules:
            raise ValueError("RAM inventory requires array or module evidence")
        return self
