from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any, cast

import pytest

from hardware_assistant.agent.contracts import (
    AgentErrorCode,
    AgentLimits,
    AgentResponseStatus,
    PhysicalVerificationStatus,
)
from hardware_assistant.agent.orchestrator import AgentOrchestrator
from hardware_assistant.config import ProviderKind
from hardware_assistant.conversation.manager import ConversationManager
from hardware_assistant.llm.contracts import (
    LLMProvider,
    ProviderCapabilities,
    ProviderErrorCategory,
    ProviderFailure,
    ProviderRequest,
    ProviderResponse,
    ProviderToolCall,
    provider_error,
)
from hardware_assistant.llm.fake import FakeProvider
from hardware_assistant.llm.tool_contracts import ProviderToolNameMap
from hardware_assistant.schemas.common import (
    EvidenceStatus,
    HardwareError,
    HardwareErrorCategory,
    HardwareEvidence,
    RuntimeKind,
)
from hardware_assistant.schemas.cpu import CPUInfo
from hardware_assistant.schemas.firmware import (
    BIOSInfo,
    FirmwareInfo,
    MotherboardInfo,
)
from hardware_assistant.schemas.gpu import GPUInventory
from hardware_assistant.schemas.memory import MemoryUsage
from hardware_assistant.schemas.ram import (
    MemoryArray,
    MemoryModule,
    MemoryModuleStatus,
    RamInventory,
)
from hardware_assistant.schemas.runtime import RuntimeEnvironment
from hardware_assistant.schemas.storage import (
    StorageClassification,
    StorageDevice,
    StorageDeviceKind,
    StorageInventory,
)
from hardware_assistant.schemas.tools import ToolRequest, ToolResponse
from hardware_assistant.tools.registry import DEFAULT_TOOL_REGISTRY
from hardware_assistant.tools.service import HardwareToolService

_NAME_MAP = ProviderToolNameMap()
_GIB = 1024**3


class FixtureHardwareToolService(HardwareToolService):
    def __init__(self, results: Mapping[str, ToolResponse]) -> None:
        super().__init__(platform_name="windows")
        self.results = results
        self.calls: list[ToolRequest] = []

    def invoke(self, payload: object) -> ToolResponse:
        request, _, error = self._validate_request(payload)
        if error is not None:
            return error
        assert request is not None
        self.calls.append(request)
        return self.results[request.tool_id]


def _evidence(
    tool_id: str,
    data: Any | None,
    *,
    runtime: RuntimeKind = RuntimeKind.WSL2,
    error: HardwareError | None = None,
) -> HardwareEvidence[Any]:
    definition = DEFAULT_TOOL_REGISTRY.lookup(tool_id)
    assert definition is not None
    warnings = (
        ("Synthetic WSL evidence; physical hardware is unverified.",)
        if data is not None and runtime == RuntimeKind.WSL2
        else ()
    )
    return HardwareEvidence[Any](
        source_id=definition.source.source_id,
        category=definition.category,
        runtime=runtime,
        data=data,
        status=(
            EvidenceStatus.PARTIAL
            if data is not None and warnings
            else EvidenceStatus.SUCCESS
            if data is not None
            else EvidenceStatus.UNAVAILABLE
        ),
        warnings=warnings,
        error=error,
    )


def _results(*tool_ids: str) -> dict[str, ToolResponse]:
    runtime = RuntimeEnvironment(
        kind=RuntimeKind.WSL2,
        supporting_evidence=("Synthetic WSL marker.",),
        physical_hardware_verified=False,
        limitations=("Physical hardware is not established by WSL.",),
    )
    firmware = FirmwareInfo(
        motherboard=MotherboardInfo(
            manufacturer="Synthetic Vendor",
            product_name="Example Board",
            version="1.0",
        ),
        bios=BIOSInfo(vendor="Synthetic Firmware", version="2.0"),
    )
    data: dict[str, Any] = {
        "hardware.cpu.inspect": CPUInfo(
            model="Synthetic CPU",
            architecture="x86_64",
            physical_cores=4,
            logical_processors=8,
        ),
        "hardware.memory.inspect": MemoryUsage(
            total_bytes=8 * _GIB,
            available_bytes=5 * _GIB,
        ),
        "hardware.memory.proc_inspect": MemoryUsage(
            total_bytes=8 * _GIB,
            available_bytes=5 * _GIB,
        ),
        "hardware.ram.inspect": RamInventory(
            arrays=(MemoryArray(array_id="array-0"),),
        ),
        "hardware.storage.inspect": StorageInventory(
            devices=(
                StorageDevice(
                    name="nvme0n1",
                    model="Synthetic NVMe",
                    capacity_bytes=512 * _GIB,
                    kind=StorageDeviceKind.PHYSICAL_DISK,
                    classification=StorageClassification.NVME,
                ),
            )
        ),
        "hardware.gpu.inspect": GPUInventory(),
        "hardware.motherboard.inspect": firmware,
        "hardware.bios.inspect": firmware,
        "hardware.firmware.smbios_inspect": firmware,
        "hardware.runtime.inspect": runtime,
    }
    results: dict[str, ToolResponse] = {}
    for tool_id in tool_ids:
        if tool_id == "hardware.runtime.inspect":
            result = _evidence(tool_id, runtime)
        else:
            result = _evidence(tool_id, data[tool_id])
        results[tool_id] = result
    return results


def _call(
    tool_id: str,
    call_id: str,
    *,
    arguments: str | dict[str, Any] = "{}",
    thought_signature: bytes | None = None,
) -> ProviderToolCall:
    provider_name = _NAME_MAP.provider_name(tool_id)
    assert provider_name is not None
    return ProviderToolCall(
        call_id=call_id,
        name=provider_name,
        arguments=arguments,
        thought_signature=thought_signature,
    )


def _response(
    *calls: ProviderToolCall,
    text: str | None = None,
) -> ProviderResponse:
    return ProviderResponse(
        provider="fake",
        model="fixture",
        text=text,
        tool_calls=calls,
    )


def _orchestrator(
    responses: tuple[ProviderResponse | ProviderFailure, ...],
    service: FixtureHardwareToolService,
    *,
    limits: AgentLimits | None = None,
) -> tuple[AgentOrchestrator, FakeProvider]:
    provider = FakeProvider(responses)
    return (
        AgentOrchestrator(
            provider,
            service,
            limits=limits,
            provider_kind=ProviderKind.FAKE,
        ),
        provider,
    )


def test_cpu_answer_is_normalized_and_preserves_protocol_history() -> None:
    service = FixtureHardwareToolService(_results("hardware.cpu.inspect"))
    call = _call(
        "hardware.cpu.inspect",
        "cpu-1",
        thought_signature=b"\x00opaque-signature",
    )
    orchestrator, provider = _orchestrator(
        (_response(call), _response(text="Unsupported model claim: 999 cores.")),
        service,
    )

    result = orchestrator.answer("What CPU model and architecture do I have?")

    assert result.status == AgentResponseStatus.PARTIAL
    assert result.provider == ProviderKind.FAKE
    assert result.simulation_indicator is True
    assert result.tool_call_count == 1
    assert result.provider_round_count == 2
    assert result.physical_hardware_verification_status == (
        PhysicalVerificationStatus.UNVERIFIED
    )
    assert "Synthetic CPU" in result.answer
    assert "x86_64" in result.answer
    assert "999 cores" not in result.answer
    assert result.evidence_references[0].reference_id == "E1"
    assert [request.tool_id for request in service.calls] == ["hardware.cpu.inspect"]

    request = provider.requests_received[1]
    assistant_call = next(
        message for message in request.messages if message.role.value == "assistant"
    )
    tool_result = next(
        message for message in request.messages if message.role.value == "tool"
    )
    assert assistant_call.tool_calls[0].thought_signature == b"\x00opaque-signature"
    assert tool_result.tool_call_id == "cpu-1"
    assert json.loads(tool_result.content)["data"]["model"] == "Synthetic CPU"
    assert "opaque-signature" not in tool_result.content
    assert len(provider.requests_received[0].tools) == 1


def test_oversized_context_is_rejected_before_dispatch() -> None:
    service = FixtureHardwareToolService(_results("hardware.cpu.inspect"))
    orchestrator, provider = _orchestrator((), service)

    result = orchestrator.answer(
        "What CPU model do I have?",
        conversation_context="x" * 32_769,
    )

    assert result.errors[0].code == AgentErrorCode.CONVERSATION_CONTEXT_TOO_LARGE
    assert provider.requests_received == []
    assert service.calls == []


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("What processor do I have?", "Synthetic CPU"),
        ("What processors are reported?", "Synthetic CPU"),
        ("What CPUs are reported?", "Synthetic CPU"),
        ("How many logical processors are reported?", "8 logical processors"),
        ("How many CPU cores are reported?", "4 CPU cores"),
        ("What is the processor architecture?", "x86_64"),
        ("Is preprocessing supported?", None),
    ],
)
def test_cpu_intent_uses_complete_terms(question: str, expected: str | None) -> None:
    service = FixtureHardwareToolService(_results("hardware.cpu.inspect"))
    orchestrator, provider = _orchestrator((), service)

    result = orchestrator.answer(question)

    if expected is None:
        assert not service.calls
        assert not provider.requests_received
    else:
        assert expected in result.answer
        assert [request.tool_id for request in service.calls] == [
            "hardware.cpu.inspect"
        ]


def test_memory_answer_distinguishes_os_visible_memory_from_installed_ram() -> None:
    service = FixtureHardwareToolService(_results("hardware.memory.inspect"))
    orchestrator, _provider = _orchestrator(
        (
            _response(_call("hardware.memory.inspect", "memory-1")),
            _response(text="The model's unverified summary."),
        ),
        service,
    )

    result = orchestrator.answer("How much OS-visible memory is available?")

    assert "5.00 GiB of OS-visible available memory" in result.answer
    assert "Total OS-visible memory is 8.00 GiB" in result.answer
    assert "installed physical RAM" not in result.answer


@pytest.mark.parametrize("runtime", [RuntimeKind.WSL2, RuntimeKind.NATIVE_LINUX])
def test_installed_ram_total_is_separate_from_os_visible_memory(
    runtime: RuntimeKind,
) -> None:
    tool_ids = (
        "hardware.memory.inspect",
        "hardware.ram.inspect",
        "hardware.runtime.inspect",
    )
    results = _results(*tool_ids)
    results["hardware.ram.inspect"] = _evidence(
        "hardware.ram.inspect",
        RamInventory(
            arrays=(MemoryArray(array_id="array-0", reported_device_count=2),),
            modules=(
                MemoryModule(
                    array_id="array-0",
                    device_locator="DIMM 0",
                    status=MemoryModuleStatus.INSTALLED,
                    capacity_bytes=8 * _GIB,
                ),
                MemoryModule(
                    array_id="array-0",
                    device_locator="DIMM 1",
                    status=MemoryModuleStatus.INSTALLED,
                    capacity_bytes=8 * _GIB,
                ),
            ),
        ),
        runtime=runtime,
    )
    service = FixtureHardwareToolService(results)
    calls = tuple(
        _call(tool_id, f"call-{index}") for index, tool_id in enumerate(tool_ids)
    )
    orchestrator, _provider = _orchestrator(
        (_response(*calls), _response(text="OS-visible and installed data returned.")),
        service,
    )

    result = orchestrator.answer("Compare OS-visible memory and installed RAM.")

    assert "8.00 GiB of OS-visible RAM" in result.answer
    assert "2 installed RAM module(s), totaling 16.00 GiB" in result.answer


@pytest.mark.parametrize(
    ("runtime", "modules"),
    [
        (RuntimeKind.WSL2, ()),
        (RuntimeKind.VIRTUAL_MACHINE, (MemoryModule(device_locator="DIMM 0"),)),
        (RuntimeKind.NATIVE_LINUX, None),
    ],
)
def test_unverified_installed_ram_includes_os_visible_evidence(
    runtime: RuntimeKind, modules: tuple[MemoryModule, ...] | None
) -> None:
    tool_ids = (
        "hardware.memory.inspect",
        "hardware.ram.inspect",
        "hardware.runtime.inspect",
    )
    results = _results(*tool_ids)
    for tool_id in tool_ids:
        evidence = results[tool_id]
        assert isinstance(evidence, HardwareEvidence)
        data = evidence.data
        if isinstance(data, RuntimeEnvironment):
            data = data.model_copy(update={"kind": runtime})
        results[tool_id] = _evidence(tool_id, data, runtime=runtime)
    inventory = (
        RamInventory(arrays=(MemoryArray(array_id="array-0"),), modules=modules)
        if modules is not None
        else None
    )
    results["hardware.ram.inspect"] = _evidence(
        "hardware.ram.inspect",
        inventory,
        runtime=runtime,
        error=(
            HardwareError(
                category=HardwareErrorCategory.PERMISSION_DENIED,
                message="Permission denied while reading installed RAM.",
            )
            if inventory is None
            else None
        ),
    )
    service = FixtureHardwareToolService(results)
    orchestrator, _provider = _orchestrator((), service)

    result = orchestrator.answer("How much RAM is installed?")

    assert "physically installed ram cannot be verified" in result.answer.casefold()
    assert "8.00 GiB of OS-visible RAM" in result.answer
    assert "installed RAM module(s), totaling" not in result.answer
    assert {request.tool_id for request in service.calls} == set(tool_ids)


def test_multiple_tool_calls_return_classification_and_evidence_references() -> None:
    service = FixtureHardwareToolService(
        _results("hardware.cpu.inspect", "hardware.storage.inspect")
    )
    orchestrator, _provider = _orchestrator(
        (
            _response(
                _call("hardware.cpu.inspect", "cpu-1"),
                _call("hardware.storage.inspect", "storage-1"),
            ),
            _response(text="The fake provider has interpreted the evidence."),
        ),
        service,
    )

    result = orchestrator.answer("Summarize my CPU and NVMe storage.")

    assert result.tool_call_count == 2
    assert len(result.evidence_references) == 2
    assert "Synthetic CPU" in result.answer
    assert "nvme0n1" in result.answer
    assert "nvme" in result.answer


def test_broad_question_respects_ten_call_default_and_evidence_scope() -> None:
    tool_ids = tuple(
        definition.tool_id for definition in DEFAULT_TOOL_REGISTRY.definitions
    )
    service = FixtureHardwareToolService(_results(*tool_ids))
    calls = tuple(
        _call(tool_id, f"call-{index}") for index, tool_id in enumerate(tool_ids)
    )
    orchestrator, provider = _orchestrator(
        (_response(*calls), _response(text="Evidence received.")),
        service,
    )

    result = orchestrator.answer("Tell me about my hardware.")

    assert result.tool_call_count == 10
    assert len(service.calls) == 10
    assert len(provider.requests_received[0].tools) == 10


def test_specific_question_about_laptop_scopes_to_the_matching_tool() -> None:
    service = FixtureHardwareToolService(_results("hardware.gpu.inspect"))
    orchestrator, provider = _orchestrator(
        (
            _response(_call("hardware.gpu.inspect", "gpu")),
            _response(text="GPU evidence returned."),
        ),
        service,
    )

    result = orchestrator.answer("What GPU does my laptop have?")

    assert result.tool_call_count == 1
    assert [request.tool_id for request in service.calls] == ["hardware.gpu.inspect"]
    assert len(provider.requests_received[0].tools) == 1


def test_tool_call_limit_is_checked_before_any_dispatch() -> None:
    service = FixtureHardwareToolService(
        _results("hardware.cpu.inspect", "hardware.memory.inspect")
    )
    orchestrator, _provider = _orchestrator(
        (
            _response(
                _call("hardware.cpu.inspect", "cpu"),
                _call("hardware.memory.inspect", "memory"),
            ),
        ),
        service,
        limits=AgentLimits(max_total_tool_calls=1),
    )

    result = orchestrator.answer("Summarize my CPU and memory.")

    assert result.errors[0].code == AgentErrorCode.TOOL_CALL_LIMIT
    assert service.calls == []


def test_question_length_limit_prevents_provider_calls() -> None:
    service = FixtureHardwareToolService(_results("hardware.cpu.inspect"))
    orchestrator, provider = _orchestrator(
        (_response(text="No hardware conclusion."),),
        service,
        limits=AgentLimits(max_question_length=4),
    )

    result = orchestrator.answer("CPU model?")

    assert result.errors[0].code == AgentErrorCode.INVALID_QUESTION
    assert provider.requests_received == []
    assert service.calls == []


def test_missing_ram_slot_data_and_wsl_cannot_support_upgradeability_claims() -> None:
    tool_ids = (
        "hardware.memory.inspect",
        "hardware.ram.inspect",
        "hardware.motherboard.inspect",
        "hardware.bios.inspect",
        "hardware.firmware.smbios_inspect",
        "hardware.runtime.inspect",
    )
    service = FixtureHardwareToolService(_results(*tool_ids))
    calls = tuple(
        _call(tool_id, f"call-{index}") for index, tool_id in enumerate(tool_ids)
    )
    orchestrator, _provider = _orchestrator(
        (_response(*calls), _response(text="You can upgrade to 64 GB.")),
        service,
    )

    result = orchestrator.answer("Can I upgrade RAM to 64 GB?")

    assert result.tool_call_count == len(tool_ids)
    assert "cannot verify your laptop's physical RAM slots" in result.answer
    assert "maximum supported capacity from WSL" in result.answer
    assert "You can upgrade" not in result.answer
    assert "64 GB" not in result.answer
    assert result.physical_hardware_verification_status == (
        PhysicalVerificationStatus.UNVERIFIED
    )
    assert result.runtime == RuntimeKind.WSL2


@pytest.mark.parametrize(
    "component", ["SSD", "NVMe", "SATA", "disk", "storage", "SSD on this motherboard"]
)
def test_storage_upgrade_dispatches_storage_only(component: str) -> None:
    tool_id = "hardware.storage.inspect"
    service = FixtureHardwareToolService(_results(tool_id))
    orchestrator, _provider = _orchestrator((), service)
    resolution = ConversationManager().resolve(f"Can I upgrade my {component}?")

    assert resolution.clarification is None
    result = orchestrator.answer(resolution.effective_question)

    assert [request.tool_id for request in service.calls] == [tool_id]
    assert "Synthetic NVMe" in result.answer
    assert "Storage upgrade compatibility is unverified" in result.answer
    assert "physical connector" in result.answer
    assert "may be virtual" in result.answer


def test_combined_ram_and_ssd_upgrade_keeps_each_evidence_scope() -> None:
    tool_ids = {
        "hardware.memory.inspect",
        "hardware.ram.inspect",
        "hardware.motherboard.inspect",
        "hardware.bios.inspect",
        "hardware.firmware.smbios_inspect",
        "hardware.runtime.inspect",
        "hardware.storage.inspect",
    }
    service = FixtureHardwareToolService(_results(*sorted(tool_ids)))
    orchestrator, _provider = _orchestrator((), service)

    result = orchestrator.answer("Can I upgrade the RAM and SSD?")

    dispatched = [request.tool_id for request in service.calls]
    assert set(dispatched) == tool_ids
    assert len(dispatched) == len(tool_ids)
    assert "physical RAM slots" in result.answer
    assert "Synthetic NVMe" in result.answer
    assert "Storage upgrade compatibility is unverified" in result.answer


def test_ambiguous_upgrade_needs_a_component_before_inspection() -> None:
    service = FixtureHardwareToolService({})
    orchestrator, provider = _orchestrator((), service)
    question = "Can I upgrade my laptop?"

    resolution = ConversationManager().resolve(question)
    result = orchestrator.answer(question)

    assert resolution.clarification is not None
    assert "upgrading RAM, storage" in resolution.clarification
    assert result.errors[0].code == AgentErrorCode.UNSUPPORTED_QUESTION
    assert not provider.requests_received
    assert not service.calls


@pytest.mark.parametrize(
    "call",
    [
        ProviderToolCall(call_id="bad-name", name="tool_run_shell", arguments="{}"),
        _call(
            "hardware.cpu.inspect",
            "command-injection",
            arguments={"command": "whoami"},
        ),
        _call(
            "hardware.cpu.inspect",
            "filesystem-request",
            arguments={"path": "/etc/passwd"},
        ),
    ],
)
def test_rejected_calls_never_reach_hardware_service(call: ProviderToolCall) -> None:
    service = FixtureHardwareToolService(_results("hardware.cpu.inspect"))
    orchestrator, _provider = _orchestrator((_response(call),), service)

    result = orchestrator.answer("What CPU model do I have?")

    assert result.status == AgentResponseStatus.ERROR
    assert result.errors[0].code == AgentErrorCode.INVALID_TOOL_CALL
    assert service.calls == []


def test_registered_tool_outside_question_scope_is_rejected() -> None:
    service = FixtureHardwareToolService(_results("hardware.storage.inspect"))
    orchestrator, _provider = _orchestrator(
        (_response(_call("hardware.storage.inspect", "extra-tool")),),
        service,
    )

    result = orchestrator.answer("What CPU model do I have?")

    assert result.errors[0].code == AgentErrorCode.INVALID_TOOL_CALL
    assert service.calls == []


def test_identical_calls_are_rejected_before_duplicate_dispatch() -> None:
    service = FixtureHardwareToolService(_results("hardware.cpu.inspect"))
    orchestrator, _provider = _orchestrator(
        (
            _response(
                _call("hardware.cpu.inspect", "first"),
                _call("hardware.cpu.inspect", "second"),
            ),
        ),
        service,
    )

    result = orchestrator.answer("What CPU model do I have?")

    assert result.errors[0].code == AgentErrorCode.DUPLICATE_TOOL_CALL
    assert service.calls == []


def test_repeated_call_across_rounds_is_not_executed_twice() -> None:
    service = FixtureHardwareToolService(_results("hardware.cpu.inspect"))
    call = _call("hardware.cpu.inspect", "same")
    orchestrator, _provider = _orchestrator(
        (_response(call), _response(call)),
        service,
    )

    result = orchestrator.answer("What CPU model do I have?")

    assert result.errors[0].code == AgentErrorCode.DUPLICATE_TOOL_CALL
    assert len(service.calls) == 1


def test_unavailable_evidence_is_structured_without_fabricated_answer() -> None:
    unavailable = _evidence(
        "hardware.cpu.inspect",
        None,
        error=HardwareError(
            category=HardwareErrorCategory.MISSING_UTILITY,
            message="An approved CPU utility is unavailable.",
        ),
    )
    service = FixtureHardwareToolService({"hardware.cpu.inspect": unavailable})
    orchestrator, _provider = _orchestrator(
        (
            _response(_call("hardware.cpu.inspect", "unavailable")),
            _response(text="The CPU is a fictional model."),
        ),
        service,
    )

    result = orchestrator.answer("What CPU model do I have?")

    assert result.status == AgentResponseStatus.ERROR
    assert "fictional model" not in result.answer
    assert "Inspection could not complete (missing_utility)" in result.answer
    assert any(
        error.code == AgentErrorCode.HARDWARE_EVIDENCE_UNAVAILABLE
        for error in result.errors
    )


def test_provider_failure_is_reported_without_provider_fallback() -> None:
    service = FixtureHardwareToolService(_results("hardware.cpu.inspect"))
    failure = provider_error(
        ProviderErrorCategory.SERVICE_UNAVAILABLE,
        "The configured provider is unavailable.",
    )
    orchestrator, _provider = _orchestrator((failure,), service)

    result = orchestrator.answer("What CPU model do I have?")

    assert result.provider == ProviderKind.FAKE
    assert result.errors[0].code == AgentErrorCode.PROVIDER_FAILURE
    assert (
        result.errors[0].provider_category == ProviderErrorCategory.SERVICE_UNAVAILABLE
    )
    assert service.calls == []


def test_invalid_provider_configuration_does_not_fall_back_to_fake() -> None:
    service = FixtureHardwareToolService(_results("hardware.cpu.inspect"))

    result = AgentOrchestrator.from_environment(
        service,
        environment={"LLM_PROVIDER": "unrecognized"},
    ).answer("What CPU model do I have?")

    assert result.provider is None
    assert result.simulation_indicator is False
    assert result.errors[0].code == AgentErrorCode.PROVIDER_CONFIGURATION
    assert service.calls == []


def test_provider_timeout_is_structured() -> None:
    class TimeoutProvider:
        @property
        def capabilities(self) -> ProviderCapabilities:
            return ProviderCapabilities(
                provider="fake",
                native_tool_calling=True,
                tool_result_messages=True,
                cloud=False,
                maximum_tool_calls=10,
            )

        def generate(self, _: ProviderRequest) -> ProviderResponse:
            raise TimeoutError

    service = FixtureHardwareToolService(_results("hardware.cpu.inspect"))
    result = AgentOrchestrator(
        cast(LLMProvider, TimeoutProvider()),
        service,
        provider_kind=ProviderKind.FAKE,
    ).answer("What CPU model do I have?")

    assert result.errors[0].code == AgentErrorCode.PROVIDER_FAILURE
    assert result.errors[0].provider_category == ProviderErrorCategory.TIMEOUT
    assert service.calls == []


def test_malformed_provider_response_and_no_progress_are_controlled() -> None:
    class MalformedProvider:
        @property
        def capabilities(self) -> ProviderCapabilities:
            return ProviderCapabilities(
                provider="fake",
                native_tool_calling=True,
                tool_result_messages=True,
                cloud=False,
                maximum_tool_calls=10,
            )

        def generate(self, _request: ProviderRequest) -> ProviderResponse:
            return cast(ProviderResponse, object())

    service = FixtureHardwareToolService(_results("hardware.cpu.inspect"))
    malformed = AgentOrchestrator(
        cast(LLMProvider, MalformedProvider()),
        service,
        provider_kind=ProviderKind.FAKE,
    ).answer("What CPU model do I have?")
    assert malformed.errors[0].code == AgentErrorCode.MALFORMED_PROVIDER_RESPONSE
    assert service.calls == []

    limited_provider = FakeProvider((_response(text="Unsupported CPU claim."),))
    limited = AgentOrchestrator(
        limited_provider,
        service,
        provider_kind=ProviderKind.FAKE,
        limits=AgentLimits(max_provider_rounds=1),
    ).answer("What CPU model do I have?")
    error_codes = {error.code for error in limited.errors}
    assert AgentErrorCode.MISSING_REQUIRED_EVIDENCE in error_codes
    assert AgentErrorCode.PROVIDER_ROUND_LIMIT not in error_codes
    assert "Unsupported CPU claim" not in limited.answer
    assert "no corresponding registered tool call was dispatched" in (
        limited.errors[0].message
    )
    assert len(limited_provider.requests_received) == 1
    assert service.calls == []


def test_provider_round_limit_still_bounds_tool_result_round_trip() -> None:
    service = FixtureHardwareToolService(_results("hardware.cpu.inspect"))
    provider = FakeProvider(
        (
            _response(_call("hardware.cpu.inspect", "round-limit-call")),
            _response(text="Should not be requested."),
        )
    )
    result = AgentOrchestrator(
        provider,
        service,
        provider_kind=ProviderKind.FAKE,
        limits=AgentLimits(max_provider_rounds=1),
    ).answer("What CPU model do I have?")

    assert any(
        error.code == AgentErrorCode.PROVIDER_ROUND_LIMIT for error in result.errors
    )
    assert len(provider.requests_received) == 1
    assert len(service.calls) == 1


def test_deadline_is_checked_after_provider_and_hardware_calls() -> None:
    class Clock:
        def __init__(self) -> None:
            self.calls = 0

        def __call__(self) -> float:
            self.calls += 1
            return 2.0 if self.calls >= 5 else 0.0

    service = FixtureHardwareToolService(_results("hardware.cpu.inspect"))
    provider = FakeProvider(
        (
            _response(_call("hardware.cpu.inspect", "deadline")),
            _response(text="Should not be requested."),
        )
    )
    result = AgentOrchestrator(
        provider,
        service,
        provider_kind=ProviderKind.FAKE,
        limits=AgentLimits(overall_timeout_seconds=1.0),
        clock=Clock(),
    ).answer("What CPU model do I have?")

    assert any(error.code == AgentErrorCode.REQUEST_DEADLINE for error in result.errors)
    assert len(provider.requests_received) == 1
    assert len(service.calls) == 1
