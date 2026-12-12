from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import model_validator

from hardware_assistant.schemas.common import NonNegativeInt, StrictHardwareModel


class MemoryMetricSemantics(StrEnum):
    SOURCE_REPORTED = "source_reported"
    DERIVED_TOTAL_MINUS_AVAILABLE = "derived_total_minus_available"
    DERIVED_TOTAL_MINUS_FREE = "derived_total_minus_free"
    UNAVAILABLE = "unavailable"


class MemoryUsage(StrictHardwareModel):
    scope: Literal["os_visible"] = "os_visible"
    total_bytes: NonNegativeInt | None = None
    used_bytes: NonNegativeInt | None = None
    free_bytes: NonNegativeInt | None = None
    available_bytes: NonNegativeInt | None = None
    swap_total_bytes: NonNegativeInt | None = None
    swap_used_bytes: NonNegativeInt | None = None
    swap_free_bytes: NonNegativeInt | None = None
    used_semantics: MemoryMetricSemantics = MemoryMetricSemantics.UNAVAILABLE
    swap_used_semantics: MemoryMetricSemantics = MemoryMetricSemantics.UNAVAILABLE

    @model_validator(mode="after")
    def validate_values(self) -> MemoryUsage:
        values = (
            self.total_bytes,
            self.used_bytes,
            self.free_bytes,
            self.available_bytes,
            self.swap_total_bytes,
            self.swap_used_bytes,
            self.swap_free_bytes,
        )
        if not any(value is not None for value in values):
            raise ValueError("memory usage requires at least one observed value")
        if (
            self.used_bytes is None
            and self.used_semantics != MemoryMetricSemantics.UNAVAILABLE
        ):
            raise ValueError("missing used memory must have unavailable semantics")
        if (
            self.used_bytes is not None
            and self.used_semantics == MemoryMetricSemantics.UNAVAILABLE
        ):
            raise ValueError("reported used memory must identify its semantics")
        if (
            self.swap_used_bytes is None
            and self.swap_used_semantics != MemoryMetricSemantics.UNAVAILABLE
        ):
            raise ValueError("missing swap usage must have unavailable semantics")
        if (
            self.swap_used_bytes is not None
            and self.swap_used_semantics == MemoryMetricSemantics.UNAVAILABLE
        ):
            raise ValueError("reported swap usage must identify its semantics")
        if self.total_bytes is not None and any(
            value is not None and value > self.total_bytes
            for value in (self.used_bytes, self.free_bytes, self.available_bytes)
        ):
            raise ValueError("memory metrics cannot exceed the reported total")
        if self.swap_total_bytes is not None and any(
            value is not None and value > self.swap_total_bytes
            for value in (self.swap_used_bytes, self.swap_free_bytes)
        ):
            raise ValueError("swap metrics cannot exceed the reported total")
        if self.used_semantics == MemoryMetricSemantics.DERIVED_TOTAL_MINUS_AVAILABLE:
            if (
                self.total_bytes is None
                or self.available_bytes is None
                or self.used_bytes != self.total_bytes - self.available_bytes
            ):
                raise ValueError("derived used memory must equal total minus available")
        if self.swap_used_semantics == MemoryMetricSemantics.DERIVED_TOTAL_MINUS_FREE:
            if (
                self.swap_total_bytes is None
                or self.swap_free_bytes is None
                or self.swap_used_bytes != self.swap_total_bytes - self.swap_free_bytes
            ):
                raise ValueError("derived swap usage must equal total minus free")
        return self
