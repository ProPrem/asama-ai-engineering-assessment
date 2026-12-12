from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

SafeText = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=1,
        max_length=256,
        pattern=r"^[^\x00-\x1f\x7f]+$",
    ),
]
SourceIdentifier = Annotated[
    str,
    StringConstraints(
        min_length=1,
        max_length=64,
        pattern=r"^[a-z][a-z0-9_.-]*$",
    ),
]
NonNegativeInt = Annotated[int, Field(strict=True, ge=0, le=2**64 - 1)]
PositiveInt = Annotated[int, Field(strict=True, gt=0, le=65_536)]


class StrictHardwareModel(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        str_strip_whitespace=True,
    )


class HardwareCategory(StrEnum):
    CPU = "cpu"
    MEMORY = "memory"
    MEMORY_MODULES = "memory_modules"
    STORAGE = "storage"
    GPU = "gpu"
    FIRMWARE = "firmware"
    RUNTIME = "runtime"


class RuntimeKind(StrEnum):
    NATIVE_LINUX = "native_linux"
    WSL2 = "wsl2"
    VIRTUAL_MACHINE = "virtual_machine"
    UNKNOWN = "unknown"


class EvidenceStatus(StrEnum):
    SUCCESS = "success"
    PARTIAL = "partial"
    UNAVAILABLE = "unavailable"
    MALFORMED = "malformed"
    UNSUPPORTED = "unsupported"


class HardwareErrorCategory(StrEnum):
    MISSING_UTILITY = "missing_utility"
    PERMISSION_DENIED = "permission_denied"
    EXECUTION_TIMEOUT = "execution_timeout"
    NON_ZERO_EXIT = "non_zero_exit"
    MALFORMED_OUTPUT = "malformed_output"
    OUTPUT_LIMIT_EXCEEDED = "output_limit_exceeded"
    UNSUPPORTED_OPERATING_SYSTEM = "unsupported_operating_system"
    UNAVAILABLE_HARDWARE_INFORMATION = "unavailable_hardware_information"


class HardwareError(StrictHardwareModel):
    category: HardwareErrorCategory
    message: SafeText


EvidenceData = TypeVar("EvidenceData")


class HardwareEvidence(StrictHardwareModel, Generic[EvidenceData]):
    source_id: SourceIdentifier
    category: HardwareCategory
    collected_at: datetime | None = None
    runtime: RuntimeKind = RuntimeKind.UNKNOWN
    data: EvidenceData | None = None
    status: EvidenceStatus
    warnings: tuple[SafeText, ...] = ()
    error: HardwareError | None = None

    @model_validator(mode="after")
    def validate_status_payload(self) -> HardwareEvidence[EvidenceData]:
        if self.status == EvidenceStatus.SUCCESS:
            if self.data is None or self.error is not None or self.warnings:
                raise ValueError(
                    "successful evidence requires data without warnings or errors"
                )
        elif self.status == EvidenceStatus.PARTIAL:
            if self.data is None or self.error is not None or not self.warnings:
                raise ValueError(
                    "partial evidence requires data and at least one warning"
                )
        elif self.data is not None or self.error is None:
            raise ValueError("failed evidence requires an error and no data")
        return self
