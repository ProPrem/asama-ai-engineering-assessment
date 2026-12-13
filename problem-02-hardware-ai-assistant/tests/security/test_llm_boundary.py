from __future__ import annotations

from typing import Any

import pytest

from hardware_assistant.config import LLMConfiguration, ProviderKind
from hardware_assistant.llm.contracts import (
    MessageRole,
    ProviderErrorCategory,
    ProviderFailure,
    ProviderMessage,
    ProviderRequest,
    ProviderResponse,
    ProviderToolCall,
)
from hardware_assistant.llm.evidence import serialize_tool_result
from hardware_assistant.llm.fake import FakeProvider
from hardware_assistant.llm.ollama import OllamaProvider
from hardware_assistant.llm.tool_contracts import (
    ProviderToolNameMap,
    ToolCallValidationError,
    validate_tool_calls,
)
from hardware_assistant.schemas.common import HardwareError, HardwareErrorCategory
from hardware_assistant.schemas.tools import ToolInvocationError


class HardwareServiceSpy:
    def __init__(self) -> None:
        self.calls: list[object] = []

    def invoke(self, payload: object) -> object:
        self.calls.append(payload)
        return object()


@pytest.mark.parametrize(
    "tool_call",
    [
        ProviderToolCall(
            call_id="unknown-call",
            name="tool_unknown",
            arguments="{}",
        ),
        ProviderToolCall(
            call_id="command-call",
            name=ProviderToolNameMap().provider_name("hardware.cpu.inspect") or "",
            arguments='{"command":"whoami"}',
        ),
        ProviderToolCall(
            call_id="path-call",
            name=ProviderToolNameMap().provider_name("hardware.cpu.inspect") or "",
            arguments='{"path":"/etc/passwd"}',
        ),
    ],
)
def test_rejected_provider_calls_never_reach_hardware_service(
    tool_call: ProviderToolCall,
) -> None:
    fake = FakeProvider(
        (
            ProviderResponse(
                provider="fake",
                model="security-fixture",
                tool_calls=(tool_call,),
            ),
        )
    )
    request = ProviderRequest(
        messages=(ProviderMessage(role=MessageRole.USER, content="Inspect hardware"),),
        max_output_tokens=32,
    )
    response = fake.generate(request)
    service = HardwareServiceSpy()

    with pytest.raises(ToolCallValidationError):
        validated = validate_tool_calls(response.tool_calls)
        for call in validated:
            service.invoke(call.to_service_request())

    assert service.calls == []


def test_untrusted_ollama_history_is_rejected_before_http_request() -> None:
    class NetworkSpy:
        def __init__(self) -> None:
            self.open_calls = 0

        def open(self, *_args: Any, **_kwargs: Any) -> object:
            self.open_calls += 1
            raise AssertionError("Invalid history must be rejected before HTTP.")

    name_map = ProviderToolNameMap()
    request = ProviderRequest(
        messages=(
            ProviderMessage(
                role=MessageRole.ASSISTANT,
                tool_calls=(
                    ProviderToolCall(
                        call_id="bad-history",
                        name="tool_run_shell",
                        arguments="{}",
                    ),
                ),
            ),
        ),
        max_output_tokens=32,
    )
    network = NetworkSpy()
    provider = OllamaProvider(
        LLMConfiguration(provider=ProviderKind.OLLAMA, model="fixture-model"),
        opener=network,
    )

    with pytest.raises(ProviderFailure) as error:
        provider.generate(request)

    assert error.value.error.category == ProviderErrorCategory.MALFORMED_RESPONSE
    assert network.open_calls == 0
    assert name_map.internal_tool_id("tool_run_shell") is None


def test_raw_tool_result_content_is_rejected_before_provider_network_or_service() -> (
    None
):
    class NetworkSpy:
        def __init__(self) -> None:
            self.open_calls = 0

        def open(self, *_args: Any, **_kwargs: Any) -> object:
            self.open_calls += 1
            raise AssertionError("Raw output must not be sent to a provider.")

    function_name = ProviderToolNameMap().provider_name("hardware.cpu.inspect") or ""
    unsafe = ProviderMessage(
        role=MessageRole.TOOL,
        tool_call_id="cpu-call",
        tool_name=function_name,
        content="CPU model: raw command output",
    )
    network = NetworkSpy()
    provider = OllamaProvider(
        LLMConfiguration(provider=ProviderKind.OLLAMA, model="fixture-model"),
        opener=network,
    )
    request = ProviderRequest(messages=(unsafe,), max_output_tokens=32)

    with pytest.raises(ProviderFailure):
        provider.generate(request)

    assert network.open_calls == 0

    safe = serialize_tool_result(
        ToolInvocationError(
            tool_id="hardware.cpu.inspect",
            error=HardwareError(
                category=HardwareErrorCategory.MISSING_UTILITY,
                message="An approved hardware utility is unavailable.",
            ),
        )
    )
    safe_request = ProviderRequest(
        messages=(
            ProviderMessage(
                role=MessageRole.TOOL,
                tool_call_id="cpu-call",
                tool_name=function_name,
                content=safe,
            ),
        ),
        max_output_tokens=32,
    )
    with pytest.raises(AssertionError):
        provider.generate(safe_request)
    assert network.open_calls == 1
