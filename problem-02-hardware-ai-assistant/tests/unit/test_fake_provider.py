from __future__ import annotations

from hardware_assistant.llm.contracts import (
    MessageRole,
    ProviderMessage,
    ProviderRequest,
)
from hardware_assistant.llm.fake import FakeProvider
from hardware_assistant.llm.tool_contracts import (
    ProviderToolNameMap,
    provider_tool_declarations,
)


def test_default_fake_provider_calls_only_pending_declared_tools() -> None:
    declarations = provider_tool_declarations()
    name_map = ProviderToolNameMap()
    cpu_name = name_map.provider_name("hardware.cpu.inspect")
    memory_name = name_map.provider_name("hardware.memory.inspect")
    cpu = next(item for item in declarations if item.name == cpu_name)
    memory = next(item for item in declarations if item.name == memory_name)
    provider = FakeProvider()
    first_request = ProviderRequest(
        messages=(
            ProviderMessage(role=MessageRole.USER, content="Inspect CPU and memory"),
        ),
        tools=(cpu, memory),
        max_output_tokens=128,
    )

    first_response = provider.generate(first_request)

    assert tuple(call.name for call in first_response.tool_calls) == (
        cpu.name,
        memory.name,
    )
    assert len({call.call_id for call in first_response.tool_calls}) == 2
    assert all(call.arguments == {} for call in first_response.tool_calls)

    cpu_call = first_response.tool_calls[0]
    followup_request = ProviderRequest(
        messages=(
            ProviderMessage(role=MessageRole.USER, content="Inspect CPU and memory"),
            ProviderMessage(
                role=MessageRole.ASSISTANT,
                tool_calls=(cpu_call,),
            ),
            ProviderMessage(
                role=MessageRole.TOOL,
                tool_call_id=cpu_call.call_id,
                tool_name=cpu_call.name,
                content='{"status":"partial"}',
            ),
        ),
        tools=(cpu, memory),
        max_output_tokens=128,
    )

    followup_response = provider.generate(followup_request)

    assert tuple(call.name for call in followup_response.tool_calls) == (memory.name,)
    assert followup_response.tool_calls[0].call_id not in {
        call.call_id for call in first_response.tool_calls
    }

    completed_request = ProviderRequest(
        messages=(
            *followup_request.messages,
            ProviderMessage(
                role=MessageRole.ASSISTANT,
                tool_calls=(followup_response.tool_calls[0],),
            ),
            ProviderMessage(
                role=MessageRole.TOOL,
                tool_call_id=followup_response.tool_calls[0].call_id,
                tool_name=followup_response.tool_calls[0].name,
                content='{"status":"unavailable"}',
            ),
        ),
        tools=(cpu, memory),
        max_output_tokens=128,
    )

    final_response = provider.generate(completed_request)

    assert not final_response.tool_calls
    assert final_response.text is not None
    assert "simulation" in final_response.text
    assert len(provider.requests_received) == 3
