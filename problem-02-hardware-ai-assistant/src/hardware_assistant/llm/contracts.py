from __future__ import annotations

import json
from collections.abc import Mapping
from enum import StrEnum
from typing import Annotated, Any, Protocol

from pydantic import Field, StringConstraints, model_validator

from hardware_assistant.schemas.common import StrictHardwareModel

MessageContent = Annotated[
    str,
    StringConstraints(strict=True, strip_whitespace=False, max_length=65_536),
]
CallIdentifier = Annotated[
    str,
    StringConstraints(
        strict=True,
        strip_whitespace=False,
        min_length=1,
        max_length=128,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]*$",
    ),
]
FunctionName = Annotated[
    str,
    StringConstraints(
        strict=True,
        strip_whitespace=False,
        min_length=1,
        max_length=64,
        pattern=r"^[A-Za-z][A-Za-z0-9_]*$",
    ),
]


class MessageRole(StrEnum):
    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"
    TOOL = "tool"


class ProviderErrorCategory(StrEnum):
    CONFIGURATION = "configuration"
    CLOUD_DISABLED = "cloud_disabled"
    MISSING_API_KEY = "missing_api_key"
    AUTHENTICATION = "authentication"
    QUOTA = "quota"
    RATE_LIMITED = "rate_limited"
    SERVICE_UNAVAILABLE = "service_unavailable"
    TIMEOUT = "timeout"
    CONNECTION = "connection"
    MISSING_MODEL = "missing_model"
    UNSUPPORTED_TOOL_CALLING = "unsupported_tool_calling"
    MALFORMED_RESPONSE = "malformed_response"
    REQUEST_TOO_LARGE = "request_too_large"
    PROVIDER_FAILURE = "provider_failure"


class ProviderErrorInfo(StrictHardwareModel):
    category: ProviderErrorCategory
    message: Annotated[
        str,
        StringConstraints(
            strict=True,
            min_length=1,
            max_length=256,
            pattern=r"^[^\x00-\x1f\x7f]+$",
        ),
    ]


class ProviderFailure(Exception):
    def __init__(self, error: ProviderErrorInfo) -> None:
        self.error = error
        super().__init__(error.message)


class ProviderToolCall(StrictHardwareModel):
    call_id: CallIdentifier
    name: FunctionName
    arguments: (
        Annotated[
            str,
            StringConstraints(strict=True, strip_whitespace=False),
        ]
        | dict[str, Any]
    )
    thought_signature: (
        Annotated[
            bytes,
            Field(strict=True, min_length=1, max_length=4096),
        ]
        | None
    ) = None


class ProviderMessage(StrictHardwareModel):
    role: MessageRole
    content: MessageContent = ""
    tool_call_id: CallIdentifier | None = None
    tool_name: FunctionName | None = None
    tool_calls: tuple[ProviderToolCall, ...] = Field(default=(), max_length=10)

    @model_validator(mode="after")
    def validate_role_fields(self) -> ProviderMessage:
        if self.role == MessageRole.TOOL:
            if self.tool_call_id is None or self.tool_name is None or self.tool_calls:
                raise ValueError("tool messages require a call ID and function name")
        elif self.tool_call_id is not None or self.tool_name is not None:
            raise ValueError("only tool messages may include tool result metadata")
        if self.role != MessageRole.ASSISTANT and self.tool_calls:
            raise ValueError("only assistant messages may contain tool calls")
        return self


class ProviderToolDeclaration(StrictHardwareModel):
    name: FunctionName
    description: Annotated[str, Field(strict=True, min_length=1, max_length=256)]
    parameters: dict[str, Any]


class ProviderRequest(StrictHardwareModel):
    messages: tuple[ProviderMessage, ...] = Field(min_length=1, max_length=100)
    tools: tuple[ProviderToolDeclaration, ...] = Field(default=(), max_length=10)
    max_output_tokens: int = Field(strict=True, ge=1, le=32_768)

    @model_validator(mode="after")
    def validate_payload_size(self) -> ProviderRequest:
        content_bytes = sum(
            len(message.content.encode("utf-8")) for message in self.messages
        )
        call_count = sum(len(message.tool_calls) for message in self.messages)
        if content_bytes > 256 * 1024:
            raise ValueError("provider message payload exceeds the configured limit")
        if call_count > 10:
            raise ValueError("provider message contains too many tool calls")
        for message in self.messages:
            for call in message.tool_calls:
                try:
                    encoded_arguments = (
                        call.arguments
                        if isinstance(call.arguments, str)
                        else json.dumps(
                            call.arguments,
                            ensure_ascii=False,
                            allow_nan=False,
                            separators=(",", ":"),
                        )
                    )
                    if len(encoded_arguments.encode("utf-8")) > 16_384:
                        raise ValueError(
                            "provider tool-call arguments exceed the configured limit"
                        )
                except (TypeError, ValueError):
                    raise ValueError(
                        "provider tool-call arguments are not valid bounded JSON"
                    ) from None
        if len({tool.name for tool in self.tools}) != len(self.tools):
            raise ValueError("provider tool names must be unique")
        return self


class TokenUsage(StrictHardwareModel):
    input_tokens: int | None = Field(default=None, strict=True, ge=0)
    output_tokens: int | None = Field(default=None, strict=True, ge=0)
    total_tokens: int | None = Field(default=None, strict=True, ge=0)


class ProviderResponse(StrictHardwareModel):
    provider: Annotated[
        str, StringConstraints(strict=True, min_length=1, max_length=32)
    ]
    model: Annotated[str, StringConstraints(strict=True, min_length=1, max_length=128)]
    text: Annotated[str, Field(strict=True, max_length=32_768)] | None = None
    tool_calls: tuple[ProviderToolCall, ...] = Field(default=(), max_length=10)
    usage: TokenUsage | None = None

    @model_validator(mode="after")
    def require_response_content(self) -> ProviderResponse:
        if not self.tool_calls and (self.text is None or not self.text.strip()):
            raise ValueError("provider response must contain text or tool calls")
        for call in self.tool_calls:
            try:
                encoded_arguments = (
                    call.arguments
                    if isinstance(call.arguments, str)
                    else json.dumps(
                        call.arguments,
                        ensure_ascii=False,
                        allow_nan=False,
                        separators=(",", ":"),
                    )
                )
                if len(encoded_arguments.encode("utf-8")) > 16_384:
                    raise ValueError(
                        "provider response tool arguments exceed the configured limit"
                    )
            except (TypeError, UnicodeEncodeError, ValueError):
                raise ValueError(
                    "provider response tool arguments are invalid or oversized"
                ) from None
        return self


class ProviderCapabilities(StrictHardwareModel):
    provider: Annotated[
        str, StringConstraints(strict=True, min_length=1, max_length=32)
    ]
    native_tool_calling: bool
    tool_result_messages: bool
    cloud: bool
    maximum_tool_calls: int = Field(strict=True, ge=0, le=10)


class LLMProvider(Protocol):
    @property
    def capabilities(self) -> ProviderCapabilities: ...

    def generate(self, request: ProviderRequest) -> ProviderResponse: ...


def provider_error(
    category: ProviderErrorCategory,
    message: str,
) -> ProviderFailure:
    return ProviderFailure(ProviderErrorInfo(category=category, message=message))


def provider_response_from_mapping(value: Mapping[str, Any]) -> ProviderResponse:
    return ProviderResponse.model_validate(value)
