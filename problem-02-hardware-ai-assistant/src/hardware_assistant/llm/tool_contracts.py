from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping
from enum import StrEnum
from types import MappingProxyType
from typing import Any

from pydantic import Field, ValidationError

from hardware_assistant.llm.contracts import ProviderToolCall, ProviderToolDeclaration
from hardware_assistant.schemas.common import StrictHardwareModel
from hardware_assistant.schemas.tools import EmptyToolArguments, ToolRequest
from hardware_assistant.tools.registry import (
    DEFAULT_TOOL_REGISTRY,
    ToolRegistry,
)

MAX_TOOL_CALLS = 10
MAX_ARGUMENT_BYTES = 16_384
_PROVIDER_NAME_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,63}$")


class ToolCallValidationCategory(StrEnum):
    MALFORMED = "malformed"
    DUPLICATE_ID = "duplicate_call_id"
    UNKNOWN_TOOL = "unknown_tool"
    INVALID_ARGUMENTS = "invalid_arguments"
    TOO_MANY_CALLS = "too_many_calls"
    PAYLOAD_TOO_LARGE = "payload_too_large"


class ToolCallValidationError(ValueError):
    def __init__(self, category: str, message: str) -> None:
        self.category = category
        self.message = message
        super().__init__(message)


class ValidatedToolCall(StrictHardwareModel):
    call_id: str = Field(
        strict=True,
        min_length=1,
        max_length=128,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]*$",
    )
    provider_name: str = Field(
        strict=True,
        min_length=1,
        max_length=64,
        pattern=r"^[A-Za-z][A-Za-z0-9_]*$",
    )
    tool_id: str = Field(
        strict=True,
        min_length=2,
        max_length=64,
        pattern=r"^[a-z][a-z0-9_.-]*$",
    )
    arguments: EmptyToolArguments
    thought_signature: bytes | None = Field(
        default=None,
        strict=True,
        min_length=1,
        max_length=4096,
    )

    def to_service_request(self) -> ToolRequest:
        return ToolRequest(tool_id=self.tool_id, arguments=self.arguments)


def _encode_tool_name(tool_id: str) -> str:
    encoded = "".join(
        char if char.isascii() and char.isalnum() else f"_x{ord(char):02x}_"
        for char in tool_id
    )
    name = f"tool_{encoded}"
    if not _PROVIDER_NAME_PATTERN.fullmatch(name):
        raise ValueError("registered tool identifier cannot be represented safely")
    return name


class ProviderToolNameMap:
    def __init__(self, registry: ToolRegistry = DEFAULT_TOOL_REGISTRY) -> None:
        forward: dict[str, str] = {}
        reverse: dict[str, str] = {}
        for definition in registry.definitions:
            provider_name = _encode_tool_name(definition.tool_id)
            if provider_name in reverse:
                raise ValueError("provider function-name mapping collision")
            forward[definition.tool_id] = provider_name
            reverse[provider_name] = definition.tool_id
        self._forward = MappingProxyType(forward)
        self._reverse = MappingProxyType(reverse)

    @property
    def internal_to_provider(self) -> Mapping[str, str]:
        return self._forward

    def provider_name(self, tool_id: str) -> str | None:
        return self._forward.get(tool_id)

    def internal_tool_id(self, provider_name: str) -> str | None:
        return self._reverse.get(provider_name)


def provider_tool_declarations(
    registry: ToolRegistry = DEFAULT_TOOL_REGISTRY,
    name_map: ProviderToolNameMap | None = None,
) -> tuple[ProviderToolDeclaration, ...]:
    mapping = name_map or ProviderToolNameMap(registry)
    declarations: list[ProviderToolDeclaration] = []
    for definition in registry.definitions:
        provider_name = mapping.provider_name(definition.tool_id)
        if provider_name is None:
            raise ValueError("registered tool is missing its provider name")
        schema = definition.arguments_schema.model_json_schema()
        if (
            schema.get("type") != "object"
            or schema.get("additionalProperties") is not False
        ):
            raise ValueError("registered tool arguments must be a strict object")
        parameters = {
            "type": "object",
            "properties": schema.get("properties", {}),
            "required": schema.get("required", []),
            "additionalProperties": False,
        }
        declarations.append(
            ProviderToolDeclaration(
                name=provider_name,
                description=definition.description,
                parameters=parameters,
            )
        )
    return tuple(declarations)


def validate_provider_tool_declarations(
    declarations: Iterable[ProviderToolDeclaration],
    *,
    registry: ToolRegistry = DEFAULT_TOOL_REGISTRY,
    name_map: ProviderToolNameMap | None = None,
) -> tuple[ProviderToolDeclaration, ...]:
    mapping = name_map or ProviderToolNameMap(registry)
    registered = {
        declaration.name: declaration
        for declaration in provider_tool_declarations(registry, mapping)
    }
    validated: list[ProviderToolDeclaration] = []
    for declaration in declarations:
        if registered.get(declaration.name) != declaration:
            raise ToolCallValidationError(
                ToolCallValidationCategory.UNKNOWN_TOOL,
                "Provider request contains an unregistered tool declaration.",
            )
        validated.append(declaration)
    return tuple(validated)


def _reject_json_constant(value: str) -> None:
    raise ValueError(f"invalid JSON constant: {value}")


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ToolCallValidationError(
                ToolCallValidationCategory.MALFORMED,
                "Tool arguments contain duplicate JSON keys.",
            )
        result[key] = value
    return result


def _normalize_arguments(raw_arguments: str | dict[str, Any]) -> EmptyToolArguments:
    try:
        if isinstance(raw_arguments, str):
            argument_size = len(raw_arguments.encode("utf-8"))
            if argument_size > MAX_ARGUMENT_BYTES:
                raise ToolCallValidationError(
                    ToolCallValidationCategory.PAYLOAD_TOO_LARGE,
                    "Tool arguments exceed the configured size limit.",
                )
            value = json.loads(
                raw_arguments,
                object_pairs_hook=_unique_object,
                parse_constant=_reject_json_constant,
            )
        elif isinstance(raw_arguments, dict):
            encoded = json.dumps(
                raw_arguments,
                ensure_ascii=False,
                allow_nan=False,
                separators=(",", ":"),
            )
            if len(encoded.encode("utf-8")) > MAX_ARGUMENT_BYTES:
                raise ToolCallValidationError(
                    ToolCallValidationCategory.PAYLOAD_TOO_LARGE,
                    "Tool arguments exceed the configured size limit.",
                )
            value = json.loads(
                encoded,
                object_pairs_hook=_unique_object,
                parse_constant=_reject_json_constant,
            )
        else:
            raise ToolCallValidationError(
                ToolCallValidationCategory.MALFORMED,
                "Tool arguments must be a JSON object.",
            )
    except ToolCallValidationError:
        raise
    except (UnicodeEncodeError, TypeError, ValueError):
        raise ToolCallValidationError(
            ToolCallValidationCategory.MALFORMED,
            "Tool arguments are not valid bounded JSON.",
        ) from None

    if not isinstance(value, dict):
        raise ToolCallValidationError(
            ToolCallValidationCategory.MALFORMED,
            "Tool arguments must be a JSON object.",
        )
    try:
        return EmptyToolArguments.model_validate(value)
    except ValidationError:
        raise ToolCallValidationError(
            ToolCallValidationCategory.INVALID_ARGUMENTS,
            "Tool arguments contain unsupported fields or values.",
        ) from None


def validate_tool_calls(
    raw_calls: Iterable[ProviderToolCall | Mapping[str, Any]],
    *,
    name_map: ProviderToolNameMap | None = None,
    registry: ToolRegistry = DEFAULT_TOOL_REGISTRY,
) -> tuple[ValidatedToolCall, ...]:
    mapping = name_map or ProviderToolNameMap(registry)
    validated: list[ValidatedToolCall] = []
    seen_call_ids: set[str] = set()
    for index, raw_call in enumerate(raw_calls):
        if index >= MAX_TOOL_CALLS:
            raise ToolCallValidationError(
                ToolCallValidationCategory.TOO_MANY_CALLS,
                "Provider response requested too many tools.",
            )
        try:
            call = (
                raw_call
                if isinstance(raw_call, ProviderToolCall)
                else ProviderToolCall.model_validate(raw_call)
            )
        except ValidationError:
            raise ToolCallValidationError(
                ToolCallValidationCategory.MALFORMED,
                "Provider returned a malformed tool call.",
            ) from None

        if call.call_id in seen_call_ids:
            raise ToolCallValidationError(
                ToolCallValidationCategory.DUPLICATE_ID,
                "Provider response contains duplicate tool-call identifiers.",
            )
        seen_call_ids.add(call.call_id)
        tool_id = mapping.internal_tool_id(call.name)
        if tool_id is None or registry.lookup(tool_id) is None:
            raise ToolCallValidationError(
                ToolCallValidationCategory.UNKNOWN_TOOL,
                "Provider requested a function that is not registered.",
            )

        arguments = _normalize_arguments(call.arguments)
        validated.append(
            ValidatedToolCall(
                call_id=call.call_id,
                provider_name=call.name,
                tool_id=tool_id,
                arguments=arguments,
                thought_signature=call.thought_signature,
            )
        )
    return tuple(validated)
