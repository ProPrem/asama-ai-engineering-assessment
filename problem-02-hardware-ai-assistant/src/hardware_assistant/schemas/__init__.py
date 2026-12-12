"""Typed, normalized hardware evidence models."""

from hardware_assistant.schemas.common import (
    EvidenceStatus,
    HardwareCategory,
    HardwareError,
    HardwareErrorCategory,
    HardwareEvidence,
    RuntimeKind,
)
from hardware_assistant.schemas.cpu import CPUFrequency, CPUInfo
from hardware_assistant.schemas.firmware import BIOSInfo, FirmwareInfo, MotherboardInfo
from hardware_assistant.schemas.gpu import GPUControllerType, GPUInfo, GPUInventory
from hardware_assistant.schemas.memory import MemoryMetricSemantics, MemoryUsage
from hardware_assistant.schemas.ram import (
    MemoryArray,
    MemoryModule,
    MemoryModuleStatus,
    RamInventory,
)
from hardware_assistant.schemas.runtime import (
    RuntimeDetectionInput,
    RuntimeEnvironment,
    RuntimeMarker,
)
from hardware_assistant.schemas.storage import (
    StorageClassification,
    StorageDevice,
    StorageDeviceKind,
    StorageInventory,
)

__all__ = [
    "BIOSInfo",
    "CPUFrequency",
    "CPUInfo",
    "EvidenceStatus",
    "FirmwareInfo",
    "GPUControllerType",
    "GPUInfo",
    "GPUInventory",
    "HardwareCategory",
    "HardwareError",
    "HardwareErrorCategory",
    "HardwareEvidence",
    "MemoryArray",
    "MemoryMetricSemantics",
    "MemoryModule",
    "MemoryModuleStatus",
    "MemoryUsage",
    "MotherboardInfo",
    "RamInventory",
    "RuntimeDetectionInput",
    "RuntimeEnvironment",
    "RuntimeKind",
    "RuntimeMarker",
    "StorageClassification",
    "StorageDevice",
    "StorageDeviceKind",
    "StorageInventory",
]
