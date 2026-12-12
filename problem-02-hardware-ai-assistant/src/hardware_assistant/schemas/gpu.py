from enum import StrEnum

from hardware_assistant.schemas.common import SafeText, StrictHardwareModel


class GPUControllerType(StrEnum):
    VGA = "vga"
    THREE_D = "3d"
    DISPLAY = "display"
    UNKNOWN = "unknown"


class GPUInfo(StrictHardwareModel):
    vendor: SafeText | None = None
    model: SafeText | None = None
    pci_class: SafeText | None = None
    pci_class_code: SafeText | None = None
    pci_address: SafeText | None = None
    controller_type: GPUControllerType = GPUControllerType.UNKNOWN


class GPUInventory(StrictHardwareModel):
    devices: tuple[GPUInfo, ...] = ()
