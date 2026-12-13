from __future__ import annotations

from enum import StrEnum
from typing import Annotated

from pydantic import Field, StringConstraints

from hardware_assistant.config import ProviderKind
from hardware_assistant.llm.contracts import ProviderErrorCategory
from hardware_assistant.schemas.common import (
    EvidenceStatus,
    HardwareCategory,
    HardwareErrorCategory,
    RuntimeKind,
    SafeText,
    StrictHardwareModel,
)


class AgentResponseStatus(StrEnum):
    COMPLETE = "complete"
    PARTIAL = "partial"
    ERROR = "error"


class PhysicalVerificationStatus(StrEnum):
    VERIFIED = "verified"
    UNVERIFIED = "unverified"
    NOT_ASSESSED = "not_assessed"


class AgentErrorCode(StrEnum):
    INVALID_QUESTION = "invalid_question"
    CONVERSATION_CONTEXT_TOO_LARGE = "conversation_context_too_large"
    UNSUPPORTED_QUESTION = "unsupported_question"
    PROVIDER_CONFIGURATION = "provider_configuration"
    PROVIDER_FAILURE = "provider_failure"
    UNSUPPORTED_TOOL_CALLING = "unsupported_tool_calling"
    INVALID_TOOL_CALL = "invalid_tool_call"
    DUPLICATE_TOOL_CALL = "duplicate_tool_call"
    TOOL_CALL_LIMIT = "tool_call_limit"
    PROVIDER_ROUND_LIMIT = "provider_round_limit"
    PROVIDER_REQUEST_TOO_LARGE = "provider_request_too_large"
    REQUEST_DEADLINE = "request_deadline"
    EVIDENCE_SERIALIZATION = "evidence_serialization"
    HARDWARE_EVIDENCE_UNAVAILABLE = "hardware_evidence_unavailable"
    MISSING_REQUIRED_EVIDENCE = "missing_required_evidence"
    MALFORMED_PROVIDER_RESPONSE = "malformed_provider_response"


class AgentLimits(StrictHardwareModel):
    max_provider_rounds: int = Field(default=5, strict=True, ge=1, le=5)
    max_total_tool_calls: int = Field(default=10, strict=True, ge=1, le=10)
    max_question_length: int = Field(default=4096, strict=True, ge=1, le=4096)
    max_conversation_context_bytes: int = Field(
        default=32_768,
        strict=True,
        ge=1,
        le=32_768,
    )
    overall_timeout_seconds: float = Field(default=120.0, strict=True, gt=0, le=300)
    max_output_tokens: int = Field(default=512, strict=True, ge=1, le=32_768)


class AgentError(StrictHardwareModel):
    code: AgentErrorCode
    message: SafeText
    provider_category: ProviderErrorCategory | None = None
    hardware_category: HardwareErrorCategory | None = None
    evidence_reference: str | None = Field(
        default=None,
        strict=True,
        max_length=8,
        pattern=r"^E[1-9][0-9]*$",
    )


class EvidenceReference(StrictHardwareModel):
    reference_id: Annotated[
        str,
        StringConstraints(
            strict=True,
            min_length=2,
            max_length=8,
            pattern=r"^E[1-9][0-9]*$",
        ),
    ]
    tool_id: Annotated[
        str,
        StringConstraints(
            strict=True,
            min_length=2,
            max_length=64,
            pattern=r"^[a-z][a-z0-9_.-]*$",
        ),
    ]
    source_id: Annotated[
        str,
        StringConstraints(
            strict=True,
            min_length=1,
            max_length=64,
            pattern=r"^[a-z][a-z0-9_.-]*$",
        ),
    ]
    category: HardwareCategory
    status: EvidenceStatus
    runtime: RuntimeKind


class AgentResponse(StrictHardwareModel):
    answer: Annotated[str, Field(strict=True, min_length=1, max_length=16_384)]
    status: AgentResponseStatus
    provider: ProviderKind | None = None
    runtime: RuntimeKind = RuntimeKind.UNKNOWN
    evidence_references: tuple[EvidenceReference, ...] = Field(
        default=(),
        max_length=10,
    )
    warnings: tuple[SafeText, ...] = Field(default=(), max_length=64)
    errors: tuple[AgentError, ...] = Field(default=(), max_length=20)
    tool_call_count: int = Field(strict=True, ge=0, le=10)
    provider_round_count: int = Field(strict=True, ge=0, le=5)
    provider_completed: bool = False
    simulation_indicator: bool
    physical_hardware_verification_status: PhysicalVerificationStatus
