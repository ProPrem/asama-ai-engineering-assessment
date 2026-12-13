from __future__ import annotations

import json
import uuid
from collections.abc import Mapping
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import (
    HTTPRedirectHandler,
    ProxyHandler,
    Request,
    build_opener,
)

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

MAX_OLLAMA_RESPONSE_BYTES = 256 * 1024
MAX_OLLAMA_REQUEST_BYTES = 256 * 1024


class _NoRedirectHandler(HTTPRedirectHandler):
    def redirect_request(
        self,
        request: Request,
        response: Any,
        code: int,
        message: str,
        headers: Any,
        new_url: str,
    ) -> None:
        return None


class OllamaProvider:
    def __init__(
        self,
        configuration: LLMConfiguration,
        *,
        opener: Any | None = None,
    ) -> None:
        if not configuration.model:
            raise provider_error(
                ProviderErrorCategory.CONFIGURATION,
                "LLM_MODEL must explicitly select an installed Ollama model.",
            )
        self._configuration = configuration
        self._opener = opener or build_opener(
            ProxyHandler({}),
            _NoRedirectHandler(),
        )
        self._name_map = ProviderToolNameMap()

    @property
    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            provider="ollama",
            native_tool_calling=True,
            tool_result_messages=True,
            cloud=False,
            maximum_tool_calls=10,
        )

    def generate(self, request: ProviderRequest) -> ProviderResponse:
        normalized_request = ProviderRequest.model_validate(request)
        try:
            messages = self._convert_messages(normalized_request)
            registered_tools = validate_provider_tool_declarations(
                normalized_request.tools,
                name_map=self._name_map,
            )
        except ToolCallValidationError:
            raise provider_error(
                ProviderErrorCategory.MALFORMED_RESPONSE,
                "Ollama conversation history contains an invalid tool message.",
            ) from None
        tools = [
            {
                "type": "function",
                "function": {
                    "name": item.name,
                    "description": item.description,
                    "parameters": item.parameters,
                },
            }
            for item in registered_tools
        ]
        body = json.dumps(
            {
                "model": self._configuration.model,
                "messages": messages,
                "tools": tools,
                "stream": False,
                "options": {
                    "num_predict": self._configuration.max_output_tokens,
                },
            },
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
        ).encode("utf-8")
        if len(body) > MAX_OLLAMA_REQUEST_BYTES:
            raise provider_error(
                ProviderErrorCategory.REQUEST_TOO_LARGE,
                "The Ollama request exceeds the configured size limit.",
            )
        request_object = Request(
            self._endpoint(),
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            with self._opener.open(
                request_object,
                timeout=self._configuration.timeout_seconds,
            ) as response:
                response_body = response.read(MAX_OLLAMA_RESPONSE_BYTES + 1)
        except HTTPError as error:
            body_sample = error.read(8192).decode("utf-8", errors="replace")
            raise self._http_error(error.code, body_sample) from None
        except TimeoutError:
            raise provider_error(
                ProviderErrorCategory.TIMEOUT,
                "The Ollama request exceeded its configured timeout.",
            ) from None
        except URLError:
            raise provider_error(
                ProviderErrorCategory.CONNECTION,
                "The configured Ollama endpoint could not be reached.",
            ) from None
        except OSError:
            raise provider_error(
                ProviderErrorCategory.CONNECTION,
                "The configured Ollama endpoint could not be reached.",
            ) from None

        if len(response_body) > MAX_OLLAMA_RESPONSE_BYTES:
            raise provider_error(
                ProviderErrorCategory.MALFORMED_RESPONSE,
                "Ollama response exceeds the configured size limit.",
            )
        try:
            decoded = json.loads(response_body)
            return self._normalize_response(decoded)
        except ProviderFailure:
            raise
        except (json.JSONDecodeError, KeyError, TypeError, ValueError):
            raise provider_error(
                ProviderErrorCategory.MALFORMED_RESPONSE,
                "Ollama returned a response that could not be normalized.",
            ) from None

    def _endpoint(self) -> str:
        base_url = self._configuration.ollama_base_url.rstrip("/")
        return f"{base_url}/api/chat"

    def _convert_messages(self, request: ProviderRequest) -> list[dict[str, Any]]:
        converted: list[dict[str, Any]] = []
        for message in request.messages:
            if message.role == MessageRole.TOOL:
                if self._name_map.internal_tool_id(message.tool_name or "") is None:
                    raise provider_error(
                        ProviderErrorCategory.MALFORMED_RESPONSE,
                        "A tool-result message references an unregistered function.",
                    )
                try:
                    validate_tool_result_content(
                        message.content,
                        provider_name=message.tool_name or "",
                        name_map=self._name_map,
                    )
                except ValueError:
                    raise provider_error(
                        ProviderErrorCategory.MALFORMED_RESPONSE,
                        "A tool-result message is not normalized hardware evidence.",
                    ) from None
                converted.append(
                    {
                        "role": "tool",
                        "tool_name": message.tool_name,
                        "content": message.content,
                    }
                )
                continue
            role = message.role.value
            normalized_message: dict[str, Any] = {
                "role": role,
                "content": message.content,
            }
            if message.tool_calls:
                calls = validate_tool_calls(
                    message.tool_calls,
                    name_map=self._name_map,
                )
                normalized_message["tool_calls"] = [
                    {
                        "type": "function",
                        "function": {
                            "name": call.provider_name,
                            "arguments": call.arguments.model_dump(mode="json"),
                        },
                    }
                    for call in calls
                ]
            converted.append(normalized_message)
        return converted

    def _normalize_response(self, response: Any) -> ProviderResponse:
        if not isinstance(response, Mapping):
            raise TypeError("response must be an object")
        message = response.get("message")
        if not isinstance(message, Mapping):
            raise TypeError("response message must be an object")
        text = message.get("content")
        if not isinstance(text, str):
            raise TypeError("response content must be text")
        raw_calls = message.get("tool_calls", [])
        if not isinstance(raw_calls, list):
            raise TypeError("tool calls must be a list")
        if len(raw_calls) > 10:
            raise ValueError("too many tool calls")

        normalized_calls: list[ProviderToolCall] = []
        for raw_call in raw_calls:
            if not isinstance(raw_call, Mapping):
                raise TypeError("tool call must be an object")
            function = raw_call.get("function")
            if not isinstance(function, Mapping):
                raise TypeError("function call details must be an object")
            name = function.get("name")
            arguments = function.get("arguments")
            if not isinstance(name, str) or not isinstance(arguments, (str, dict)):
                raise TypeError("function call fields are malformed")
            normalized_calls.append(
                ProviderToolCall(
                    call_id=f"ollama-{uuid.uuid4().hex}",
                    name=name,
                    arguments=arguments,
                )
            )

        usage = TokenUsage(
            input_tokens=self._optional_int(response.get("prompt_eval_count")),
            output_tokens=self._optional_int(response.get("eval_count")),
        )
        if usage.input_tokens is None and usage.output_tokens is None:
            usage = None
        model = response.get("model", self._configuration.model)
        if not isinstance(model, str) or not model:
            raise TypeError("response model must be a non-empty string")
        return ProviderResponse(
            provider="ollama",
            model=model,
            text=text,
            tool_calls=tuple(normalized_calls),
            usage=usage,
        )

    @staticmethod
    def _optional_int(value: Any) -> int | None:
        if value is None:
            return None
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError("provider token usage is invalid")
        return value

    @staticmethod
    def _http_error(status: int, body: str) -> ProviderFailure:
        lowered = body.lower()
        if status in {401, 403}:
            return provider_error(
                ProviderErrorCategory.AUTHENTICATION,
                "The Ollama endpoint rejected the request.",
            )
        if status == 404:
            return provider_error(
                ProviderErrorCategory.MISSING_MODEL,
                "The configured Ollama model is not available.",
            )
        if status == 429:
            return provider_error(
                ProviderErrorCategory.RATE_LIMITED,
                "The Ollama endpoint rate-limited the request.",
            )
        if status == 400 and any(
            marker in lowered
            for marker in (
                "does not support tools",
                "tool calling is not supported",
                "tools are not supported",
            )
        ):
            return provider_error(
                ProviderErrorCategory.UNSUPPORTED_TOOL_CALLING,
                "The configured Ollama model does not support tool calling.",
            )
        if status >= 500:
            return provider_error(
                ProviderErrorCategory.SERVICE_UNAVAILABLE,
                "The Ollama service is temporarily unavailable.",
            )
        return provider_error(
            ProviderErrorCategory.PROVIDER_FAILURE,
            "The Ollama endpoint rejected the request.",
        )
