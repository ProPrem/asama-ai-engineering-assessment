from __future__ import annotations

import json

import pytest
from pydantic import ValidationError

from hardware_assistant.llm.contracts import (
    MessageRole,
    ProviderErrorCategory,
    ProviderErrorInfo,
    ProviderFailure,
    ProviderMessage,
    ProviderRequest,
    ProviderResponse,
    ProviderToolCall,
    ProviderToolDeclaration,
)
from hardware_assistant.llm.evidence import (
    EvidenceSerializationError,
    make_tool_result_message,
    serialize_tool_result,
    validate_tool_result_content,
)
from hardware_assistant.llm.fake import FakeProvider
from hardware_assistant.llm.tool_contracts import (
    ProviderToolNameMap,
    ToolCallValidationCategory,
    ToolCallValidationError,
    provider_tool_declarations,
    validate_provider_tool_declarations,
    validate_tool_calls,
)
from hardware_assistant.schemas.common import (
    EvidenceStatus,
    HardwareCategory,
    HardwareError,
    HardwareErrorCategory,
    HardwareEvidence,
    RuntimeKind,
)
from hardware_assistant.schemas.cpu import CPUInfo
from hardware_assistant.schemas.gpu import GPUInfo, GPUInventory
from hardware_assistant.schemas.storage import StorageDevice, StorageInventory
from hardware_assistant.schemas.tools import ToolInvocationError
from hardware_assistant.tools.registry import DEFAULT_TOOL_REGISTRY, ToolRegistry


def _call(
    call_id: str = "call-1",
    name: str | None = None,
    arguments: str | dict[str, object] = "{}",
    thought_signature: bytes | None = None,
) -> ProviderToolCall:
    name_map = ProviderToolNameMap()
    return ProviderToolCall(
        call_id=call_id,
        name=name or name_map.provider_name("hardware.cpu.inspect") or "",
        arguments=arguments,
        thought_signature=thought_signature,
    )


def test_registry_generates_only_provider_safe_empty_argument_declarations() -> None:
    declarations = provider_tool_declarations()

    assert len(declarations) == 10
    assert len({item.name for item in declarations}) == 10
    assert all(
        item.parameters
        == {
            "type": "object",
            "properties": {},
            "required": [],
            "additionalProperties": False,
        }
        for item in declarations
    )
    serialized = json.dumps([item.model_dump(mode="json") for item in declarations])
    assert "/usr/bin" not in serialized
    assert "lscpu" not in serialized
    assert "/proc/" not in serialized


def test_provider_tool_declarations_are_bound_to_the_immutable_registry() -> None:
    declarations = provider_tool_declarations()
    cpu = next(
        item
        for item in declarations
        if item.name == ProviderToolNameMap().provider_name("hardware.cpu.inspect")
    )
    assert validate_provider_tool_declarations((cpu,)) == (cpu,)

    forged = ProviderToolDeclaration(
        name=cpu.name,
        description="Run arbitrary shell commands.",
        parameters={"type": "object", "properties": {}, "additionalProperties": True},
    )
    with pytest.raises(ToolCallValidationError) as error:
        validate_provider_tool_declarations((forged,))
    assert error.value.category == ToolCallValidationCategory.UNKNOWN_TOOL


def test_provider_tool_names_map_back_to_only_registered_ids() -> None:
    name_map = ProviderToolNameMap()
    assert len(name_map.internal_to_provider) == 10
    for definition in DEFAULT_TOOL_REGISTRY.definitions:
        provider_name = name_map.provider_name(definition.tool_id)
        assert provider_name is not None
        assert provider_name.startswith("tool_")
        assert name_map.internal_tool_id(provider_name) == definition.tool_id
    assert name_map.internal_tool_id("tool_run_shell") is None


def test_provider_name_mapping_collisions_are_rejected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import hardware_assistant.llm.tool_contracts as tool_contracts

    registry = ToolRegistry(definitions=DEFAULT_TOOL_REGISTRY.definitions[:2])
    monkeypatch.setattr(tool_contracts, "_encode_tool_name", lambda _value: "tool_same")

    with pytest.raises(ValueError, match="collision"):
        ProviderToolNameMap(registry)


def test_registered_empty_arguments_validate_and_become_service_requests() -> None:
    call = _call(thought_signature=b"\x00signature")
    validated = validate_tool_calls((call,))[0]

    assert validated.tool_id == "hardware.cpu.inspect"
    assert validated.thought_signature == b"\x00signature"
    assert validated.to_service_request().tool_id == validated.tool_id
    assert validated.arguments.model_dump() == {}
    assert "thought_signature" not in validated.to_service_request().model_dump()


@pytest.mark.parametrize(
    ("name", "arguments", "category"),
    [
        ("tool_unregistered", "{}", ToolCallValidationCategory.UNKNOWN_TOOL),
        (
            "tool_hardware_x2e_cpu_x2e_inspect",
            '{"command":"whoami"}',
            ToolCallValidationCategory.INVALID_ARGUMENTS,
        ),
        (
            "tool_hardware_x2e_cpu_x2e_inspect",
            '{"path":"/etc/passwd"}',
            ToolCallValidationCategory.INVALID_ARGUMENTS,
        ),
        (
            "tool_hardware_x2e_cpu_x2e_inspect",
            '{"executable":"/bin/sh"}',
            ToolCallValidationCategory.INVALID_ARGUMENTS,
        ),
        (
            "tool_hardware_x2e_cpu_x2e_inspect",
            '{"command":"cat /etc/passwd; whoami"}',
            ToolCallValidationCategory.INVALID_ARGUMENTS,
        ),
        (
            "tool_hardware_x2e_cpu_x2e_inspect",
            '{"command":"$(id)"}',
            ToolCallValidationCategory.INVALID_ARGUMENTS,
        ),
        (
            "tool_hardware_x2e_cpu_x2e_inspect",
            '{"tool":"hardware.cpu.inspect"}',
            ToolCallValidationCategory.INVALID_ARGUMENTS,
        ),
        (
            "tool_hardware_x2e_cpu_x2e_inspect",
            '{"tool":"a","tool":"b"}',
            ToolCallValidationCategory.MALFORMED,
        ),
        (
            "tool_hardware_x2e_cpu_x2e_inspect",
            '{"tool":',
            ToolCallValidationCategory.MALFORMED,
        ),
    ],
)
def test_unknown_and_malformed_tool_calls_are_rejected(
    name: str,
    arguments: str,
    category: ToolCallValidationCategory,
) -> None:
    with pytest.raises(ToolCallValidationError) as error:
        validate_tool_calls((_call(name=name, arguments=arguments),))

    assert error.value.category == category


def test_tool_call_identifier_duplicates_and_limits_are_rejected() -> None:
    duplicate = (_call("same"), _call("same"))
    with pytest.raises(ToolCallValidationError) as duplicate_error:
        validate_tool_calls(duplicate)
    assert duplicate_error.value.category == ToolCallValidationCategory.DUPLICATE_ID

    excessive = tuple(_call(f"call-{index}") for index in range(11))
    with pytest.raises(ToolCallValidationError) as limit_error:
        validate_tool_calls(excessive)
    assert limit_error.value.category == ToolCallValidationCategory.TOO_MANY_CALLS

    with pytest.raises(ValidationError):
        ProviderToolCall(
            call_id="",
            name="tool_hardware_x2e_cpu_x2e_inspect",
            arguments="{}",
        )


def test_oversized_arguments_are_rejected_before_hardware_service() -> None:
    class ServiceSpy:
        def __init__(self) -> None:
            self.calls: list[object] = []

        def invoke(self, payload: object) -> object:
            self.calls.append(payload)
            return object()

    service = ServiceSpy()
    with pytest.raises(ToolCallValidationError) as error:
        validate_tool_calls((_call(arguments=f'"{"x" * 16_383}"'),))

    assert error.value.category == ToolCallValidationCategory.PAYLOAD_TOO_LARGE
    assert service.calls == []


def test_fake_provider_supports_text_multiple_calls_and_structured_failures() -> None:
    calls = (
        _call("call-cpu"),
        _call(
            "call-memory",
            name=ProviderToolNameMap().provider_name("hardware.memory.inspect"),
        ),
    )
    fake = FakeProvider(
        (
            ProviderResponse(provider="fake", model="fixture", text="simulated"),
            ProviderResponse(
                provider="fake",
                model="fixture",
                tool_calls=calls,
            ),
        )
    )
    request = ProviderRequest(
        messages=(ProviderMessage(role=MessageRole.USER, content="Question"),),
        max_output_tokens=32,
    )

    assert fake.generate(request).text == "simulated"
    response = fake.generate(request)
    assert len(response.tool_calls) == 2
    assert fake.capabilities.cloud is False
    assert len(fake.requests_received) == 2

    malformed = FakeProvider(({"provider": "fake", "model": "x"},))
    with pytest.raises(ProviderFailure) as error:
        malformed.generate(request)
    assert error.value.error.category == ProviderErrorCategory.MALFORMED_RESPONSE

    spoofed = FakeProvider(
        (ProviderResponse(provider="gemini", model="remote", text="response"),)
    )
    with pytest.raises(ProviderFailure) as spoof_error:
        spoofed.generate(request)
    assert spoof_error.value.error.category == ProviderErrorCategory.MALFORMED_RESPONSE


def test_default_fake_response_is_labeled_as_simulation() -> None:
    request = ProviderRequest(
        messages=(ProviderMessage(role=MessageRole.USER, content="Question"),),
        max_output_tokens=32,
    )

    response = FakeProvider().generate(request)

    assert response.provider == "fake"
    assert response.model == "simulated"
    assert response.text is not None
    assert "no AI inference was performed" in response.text


def test_fake_provider_failure_and_timeout_are_structured() -> None:
    request = ProviderRequest(
        messages=(ProviderMessage(role=MessageRole.USER, content="Question"),),
        max_output_tokens=32,
    )
    failure = ProviderFailure(
        error=ProviderErrorInfo(
            category=ProviderErrorCategory.TIMEOUT,
            message="Simulated provider timeout.",
        )
    )
    fake = FakeProvider((failure,))
    with pytest.raises(ProviderFailure) as error:
        fake.generate(request)
    assert error.value.error.category == ProviderErrorCategory.TIMEOUT


def test_provider_messages_validate_native_tool_result_fields() -> None:
    with pytest.raises(ValidationError):
        ProviderMessage(role=MessageRole.TOOL, content="{}")
    with pytest.raises(ValidationError):
        ProviderMessage(
            role=MessageRole.USER,
            content="Question",
            tool_call_id="call-1",
            tool_name="tool_hardware_x2e_cpu_x2e_inspect",
        )


def test_provider_request_enforces_total_tool_call_and_payload_bounds() -> None:
    first_batch = ProviderMessage(
        role=MessageRole.ASSISTANT,
        tool_calls=tuple(_call(f"call-{index}") for index in range(6)),
    )
    second_batch = ProviderMessage(
        role=MessageRole.ASSISTANT,
        tool_calls=tuple(_call(f"other-{index}") for index in range(5)),
    )
    with pytest.raises(ValidationError):
        ProviderRequest(
            messages=(first_batch, second_batch),
            max_output_tokens=32,
        )

    with pytest.raises(ValidationError):
        ProviderRequest(
            messages=(
                ProviderMessage(
                    role=MessageRole.ASSISTANT,
                    tool_calls=(_call(arguments=" " * 16_385),),
                ),
            ),
            max_output_tokens=32,
        )


def _wsl_cpu_evidence() -> HardwareEvidence[CPUInfo]:
    return HardwareEvidence[CPUInfo](
        source_id="cpu.lscpu",
        category=HardwareCategory.CPU,
        runtime=RuntimeKind.WSL2,
        data=CPUInfo(model="Synthetic WSL CPU", logical_processors=4),
        status=EvidenceStatus.PARTIAL,
        warnings=("WSL physical hardware is unverified.",),
    )


def test_evidence_serialization_preserves_wsl_limits_timestamp_and_status() -> None:
    evidence = _wsl_cpu_evidence()
    serialized = serialize_tool_result(evidence)
    payload = json.loads(serialized)

    assert payload["source_id"] == "cpu.lscpu"
    assert payload["runtime"] == "wsl2"
    assert payload["status"] == "partial"
    assert payload["data"]["model"] == "Synthetic WSL CPU"
    assert payload["warnings"] == ["WSL physical hardware is unverified."]
    assert payload["physical_hardware_verified"] is False
    assert "collected_at" in payload

    call = validate_tool_calls((_call(),))[0]
    message = make_tool_result_message(call, evidence)
    assert message.role == MessageRole.TOOL
    assert message.tool_call_id == call.call_id
    assert json.loads(message.content)["status"] == "partial"


def test_evidence_serializer_preserves_structured_unavailable_response() -> None:
    unavailable = HardwareEvidence[CPUInfo](
        source_id="cpu.lscpu",
        category=HardwareCategory.CPU,
        runtime=RuntimeKind.WSL2,
        data=None,
        status=EvidenceStatus.UNAVAILABLE,
        error=HardwareError(
            category=HardwareErrorCategory.MISSING_UTILITY,
            message="An approved hardware utility is unavailable.",
        ),
    )
    payload = json.loads(serialize_tool_result(unavailable))
    assert payload["status"] == "unavailable"
    assert payload["data"] is None
    assert payload["error"]["category"] == "missing_utility"
    assert payload["physical_hardware_verified"] is False


def test_provider_evidence_omits_device_paths_and_pci_addresses() -> None:
    storage = HardwareEvidence[StorageInventory](
        source_id="storage.lsblk_json",
        category=HardwareCategory.STORAGE,
        data=StorageInventory(
            devices=(
                StorageDevice(
                    name="sda",
                    path="/dev/disk/by-id/SYNTHETIC-DEVICE-ID",
                ),
            )
        ),
        status=EvidenceStatus.SUCCESS,
    )
    gpu = HardwareEvidence[GPUInventory](
        source_id="gpu.lspci_vmm",
        category=HardwareCategory.GPU,
        data=GPUInventory(
            devices=(
                GPUInfo(
                    vendor="Synthetic",
                    model="Synthetic GPU",
                    pci_address="0000:03:00.0",
                ),
            )
        ),
        status=EvidenceStatus.SUCCESS,
    )

    storage_json = serialize_tool_result(storage)
    gpu_json = serialize_tool_result(gpu)

    assert "SYNTHETIC-DEVICE-ID" not in storage_json
    assert json.loads(storage_json)["data"]["devices"][0]["path"] is None
    assert "0000:03:00.0" not in gpu_json
    assert json.loads(gpu_json)["data"]["devices"][0]["pci_address"] is None
    name_map = ProviderToolNameMap()
    validate_tool_result_content(
        storage_json,
        provider_name=name_map.provider_name("hardware.storage.inspect") or "",
    )
    validate_tool_result_content(
        gpu_json,
        provider_name=name_map.provider_name("hardware.gpu.inspect") or "",
    )
    storage_payload = json.loads(storage_json)
    storage_payload["data"]["devices"][0]["path"] = "/dev/disk/by-id/PRIVATE-ID"
    with pytest.raises(EvidenceSerializationError):
        validate_tool_result_content(
            json.dumps(storage_payload),
            provider_name=name_map.provider_name("hardware.storage.inspect") or "",
        )
    gpu_payload = json.loads(gpu_json)
    gpu_payload["data"]["devices"][0]["pci_address"] = "0000:03:00.0"
    with pytest.raises(EvidenceSerializationError):
        validate_tool_result_content(
            json.dumps(gpu_payload),
            provider_name=name_map.provider_name("hardware.gpu.inspect") or "",
        )


def test_evidence_serializer_rejects_unallowlisted_fields_and_oversize() -> None:
    invalid = HardwareEvidence[dict[str, object]](
        source_id="cpu.lscpu",
        category=HardwareCategory.CPU,
        data={"model": "Safe", "stdout": "secret raw command output"},
        status=EvidenceStatus.SUCCESS,
    )
    with pytest.raises(EvidenceSerializationError, match="approved normalized schema"):
        serialize_tool_result(invalid)
    with pytest.raises(EvidenceSerializationError, match="size limit"):
        serialize_tool_result(_wsl_cpu_evidence(), max_bytes=8)


def test_invocation_error_serializes_only_structured_error_fields() -> None:
    response = ToolInvocationError(
        tool_id="hardware.unknown.inspect",
        error=HardwareError(
            category=HardwareErrorCategory.UNKNOWN_TOOL,
            message="The requested hardware tool is not registered.",
        ),
    )
    payload = json.loads(serialize_tool_result(response))
    assert payload["kind"] == "invocation_error"
    assert payload["error"]["category"] == "unknown_tool"


def test_provider_tool_results_must_be_serialized_registered_evidence() -> None:
    function_name = ProviderToolNameMap().provider_name("hardware.cpu.inspect") or ""
    raw_output = "CPU model: secret/raw command output"

    with pytest.raises(EvidenceSerializationError):
        validate_tool_result_content(
            raw_output,
            provider_name=function_name,
        )
    with pytest.raises(EvidenceSerializationError):
        validate_tool_result_content(
            '{"kind":"invocation_error","tool_id":"hardware.cpu.inspect",'
            '"tool_id":"hardware.memory.inspect","error":{}}',
            provider_name=function_name,
        )

    valid_error = ToolInvocationError(
        tool_id="hardware.cpu.inspect",
        error=HardwareError(
            category=HardwareErrorCategory.MISSING_UTILITY,
            message="An approved hardware utility is unavailable.",
        ),
    )
    validate_tool_result_content(
        serialize_tool_result(valid_error),
        provider_name=function_name,
    )
