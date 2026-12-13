from __future__ import annotations

import json
from pathlib import Path

from hardware_assistant.llm.contracts import (
    MessageRole,
    ProviderMessage,
    ProviderRequest,
    ProviderResponse,
    ProviderToolCall,
)
from hardware_assistant.llm.evidence import make_tool_result_message
from hardware_assistant.llm.fake import FakeProvider
from hardware_assistant.llm.tool_contracts import (
    ProviderToolNameMap,
    provider_tool_declarations,
    validate_tool_calls,
)
from hardware_assistant.parsers.runtime import parse_runtime_environment
from hardware_assistant.schemas.common import HardwareEvidence, RuntimeKind
from hardware_assistant.schemas.runtime import RuntimeDetectionInput
from hardware_assistant.security.executor import CommandOutcome
from hardware_assistant.security.files import FileReadOutcome
from hardware_assistant.tools.service import HardwareToolService

_FIXTURE = Path(__file__).parents[1] / "fixtures" / "synthetic" / "lscpu.json"


class FixtureExecutor:
    def __init__(self) -> None:
        self.source_ids: list[str] = []

    def execute(self, source: object, **_kwargs: object) -> CommandOutcome:
        self.source_ids.append(source.source_id)
        return CommandOutcome(stdout=_FIXTURE.read_bytes())


class UnusedFileReader:
    def read_tool(self, _tool: object) -> FileReadOutcome:
        raise AssertionError("The CPU command fixture must not read hardware files.")


def test_offline_provider_contract_smoke_preserves_wsl_limits() -> None:
    name_map = ProviderToolNameMap()
    cpu_name = name_map.provider_name("hardware.cpu.inspect")
    fake = FakeProvider(
        (
            ProviderResponse(
                provider="fake",
                model="offline-contract-fixture",
                tool_calls=(
                    ProviderToolCall(
                        call_id="offline-cpu-call",
                        name=cpu_name or "",
                        arguments="{}",
                    ),
                ),
            ),
        )
    )
    request = ProviderRequest(
        messages=(
            ProviderMessage(
                role=MessageRole.USER,
                content="What CPU does this Linux environment report?",
            ),
        ),
        tools=provider_tool_declarations(),
        max_output_tokens=128,
    )

    provider_response = fake.generate(request)
    calls = validate_tool_calls(
        provider_response.tool_calls,
        name_map=name_map,
    )
    executor = FixtureExecutor()
    wsl_runtime = parse_runtime_environment(
        RuntimeDetectionInput(
            kernel_release="6.8.0-microsoft-standard-WSL2",
            wsl_interop_present=True,
        )
    )
    service = HardwareToolService(
        executor=executor,  # type: ignore[arg-type]
        file_reader=UnusedFileReader(),  # type: ignore[arg-type]
        platform_name="linux",
        runtime_probe=lambda: wsl_runtime,
    )
    evidence = service.invoke(calls[0].to_service_request())

    assert isinstance(evidence, HardwareEvidence)
    assert evidence.runtime == RuntimeKind.WSL2
    assert evidence.status.value == "partial"
    assert evidence.data is not None
    assert executor.source_ids == ["cpu.lscpu"]

    tool_result = make_tool_result_message(calls[0], evidence)
    normalized = json.loads(tool_result.content)
    assert tool_result.role == MessageRole.TOOL
    assert tool_result.tool_call_id == "offline-cpu-call"
    assert normalized["source_id"] == "cpu.lscpu"
    assert normalized["runtime"] == "wsl2"
    assert normalized["status"] == "partial"
    assert normalized["physical_hardware_verified"] is False
    assert any(
        "physical hardware is unverified" in warning
        for warning in normalized["warnings"]
    )
    assert fake.capabilities.provider == "fake"
