from __future__ import annotations

import io
import json
from types import SimpleNamespace
from urllib.error import HTTPError, URLError

import pytest

from hardware_assistant.config import LLMConfiguration, ProviderKind
from hardware_assistant.llm.contracts import (
    MessageRole,
    ProviderErrorCategory,
    ProviderFailure,
    ProviderMessage,
    ProviderRequest,
)
from hardware_assistant.llm.evidence import serialize_tool_result
from hardware_assistant.llm.factory import create_provider
from hardware_assistant.llm.gemini import GeminiProvider
from hardware_assistant.llm.ollama import (
    MAX_OLLAMA_RESPONSE_BYTES,
    OllamaProvider,
    _NoRedirectHandler,
)
from hardware_assistant.llm.tool_contracts import (
    ProviderToolNameMap,
    provider_tool_declarations,
)
from hardware_assistant.schemas.common import HardwareError, HardwareErrorCategory
from hardware_assistant.schemas.tools import ToolInvocationError

_SECRET_SENTINEL = "never-print-this-gemini-secret"


def _normalized_tool_result() -> str:
    return serialize_tool_result(
        ToolInvocationError(
            tool_id="hardware.cpu.inspect",
            error=HardwareError(
                category=HardwareErrorCategory.MISSING_UTILITY,
                message="An approved hardware utility is unavailable.",
            ),
        )
    )


def _request(*messages: ProviderMessage) -> ProviderRequest:
    return ProviderRequest(
        messages=messages
        or (ProviderMessage(role=MessageRole.USER, content="Inspect my CPU"),),
        tools=provider_tool_declarations(),
        max_output_tokens=128,
    )


def _gemini_config(**overrides: object) -> LLMConfiguration:
    return LLMConfiguration(
        provider=ProviderKind.GEMINI,
        model="explicit-test-model",
        gemini_api_key=_SECRET_SENTINEL,
        allow_cloud_inference=True,
        **overrides,
    )


class FakeGeminiModels:
    def __init__(self, response: object = None, error: Exception | None = None) -> None:
        self.response = response
        self.error = error
        self.call: dict[str, object] | None = None

    def generate_content(self, **kwargs: object) -> object:
        self.call = kwargs
        if self.error is not None:
            raise self.error
        return self.response


class FakeGeminiClient:
    def __init__(self, models: FakeGeminiModels) -> None:
        self.models = models
        self.closed = False

    def close(self) -> None:
        self.closed = True


def test_gemini_native_calls_and_manual_execution_disabled() -> None:
    name_map = ProviderToolNameMap()
    cpu_name = name_map.provider_name("hardware.cpu.inspect")
    memory_name = name_map.provider_name("hardware.memory.inspect")
    models = FakeGeminiModels(
        response={
            "text": None,
            "candidates": [
                {
                    "content": {
                        "parts": [
                            {
                                "function_call": {
                                    "id": "gemini-call-1",
                                    "name": cpu_name,
                                    "args": {},
                                },
                                "thought_signature": b"\x00cpu-signature",
                            },
                            {
                                "function_call": {
                                    "id": "gemini-call-2",
                                    "name": memory_name,
                                    "args": {},
                                },
                                "thoughtSignature": "bWVtb3J5LXNpZw==",
                            },
                        ]
                    }
                }
            ],
            "usage_metadata": {
                "prompt_token_count": 13,
                "candidates_token_count": 5,
                "total_token_count": 18,
            },
        }
    )
    client = FakeGeminiClient(models)
    provider = GeminiProvider(_gemini_config(), client=client)
    response = provider.generate(_request())

    assert response.provider == "gemini"
    assert response.text is None
    assert [call.call_id for call in response.tool_calls] == [
        "gemini-call-1",
        "gemini-call-2",
    ]
    assert response.tool_calls[0].thought_signature == b"\x00cpu-signature"
    assert response.tool_calls[1].thought_signature == b"memory-sig"
    assert response.usage is not None
    assert response.usage.total_tokens == 18
    assert models.call is not None
    config = models.call["config"]
    assert isinstance(config, dict)
    assert config["automatic_function_calling"] == {"disable": True}
    assert len(config["tools"][0]["function_declarations"]) == 10
    assert client.closed is False
    provider.close()
    assert client.closed is True


def test_gemini_builds_native_function_result_messages() -> None:
    name_map = ProviderToolNameMap()
    function_name = name_map.provider_name("hardware.cpu.inspect")
    models = FakeGeminiModels(response={"text": "Acknowledged.", "candidates": []})
    provider = GeminiProvider(_gemini_config(), client=FakeGeminiClient(models))
    request = _request(
        ProviderMessage(role=MessageRole.SYSTEM, content="Use evidence only."),
        ProviderMessage(role=MessageRole.USER, content="Inspect my CPU."),
        ProviderMessage(
            role=MessageRole.ASSISTANT,
            tool_calls=(
                {
                    "call_id": "cpu-call",
                    "name": function_name,
                    "arguments": "{}",
                    "thought_signature": b"\x00opaque-signature",
                },
            ),
        ),
        ProviderMessage(
            role=MessageRole.TOOL,
            tool_call_id="cpu-call",
            tool_name=function_name,
            content=_normalized_tool_result(),
        ),
    )

    result = provider.generate(request)

    assert result.text == "Acknowledged."
    assert models.call is not None
    assert (
        models.call["contents"][1]["parts"][0]["function_call"]["name"] == function_name
    )
    assert models.call["contents"][1]["parts"][0]["function_call"]["id"] == "cpu-call"
    assert (
        models.call["contents"][1]["parts"][0]["thought_signature"]
        == b"\x00opaque-signature"
    )
    function_result = models.call["contents"][2]["parts"][0]["function_response"]
    assert function_result["name"] == function_name
    assert function_result["id"] == "cpu-call"
    assert function_result["response"]["kind"] == "invocation_error"
    assert models.call["config"]["system_instruction"] == "Use evidence only."


def test_gemini_only_receives_tools_declared_by_the_agent_request() -> None:
    declarations = provider_tool_declarations()
    cpu_name = ProviderToolNameMap().provider_name("hardware.cpu.inspect")
    cpu_declaration = next(item for item in declarations if item.name == cpu_name)
    models = FakeGeminiModels(response={"text": "CPU evidence received."})
    provider = GeminiProvider(_gemini_config(), client=FakeGeminiClient(models))

    provider.generate(
        ProviderRequest(
            messages=(ProviderMessage(role=MessageRole.USER, content="Inspect CPU"),),
            tools=(cpu_declaration,),
            max_output_tokens=64,
        )
    )

    assert models.call is not None
    declarations_sent = models.call["config"]["tools"][0]["function_declarations"]
    assert [item["name"] for item in declarations_sent] == [cpu_name]


@pytest.mark.parametrize(
    "signature",
    ["not-base64!", b"", b"x" * 4097, 42],
)
def test_gemini_rejects_malformed_or_oversized_thought_signatures(
    signature: object,
) -> None:
    function_name = ProviderToolNameMap().provider_name("hardware.cpu.inspect")
    response = {
        "text": None,
        "candidates": [
            {
                "content": {
                    "parts": [
                        {
                            "function_call": {
                                "id": "cpu-call",
                                "name": function_name,
                                "args": {},
                            },
                            "thought_signature": signature,
                        }
                    ]
                }
            }
        ],
    }
    provider = GeminiProvider(
        _gemini_config(),
        client=FakeGeminiClient(FakeGeminiModels(response=response)),
    )

    with pytest.raises(ProviderFailure) as failure:
        provider.generate(_request())

    assert failure.value.error.category == ProviderErrorCategory.MALFORMED_RESPONSE


def test_gemini_client_uses_configured_timeout_without_exposing_credentials(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    created: dict[str, object] = {}
    fake_google = SimpleNamespace()
    fake_genai = SimpleNamespace(
        Client=lambda **kwargs: created.update(kwargs) or object()
    )
    fake_google.genai = fake_genai
    monkeypatch.setitem(__import__("sys").modules, "google", fake_google)

    provider = GeminiProvider(_gemini_config(timeout_seconds=7.5))
    provider._get_client()

    assert created["api_key"] == _SECRET_SENTINEL
    assert created["http_options"] == {"timeout": 7500}
    assert _SECRET_SENTINEL not in repr(_gemini_config())


@pytest.mark.parametrize(
    ("error", "category"),
    [
        (TimeoutError(_SECRET_SENTINEL), ProviderErrorCategory.TIMEOUT),
        (
            type("AuthError", (Exception,), {"status_code": 401})(_SECRET_SENTINEL),
            ProviderErrorCategory.AUTHENTICATION,
        ),
        (
            type("QuotaExceeded", (Exception,), {"status_code": 429})(_SECRET_SENTINEL),
            ProviderErrorCategory.QUOTA,
        ),
        (
            type("RateLimitError", (Exception,), {"status_code": 429})(
                _SECRET_SENTINEL
            ),
            ProviderErrorCategory.RATE_LIMITED,
        ),
        (
            type("ServiceError", (Exception,), {"status_code": 503})(_SECRET_SENTINEL),
            ProviderErrorCategory.SERVICE_UNAVAILABLE,
        ),
        (
            type("NotFoundError", (Exception,), {"code": 404})(_SECRET_SENTINEL),
            ProviderErrorCategory.MISSING_MODEL,
        ),
        (
            type("BadRequestError", (Exception,), {"code": 400})(_SECRET_SENTINEL),
            ProviderErrorCategory.PROVIDER_FAILURE,
        ),
        (ConnectionError(_SECRET_SENTINEL), ProviderErrorCategory.CONNECTION),
    ],
)
def test_gemini_provider_failures_are_structured_and_redacted(
    error: Exception,
    category: ProviderErrorCategory,
) -> None:
    provider = GeminiProvider(
        _gemini_config(),
        client=FakeGeminiClient(FakeGeminiModels(error=error)),
    )

    with pytest.raises(ProviderFailure) as failure:
        provider.generate(_request())

    assert failure.value.error.category == category
    assert _SECRET_SENTINEL not in str(failure.value)
    assert _SECRET_SENTINEL not in repr(failure.value)
    if category == ProviderErrorCategory.PROVIDER_FAILURE:
        assert "HTTP 400" in failure.value.error.message


def test_gemini_rejects_malformed_response_and_invalid_history_before_request() -> None:
    models = FakeGeminiModels(response={"text": None, "candidates": []})
    provider = GeminiProvider(_gemini_config(), client=FakeGeminiClient(models))
    with pytest.raises(ProviderFailure) as failure:
        provider.generate(_request())
    assert failure.value.error.category == ProviderErrorCategory.MALFORMED_RESPONSE

    bad_history = _request(
        ProviderMessage(
            role=MessageRole.ASSISTANT,
            tool_calls=(
                {
                    "call_id": "bad",
                    "name": "tool_run_shell",
                    "arguments": "{}",
                },
            ),
        )
    )
    previous_call = models.call
    with pytest.raises(ProviderFailure):
        provider.generate(bad_history)
    assert models.call is previous_call

    raw_tool_result = _request(
        ProviderMessage(
            role=MessageRole.TOOL,
            tool_call_id="cpu-call",
            tool_name=ProviderToolNameMap().provider_name("hardware.cpu.inspect"),
            content="raw stdout: CPU model",
        )
    )
    with pytest.raises(ProviderFailure):
        provider.generate(raw_tool_result)
    assert models.call is previous_call


def test_cloud_provider_requires_explicit_opt_in_and_credentials() -> None:
    configuration = LLMConfiguration(
        provider=ProviderKind.GEMINI,
        model="explicit-test-model",
        gemini_api_key=_SECRET_SENTINEL,
    )
    with pytest.raises(ProviderFailure) as disabled:
        create_provider(configuration)
    assert disabled.value.error.category == ProviderErrorCategory.CLOUD_DISABLED
    assert not isinstance(create_provider(LLMConfiguration()), GeminiProvider)

    missing_key = LLMConfiguration(
        provider=ProviderKind.GEMINI,
        model="explicit-test-model",
        allow_cloud_inference=True,
    )
    with pytest.raises(ProviderFailure) as missing:
        create_provider(missing_key)
    assert missing.value.error.category == ProviderErrorCategory.MISSING_API_KEY


def test_configuration_parsing_defaults_to_fake_and_redacts_secrets() -> None:
    configuration = LLMConfiguration.from_env({"GEMINI_API_KEY": _SECRET_SENTINEL})
    assert configuration.provider == ProviderKind.FAKE
    assert configuration.allow_cloud_inference is False
    assert _SECRET_SENTINEL not in repr(configuration)
    assert (
        LLMConfiguration.from_env(
            {
                "LLM_PROVIDER": "gemini",
                "ALLOW_CLOUD_INFERENCE": "true",
                "GEMINI_API_KEY": _SECRET_SENTINEL,
                "LLM_MODEL": "explicit-model",
            }
        ).allow_cloud_inference
        is True
    )
    with pytest.raises(ValueError, match="ALLOW_CLOUD_INFERENCE"):
        LLMConfiguration.from_env({"ALLOW_CLOUD_INFERENCE": "yes"})


def test_ollama_native_tool_calls_and_tool_result_messages() -> None:
    name_map = ProviderToolNameMap()
    cpu_name = name_map.provider_name("hardware.cpu.inspect")
    memory_name = name_map.provider_name("hardware.memory.inspect")
    response_body = json.dumps(
        {
            "model": "installed-fixture-model",
            "message": {
                "content": "",
                "tool_calls": [
                    {
                        "type": "function",
                        "function": {"name": cpu_name, "arguments": {}},
                    },
                    {
                        "type": "function",
                        "function": {"name": memory_name, "arguments": {}},
                    },
                ],
            },
            "prompt_eval_count": 9,
            "eval_count": 3,
        }
    ).encode()

    class FakeOpener:
        def __init__(self) -> None:
            self.request = None
            self.timeout = None

        def open(self, request: object, timeout: float) -> io.BytesIO:
            self.request = request
            self.timeout = timeout
            return io.BytesIO(response_body)

    opener = FakeOpener()
    configuration = LLMConfiguration(
        provider=ProviderKind.OLLAMA,
        model="installed-fixture-model",
        timeout_seconds=4.5,
    )
    provider = OllamaProvider(configuration, opener=opener)
    result = provider.generate(_request())

    assert result.provider == "ollama"
    assert len(result.tool_calls) == 2
    assert result.usage is not None and result.usage.input_tokens == 9
    assert opener.timeout == 4.5
    assert opener.request.full_url == "http://127.0.0.1:11434/api/chat"
    body = json.loads(opener.request.data)
    assert body["stream"] is False
    assert len(body["tools"]) == 10
    assert body["messages"][0]["content"] == "Inspect my CPU"
    assert "/proc/" not in json.dumps(body["tools"])
    assert "lscpu" not in json.dumps(body["tools"])

    tool_result = ProviderMessage(
        role=MessageRole.TOOL,
        tool_call_id="previous-call",
        tool_name=cpu_name,
        content=_normalized_tool_result(),
    )
    provider._convert_messages(_request(tool_result))
    converted = provider._convert_messages(_request(tool_result))[0]
    assert converted["role"] == "tool"
    assert converted["tool_name"] == cpu_name


def test_ollama_accepts_text_continuation_without_tool_calls_field() -> None:
    cpu_name = ProviderToolNameMap().provider_name("hardware.cpu.inspect")
    tool_result = ProviderMessage(
        role=MessageRole.TOOL,
        tool_call_id="previous-call",
        tool_name=cpu_name,
        content=_normalized_tool_result(),
    )

    class FakeOpener:
        def open(self, request: object, timeout: float) -> io.BytesIO:
            return io.BytesIO(
                b'{"message":{"role":"assistant","content":"CPU evidence received."}}'
            )

    configuration = LLMConfiguration(
        provider=ProviderKind.OLLAMA,
        model="installed-fixture-model",
    )
    result = OllamaProvider(configuration, opener=FakeOpener()).generate(
        _request(tool_result)
    )

    assert result.text == "CPU evidence received."
    assert result.tool_calls == ()


def test_ollama_only_receives_tools_declared_by_the_agent_request() -> None:
    cpu_name = ProviderToolNameMap().provider_name("hardware.cpu.inspect")
    cpu_declaration = next(
        item for item in provider_tool_declarations() if item.name == cpu_name
    )

    class FakeOpener:
        def __init__(self) -> None:
            self.request = None

        def open(self, request: object, timeout: float) -> io.BytesIO:
            self.request = request
            return io.BytesIO(
                b'{"model":"fixture","message":{"content":"ok","tool_calls":[]}}'
            )

    opener = FakeOpener()
    provider = OllamaProvider(
        LLMConfiguration(provider=ProviderKind.OLLAMA, model="fixture-model"),
        opener=opener,
    )
    provider.generate(
        ProviderRequest(
            messages=(ProviderMessage(role=MessageRole.USER, content="Inspect CPU"),),
            tools=(cpu_declaration,),
            max_output_tokens=64,
        )
    )

    assert opener.request is not None
    body = json.loads(opener.request.data)
    assert [item["function"]["name"] for item in body["tools"]] == [cpu_name]


@pytest.mark.parametrize(
    ("error", "category"),
    [
        (TimeoutError(), ProviderErrorCategory.TIMEOUT),
        (URLError("connection detail"), ProviderErrorCategory.CONNECTION),
        (
            HTTPError(
                "http://127.0.0.1:11434/api/chat",
                404,
                "not found",
                {},
                io.BytesIO(b'{"error":"model not found"}'),
            ),
            ProviderErrorCategory.MISSING_MODEL,
        ),
        (
            HTTPError(
                "http://127.0.0.1:11434/api/chat",
                400,
                "bad request",
                {},
                io.BytesIO(b'{"error":"model does not support tools"}'),
            ),
            ProviderErrorCategory.UNSUPPORTED_TOOL_CALLING,
        ),
    ],
)
def test_ollama_connection_model_and_capability_errors_are_structured(
    error: Exception,
    category: ProviderErrorCategory,
) -> None:
    class RaisingOpener:
        def open(self, *_args: object, **_kwargs: object) -> object:
            raise error

    provider = OllamaProvider(
        LLMConfiguration(
            provider=ProviderKind.OLLAMA,
            model="fixture-model",
        ),
        opener=RaisingOpener(),
    )
    with pytest.raises(ProviderFailure) as failure:
        provider.generate(_request())
    assert failure.value.error.category == category


def test_ollama_rejects_large_and_malformed_responses() -> None:
    class FakeOpener:
        def __init__(self, data: bytes) -> None:
            self.data = data

        def open(self, *_args: object, **_kwargs: object) -> io.BytesIO:
            return io.BytesIO(self.data)

    configuration = LLMConfiguration(
        provider=ProviderKind.OLLAMA,
        model="fixture-model",
    )
    large = OllamaProvider(
        configuration,
        opener=FakeOpener(b"x" * (MAX_OLLAMA_RESPONSE_BYTES + 1)),
    )
    with pytest.raises(ProviderFailure) as too_large:
        large.generate(_request())
    assert too_large.value.error.category == ProviderErrorCategory.MALFORMED_RESPONSE

    malformed = OllamaProvider(configuration, opener=FakeOpener(b"{"))
    with pytest.raises(ProviderFailure) as bad_json:
        malformed.generate(_request())
    assert bad_json.value.error.category == ProviderErrorCategory.MALFORMED_RESPONSE


def test_ollama_refuses_redirects_and_non_loopback_endpoints() -> None:
    assert (
        _NoRedirectHandler().redirect_request(
            None, None, 302, "redirect", {}, "https://example.invalid"
        )
        is None
    )
    with pytest.raises(ValueError, match="loopback"):
        LLMConfiguration(
            provider=ProviderKind.OLLAMA,
            model="fixture-model",
            ollama_base_url="https://example.invalid",
        )
    with pytest.raises(ValueError, match="valid HTTP"):
        LLMConfiguration(
            provider=ProviderKind.OLLAMA,
            model="fixture-model",
            ollama_base_url="http://user:password@127.0.0.1:11434",
        )
