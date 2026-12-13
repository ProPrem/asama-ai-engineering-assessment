from __future__ import annotations

import json
from time import monotonic
from typing import TYPE_CHECKING, Any

from hardware_assistant.config import LLMConfiguration
from hardware_assistant.llm.contracts import (
    MessageRole,
    ProviderCapabilities,
    ProviderErrorCategory,
    ProviderRequest,
    ProviderResponse,
    ProviderToolCall,
    TokenUsage,
    provider_error,
)
from hardware_assistant.llm.evidence import validate_tool_result_content
from hardware_assistant.llm.tool_contracts import (
    ProviderToolNameMap,
    validate_provider_tool_declarations,
    validate_tool_calls,
)

if TYPE_CHECKING:
    import httpx

GROQ_ENDPOINT = "https://api.groq.com/openai/v1/chat/completions"
SUPPORTED_MODELS = frozenset({"openai/gpt-oss-20b", "openai/gpt-oss-120b"})
MAX_PAYLOAD_BYTES = 256 * 1024


class GroqProvider:
    def __init__(
        self, configuration: LLMConfiguration, *, client: httpx.Client | None = None
    ) -> None:
        if not configuration.allow_cloud_inference:
            raise provider_error(
                ProviderErrorCategory.CLOUD_DISABLED,
                "Cloud inference is disabled; explicitly set "
                "ALLOW_CLOUD_INFERENCE=true.",
            )
        if not configuration.groq_api_key:
            raise provider_error(
                ProviderErrorCategory.MISSING_API_KEY,
                "Groq credentials are not configured.",
            )
        if configuration.model not in SUPPORTED_MODELS:
            raise provider_error(
                ProviderErrorCategory.CONFIGURATION,
                "LLM_MODEL must explicitly select a supported Groq GPT-OSS model.",
            )
        try:
            import httpx

            self._client = (
                client
                if client is not None
                else httpx.Client(
                    transport=httpx.HTTPTransport(
                        http2=True, verify=True, trust_env=False, retries=0
                    ),
                    trust_env=False,
                    follow_redirects=False,
                    timeout=configuration.timeout_seconds,
                )
            )
        except ImportError:
            raise provider_error(
                ProviderErrorCategory.CONFIGURATION,
                "Groq requires the optional hardware-assistant[groq] dependency.",
            ) from None
        self._httpx = httpx
        self._configuration = configuration
        self._name_map = ProviderToolNameMap()

    @property
    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            provider="groq",
            native_tool_calling=True,
            tool_result_messages=True,
            cloud=True,
            maximum_tool_calls=1,
        )

    def close(self) -> None:
        self._client.close()

    def generate(self, request: ProviderRequest) -> ProviderResponse:
        try:
            payload = self._encode_request(request)
        except (TypeError, ValueError, RecursionError):
            raise provider_error(
                ProviderErrorCategory.MALFORMED_RESPONSE,
                "The Groq request contains invalid tool declarations or history.",
            ) from None
        if len(payload) > MAX_PAYLOAD_BYTES:
            raise provider_error(
                ProviderErrorCategory.REQUEST_TOO_LARGE,
                "The Groq request exceeded its byte limit.",
            )

        timeout = self._configuration.timeout_seconds
        deadline = monotonic() + timeout
        data = bytearray()
        try:
            with self._client.stream(
                "POST",
                GROQ_ENDPOINT,
                content=payload,
                headers={
                    "Authorization": f"Bearer {self._configuration.groq_api_key}",
                    "Content-Type": "application/json",
                    "Accept-Encoding": "identity",
                },
                follow_redirects=False,
                timeout=timeout,
            ) as response:
                if response.status_code != 200:
                    raise self._http_error(response.status_code)
                if response.headers.get("content-encoding", "identity") != "identity":
                    raise provider_error(
                        ProviderErrorCategory.MALFORMED_RESPONSE,
                        "Groq returned an unsupported response encoding.",
                    )
                for chunk in response.iter_raw(chunk_size=8192):
                    if monotonic() >= deadline:
                        raise self._httpx.TimeoutException("Groq response deadline")
                    if len(data) + len(chunk) > MAX_PAYLOAD_BYTES:
                        raise provider_error(
                            ProviderErrorCategory.MALFORMED_RESPONSE,
                            "The Groq response exceeded its byte limit.",
                        )
                    data.extend(chunk)
        except self._httpx.TimeoutException:
            raise provider_error(
                ProviderErrorCategory.TIMEOUT, "The Groq request timed out."
            ) from None
        except self._httpx.RequestError:
            raise provider_error(
                ProviderErrorCategory.CONNECTION, "The Groq request could not connect."
            ) from None

        try:
            decoded = self._decode_response(json.loads(data))
            prior_ids = {
                call.call_id
                for message in request.messages
                for call in message.tool_calls
            }
            if any(call.call_id in prior_ids for call in decoded.tool_calls):
                raise ValueError("repeated Groq call ID")
            return decoded
        except (
            AttributeError,
            IndexError,
            KeyError,
            TypeError,
            ValueError,
            RecursionError,
        ):
            raise provider_error(
                ProviderErrorCategory.MALFORMED_RESPONSE,
                "Groq returned a response that could not be normalized.",
            ) from None

    def _encode_request(self, request: ProviderRequest) -> bytes:
        request = ProviderRequest.model_validate(request)
        declarations = validate_provider_tool_declarations(
            request.tools, name_map=self._name_map
        )
        allowed_names = {tool.name for tool in declarations}
        messages: list[dict[str, Any]] = []
        completed: set[str] = set()
        seen_call_ids: set[str] = set()
        pending_result: dict[str, str] = {}
        for message in request.messages:
            wire: dict[str, Any] = {
                "role": message.role.value,
                "content": message.content,
            }
            if message.role == MessageRole.TOOL:
                call_id = message.tool_call_id or ""
                name = message.tool_name or ""
                if pending_result.pop(call_id, None) != name:
                    raise ValueError("uncorrelated tool result")
                validate_tool_result_content(
                    message.content, provider_name=name, name_map=self._name_map
                )
                wire["tool_call_id"] = call_id
                wire["name"] = name
                completed.add(name)
            elif pending_result:
                raise ValueError("missing tool result")
            elif message.tool_calls:
                if len(message.tool_calls) != 1:
                    raise ValueError("Groq supports sequential tool calls")
                (call,) = validate_tool_calls(
                    message.tool_calls, name_map=self._name_map
                )
                if (
                    call.provider_name not in allowed_names
                    or call.provider_name in completed
                    or call.call_id in seen_call_ids
                ):
                    raise ValueError("invalid historical tool call")
                seen_call_ids.add(call.call_id)
                pending_result[call.call_id] = call.provider_name
                wire["content"] = message.content or None
                wire["tool_calls"] = [
                    {
                        "id": call.call_id,
                        "type": "function",
                        "function": {
                            "name": call.provider_name,
                            "arguments": call.arguments.model_dump_json(),
                        },
                    }
                ]
            messages.append(wire)
        if pending_result:
            raise ValueError("missing tool result")

        remaining = tuple(tool for tool in declarations if tool.name not in completed)
        body: dict[str, Any] = {
            "model": self._configuration.model,
            "messages": messages,
            "stream": False,
            "max_completion_tokens": min(
                request.max_output_tokens, self._configuration.max_output_tokens
            ),
        }
        if declarations:
            body["tools"] = [
                {"type": "function", "function": tool.model_dump(mode="json")}
                for tool in remaining or declarations
            ]
            body["tool_choice"] = "required" if remaining else "none"
        return json.dumps(body, ensure_ascii=False, allow_nan=False).encode("utf-8")

    def _decode_response(self, data: dict[str, Any]) -> ProviderResponse:
        if data["model"] != self._configuration.model or len(data["choices"]) != 1:
            raise ValueError("unexpected Groq model or choice count")
        choice = data["choices"][0]
        message = choice["message"]
        if message["role"] != "assistant":
            raise ValueError("unexpected Groq response role")
        raw_calls = message.get("tool_calls")
        if raw_calls is None:
            raw_calls = []
        if not isinstance(raw_calls, list) or len(raw_calls) > 1:
            raise ValueError("invalid sequential call list")
        if choice["finish_reason"] != ("tool_calls" if raw_calls else "stop"):
            raise ValueError("incomplete Groq response")
        calls = []
        for raw in raw_calls:
            function = raw["function"]
            if raw["type"] != "function" or not isinstance(function["arguments"], str):
                raise ValueError("invalid Groq function fields")
            calls.append(
                ProviderToolCall(
                    call_id=raw["id"],
                    name=function["name"],
                    arguments=function["arguments"],
                )
            )
        usage = data.get("usage")
        return ProviderResponse(
            provider="groq",
            model=data["model"],
            text=message.get("content"),
            tool_calls=tuple(calls),
            usage=TokenUsage(
                input_tokens=usage.get("prompt_tokens"),
                output_tokens=usage.get("completion_tokens"),
                total_tokens=usage.get("total_tokens"),
            )
            if isinstance(usage, dict)
            else None,
        )

    @staticmethod
    def _http_error(status: int):
        categories = {
            401: ProviderErrorCategory.AUTHENTICATION,
            402: ProviderErrorCategory.QUOTA,
            403: ProviderErrorCategory.AUTHENTICATION,
            404: ProviderErrorCategory.MISSING_MODEL,
            408: ProviderErrorCategory.TIMEOUT,
            413: ProviderErrorCategory.REQUEST_TOO_LARGE,
            429: ProviderErrorCategory.RATE_LIMITED,
        }
        category = categories.get(status, ProviderErrorCategory.PROVIDER_FAILURE)
        if 500 <= status <= 599:
            category = ProviderErrorCategory.SERVICE_UNAVAILABLE
        return provider_error(category, f"Groq rejected the request (HTTP {status}).")
