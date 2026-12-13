from __future__ import annotations

from typing import Any

from pydantic import Field

from hardware_assistant.schemas.common import (
    HardwareError,
    HardwareEvidence,
    SafeText,
    SourceIdentifier,
    StrictHardwareModel,
)


class EmptyToolArguments(StrictHardwareModel):
    pass


class ToolRequest(StrictHardwareModel):
    tool_id: SourceIdentifier
    arguments: EmptyToolArguments = Field(default_factory=EmptyToolArguments)


class ToolInvocationError(StrictHardwareModel):
    tool_id: SafeText
    error: HardwareError


ToolResponse = HardwareEvidence[Any] | ToolInvocationError
