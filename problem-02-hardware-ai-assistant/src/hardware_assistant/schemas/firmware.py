from __future__ import annotations

from pydantic import model_validator

from hardware_assistant.schemas.common import SafeText, StrictHardwareModel


class MotherboardInfo(StrictHardwareModel):
    manufacturer: SafeText | None = None
    product_name: SafeText | None = None
    version: SafeText | None = None


class BIOSInfo(StrictHardwareModel):
    vendor: SafeText | None = None
    version: SafeText | None = None
    release_date: SafeText | None = None


class FirmwareInfo(StrictHardwareModel):
    motherboard: MotherboardInfo | None = None
    bios: BIOSInfo | None = None

    @model_validator(mode="after")
    def require_evidence(self) -> FirmwareInfo:
        if self.motherboard is None and self.bios is None:
            raise ValueError(
                "firmware information requires motherboard or BIOS evidence"
            )
        return self
