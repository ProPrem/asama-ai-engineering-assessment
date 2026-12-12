from __future__ import annotations

from pydantic import model_validator

from hardware_assistant.schemas.common import (
    NonNegativeInt,
    PositiveInt,
    SafeText,
    StrictHardwareModel,
)


class CPUFrequency(StrictHardwareModel):
    minimum_hz: NonNegativeInt | None = None
    maximum_hz: NonNegativeInt | None = None
    current_hz: NonNegativeInt | None = None

    @model_validator(mode="after")
    def validate_range(self) -> CPUFrequency:
        if (
            self.minimum_hz is not None
            and self.maximum_hz is not None
            and self.minimum_hz > self.maximum_hz
        ):
            raise ValueError("minimum frequency exceeds maximum frequency")
        return self


class CPUInfo(StrictHardwareModel):
    model: SafeText | None = None
    vendor: SafeText | None = None
    architecture: SafeText | None = None
    physical_cores: PositiveInt | None = None
    logical_processors: PositiveInt | None = None
    socket_count: PositiveInt | None = None
    cores_per_socket: PositiveInt | None = None
    threads_per_core: PositiveInt | None = None
    frequency: CPUFrequency | None = None
    virtualization_supported: bool | None = None
    virtualization_evidence: tuple[SafeText, ...] = ()

    @model_validator(mode="after")
    def validate_topology(self) -> CPUInfo:
        if not any(
            value is not None
            for value in (
                self.model,
                self.vendor,
                self.architecture,
                self.physical_cores,
                self.logical_processors,
                self.socket_count,
                self.cores_per_socket,
                self.threads_per_core,
                self.frequency,
                self.virtualization_supported,
                self.virtualization_evidence,
            )
        ):
            raise ValueError("CPU information requires at least one observed field")
        if (
            self.physical_cores is not None
            and self.logical_processors is not None
            and self.physical_cores > self.logical_processors
        ):
            raise ValueError("physical cores cannot exceed logical processors")
        return self
