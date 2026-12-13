from __future__ import annotations

import base64
import binascii
import json
import uuid
from collections.abc import Mapping
from typing import Any

from hardware_assistant.config import LLMConfiguration
from hardware_assistant.llm.contracts import (
    MessageRole,
    ProviderCapabilities,
    ProviderErrorCategory,
    ProviderFailure,
    ProviderRequest,
    ProviderResponse,
    ProviderToolCall,
    TokenUsage,
    provider_error,
)
from hardware_assistant.llm.evidence import validate_tool_result_content
from hardware_assistant.llm.tool_contracts import (
    ProviderToolNameMap,
    ToolCallValidationError,
    validate_provider_tool_declarations,
    validate_tool_calls,
)


class GeminiProvider:
    def __init__(
        self,
        configuration: LLMConfiguration,
        *,
        client: Any | None = None,
    ) -> None:
        if not configuration.allow_cloud_inference:
            raise provider_error(
                ProviderErrorCategory.CLOUD_DISABLED,
                "Cloud inference is disabled; explicitly opt in before using Gemini.",
            )
        if not configuration.gemini_api_key:
            raise provider_error(
                ProviderErrorCategory.MISSING_API_KEY,
                "Gemini credentials are not configured.",
            )
        if not configuration.model:
            raise provider_error(
                ProviderErrorCategory.CONFIGURATION,
                "LLM_MODEL must explicitly select a Gemini model.",
            )
        self._configuration = configuration
        self._client = client

    @property
    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            provider="gemini",
            native_tool_calling=True,
            tool_result_messages=True,
            cloud=True,
            maximum_tool_calls=10,
        )

    def generate(self, request: ProviderRequest) -> ProviderResponse:
        normalized_request = ProviderRequest.model_validate(request)
        try:
            contents, system_instruction = self._build_contents(normalized_request)
            registered_tools = validate_provider_tool_declarations(
                normalized_request.tools,
                name_map=ProviderToolNameMap(),
            )
        except (ToolCallValidationError, TypeError, ValueError):
            raise provider_error(
                ProviderErrorCategory.MALFORMED_RESPONSE,
                "Gemini conversation history contains an invalid tool message.",
            ) from None
        client = self._get_client()
        declarations = [
            {
                "name": item.name,
                "description": item.description,
                "parameters": item.parameters,
            }
            for item in registered_tools
        ]
        config: dict[str, Any] = {
            "automatic_function_calling": {"disable": True},
            "max_output_tokens": normalized_request.max_output_tokens,
            "tools": [{"function_declarations": declarations}],
        }
        if system_instruction:
            config["system_instruction"] = system_instruction

        try:
            response = client.models.generate_content(
                model=self._configuration.model,
                contents=contents,
                config=config,
            )
        except ProviderFailure:
            raise
        except Exception as error:
            raise self._normalize_sdk_error(error) from None

        try:
            return self._normalize_response(response)
        except ProviderFailure:
            raise
        except (AttributeError, KeyError, TypeError, ValueError):
            raise provider_error(
                ProviderErrorCategory.MALFORMED_RESPONSE,
                "Gemini returned a response that could not be normalized.",
            ) from None

    def close(self) -> None:
        if self._client is not None:
            close = getattr(self._client, "close", None)
            if callable(close):
                close()

    def _get_client(self) -> Any:
        if self._client is not None:
            return self._client
        try:
            from google import genai
        except ImportError:
            raise provider_error(
                ProviderErrorCategory.CONFIGURATION,
                "Install the optional google-genai dependency to use Gemini.",
            ) from None
        try:
            self._client = genai.Client(
                api_key=self._configuration.gemini_api_key,
                http_options={
                    "timeout": int(self._configuration.timeout_seconds * 1000)
                },
            )
        except Exception:
            raise provider_error(
                ProviderErrorCategory.CONFIGURATION,
                "The Gemini client could not be initialized.",
            ) from None
        return self._client

    @staticmethod
    def _build_contents(
        request: ProviderRequest,
    ) -> tuple[list[dict[str, Any]], str]:
        contents: list[dict[str, Any]] = []
        system_parts: list[str] = []
        name_map = ProviderToolNameMap()
        for message in request.messages:
            if message.role == MessageRole.SYSTEM:
                system_parts.append(message.content)
                continue
            if message.role == MessageRole.TOOL:
                if name_map.internal_tool_id(message.tool_name or "") is None:
                    raise provider_error(
                        ProviderErrorCategory.MALFORMED_RESPONSE,
                        "A tool-result message references an unregistered function.",
                    )
                try:
                    validate_tool_result_content(
                        message.content,
                        provider_name=message.tool_name or "",
                        name_map=name_map,
                    )
                except ValueError:
                    raise provider_error(
                        ProviderErrorCategory.MALFORMED_RESPONSE,
                        "A tool-result message is not normalized hardware evidence.",
                    ) from None
                response_data: Any
                try:
                    response_data = json.loads(message.content)
                except json.JSONDecodeError:
                    response_data = {"result": message.content}
                contents.append(
                    {
                        "role": "user",
                        "parts": [
                            {
                                "function_response": {
                                    "name": message.tool_name,
                                    "id": message.tool_call_id,
                                    "response": response_data,
                                }
                            }
                        ],
                    }
                )
                continue

            role = "model" if message.role == MessageRole.ASSISTANT else "user"
            parts: list[dict[str, Any]] = []
            if message.content:
                parts.append({"text": message.content})
            calls = validate_tool_calls(message.tool_calls, name_map=name_map)
            for call in calls:
                arguments = GeminiProvider._arguments_to_object(
                    call.arguments.model_dump(mode="json")
                )
                part: dict[str, Any] = {
                    "function_call": {
                        "id": call.call_id,
                        "name": call.provider_name,
                        "args": arguments,
                    }
                }
                if call.thought_signature is not None:
                    part["thought_signature"] = call.thought_signature
                parts.append(part)
            if parts:
                contents.append({"role": role, "parts": parts})
        return contents, "\n".join(system_parts)

    @staticmethod
    def _arguments_to_object(arguments: str | dict[str, Any]) -> dict[str, Any]:
        value = json.loads(arguments) if isinstance(arguments, str) else arguments
        if not isinstance(value, dict):
            raise ValueError("tool arguments must be an object")
        return value

    def _normalize_response(self, response: Any) -> ProviderResponse:
        raw_text = self._read(response, "text")
        if raw_text is not None and not isinstance(raw_text, str):
            raise TypeError("response text must be a string")
        calls: list[ProviderToolCall] = []
        text_parts: list[str] = []
        for part in self._response_parts(response):
            part_text = self._read(part, "text")
            if isinstance(part_text, str):
                text_parts.append(part_text)
            function_call = self._read(part, "function_call")
            if function_call is None:
                continue
            name = self._read(function_call, "name")
            arguments = self._read(function_call, "args")
            call_id = self._read(function_call, "id")
            thought_signature = self._read_thought_signature(part)
            if not isinstance(name, str) or not isinstance(arguments, (str, dict)):
                raise TypeError("function call fields are malformed")
            calls.append(
                ProviderToolCall(
                    call_id=(
                        call_id
                        if isinstance(call_id, str) and call_id
                        else f"gemini-{uuid.uuid4().hex}"
                    ),
                    name=name,
                    arguments=arguments,
                    thought_signature=thought_signature,
                )
            )

        text = raw_text if raw_text is not None else "".join(text_parts) or None
        usage_metadata = self._read(response, "usage_metadata")
        usage = None
        if usage_metadata is not None:
            usage = TokenUsage(
                input_tokens=self._optional_int(
                    self._read(usage_metadata, "prompt_token_count")
                ),
                output_tokens=self._optional_int(
                    self._read(usage_metadata, "candidates_token_count")
                ),
                total_tokens=self._optional_int(
                    self._read(usage_metadata, "total_token_count")
                ),
            )
        return ProviderResponse(
            provider="gemini",
            model=self._configuration.model,
            text=text,
            tool_calls=tuple(calls),
            usage=usage,
        )

    @classmethod
    def _response_parts(cls, response: Any) -> tuple[Any, ...]:
        candidates = cls._read(response, "candidates") or ()
        parts: list[Any] = []
        for candidate in candidates:
            content = cls._read(candidate, "content")
            parts.extend(cls._read(content, "parts") or ())
        return tuple(parts)

    @classmethod
    def _read_thought_signature(cls, part: Any) -> bytes | None:
        value = cls._read(part, "thought_signature")
        if value is None and isinstance(part, Mapping):
            value = part.get("thoughtSignature")
        if value is None:
            return None
        if isinstance(value, bytes):
            signature = value
        elif isinstance(value, str):
            try:
                signature = base64.b64decode(value, validate=True)
            except (binascii.Error, ValueError):
                raise ValueError("Gemini thought signature is malformed") from None
        else:
            raise TypeError("Gemini thought signature has an invalid type")
        if not 1 <= len(signature) <= 4096:
            raise ValueError("Gemini thought signature exceeds its size limit")
        return signature

    @staticmethod
    def _read(value: Any, key: str) -> Any:
        if isinstance(value, Mapping):
            return value.get(key)
        try:
            return getattr(value, key, None)
        except (AttributeError, ValueError):
            return None

    @staticmethod
    def _optional_int(value: Any) -> int | None:
        if value is None:
            return None
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError("provider token usage is invalid")
        return value

    @staticmethod
    def _normalize_sdk_error(error: Exception) -> ProviderFailure:
        status = getattr(error, "status_code", None)
        if status is None:
            status = getattr(error, "code", None)
        name = type(error).__name__.lower()
        reason = str(getattr(error, "reason", "")).lower()
        if isinstance(error, TimeoutError) or "timeout" in name:
            return provider_error(
                ProviderErrorCategory.TIMEOUT,
                "The Gemini request exceeded its configured timeout.",
            )
        if status in {401, 403} or "unauth" in name:
            return provider_error(
                ProviderErrorCategory.AUTHENTICATION,
                "Gemini rejected the configured credentials.",
            )
        if "quota" in name or "quota" in reason:
            return provider_error(
                ProviderErrorCategory.QUOTA,
                "Gemini reported that the configured quota is unavailable.",
            )
        if status == 429 or "ratelimit" in name:
            return provider_error(
                ProviderErrorCategory.RATE_LIMITED,
                "Gemini rate-limited the request.",
            )
        if isinstance(error, ConnectionError) or "connect" in name:
            return provider_error(
                ProviderErrorCategory.CONNECTION,
                "The Gemini service could not be reached.",
            )
        if status == 404:
            return provider_error(
                ProviderErrorCategory.MISSING_MODEL,
                "Gemini did not find the configured model.",
            )
        if isinstance(status, int) and 400 <= status < 500:
            return provider_error(
                ProviderErrorCategory.PROVIDER_FAILURE,
                f"Gemini rejected the request (HTTP {status}).",
            )
        if isinstance(status, int) and status >= 500:
            return provider_error(
                ProviderErrorCategory.SERVICE_UNAVAILABLE,
                "Gemini is temporarily unavailable.",
            )
        return provider_error(
            ProviderErrorCategory.PROVIDER_FAILURE,
            "Gemini could not complete the request.",
        )
