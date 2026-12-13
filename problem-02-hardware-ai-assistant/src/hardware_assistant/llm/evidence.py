from __future__ import annotations

import json
from typing import Any

from pydantic import ValidationError

from hardware_assistant.llm.contracts import MessageRole, ProviderMessage
from hardware_assistant.llm.tool_contracts import (
    ProviderToolNameMap,
    ValidatedToolCall,
)
from hardware_assistant.schemas.common import (
    HardwareCategory,
    HardwareEvidence,
)
from hardware_assistant.schemas.cpu import CPUInfo
from hardware_assistant.schemas.firmware import FirmwareInfo
from hardware_assistant.schemas.gpu import GPUInventory
from hardware_assistant.schemas.memory import MemoryUsage
from hardware_assistant.schemas.ram import RamInventory
from hardware_assistant.schemas.runtime import RuntimeEnvironment
from hardware_assistant.schemas.storage import StorageDevice, StorageInventory
from hardware_assistant.schemas.tools import (
    ToolInvocationError,
    ToolResponse,
)
from hardware_assistant.tools.registry import DEFAULT_TOOL_REGISTRY

MAX_SERIALIZED_EVIDENCE_BYTES = 16_384

_DATA_MODELS = {
    HardwareCategory.CPU: CPUInfo,
    HardwareCategory.MEMORY: MemoryUsage,
    HardwareCategory.MEMORY_MODULES: RamInventory,
    HardwareCategory.STORAGE: StorageInventory,
    HardwareCategory.GPU: GPUInventory,
    HardwareCategory.FIRMWARE: FirmwareInfo,
    HardwareCategory.RUNTIME: RuntimeEnvironment,
}


class EvidenceSerializationError(ValueError):
    pass


def serialize_tool_result(
    response: ToolResponse,
    *,
    max_bytes: int = MAX_SERIALIZED_EVIDENCE_BYTES,
) -> str:
    if not 1 <= max_bytes <= MAX_SERIALIZED_EVIDENCE_BYTES:
        raise ValueError("tool result serialization limit is invalid")

    if isinstance(response, ToolInvocationError):
        payload: dict[str, Any] = {
            "kind": "invocation_error",
            "tool_id": response.tool_id,
            "error": response.error.model_dump(mode="json"),
        }
    elif isinstance(response, HardwareEvidence):
        try:
            evidence = HardwareEvidence[Any].model_validate(
                response.model_dump(mode="python")
            )
            data_model = _DATA_MODELS[evidence.category]
            normalized_data = (
                data_model.model_validate(evidence.data)
                if evidence.data is not None
                else None
            )
            normalized_data = _provider_safe_data(normalized_data)
        except (KeyError, ValidationError, TypeError):
            raise EvidenceSerializationError(
                "Hardware evidence did not match its approved normalized schema."
            ) from None

        physical_verified = (
            normalized_data.physical_hardware_verified
            if isinstance(normalized_data, RuntimeEnvironment)
            else False
        )
        payload = {
            "kind": "hardware_evidence",
            "source_id": evidence.source_id,
            "category": evidence.category.value,
            "collected_at": (
                evidence.collected_at.isoformat()
                if evidence.collected_at is not None
                else None
            ),
            "runtime": evidence.runtime.value,
            "status": evidence.status.value,
            "data": (
                normalized_data.model_dump(mode="json")
                if normalized_data is not None
                else None
            ),
            "warnings": list(evidence.warnings),
            "error": (
                evidence.error.model_dump(mode="json")
                if evidence.error is not None
                else None
            ),
            "physical_hardware_verified": physical_verified,
        }
    else:
        raise EvidenceSerializationError(
            "Tool response is not a normalized hardware evidence result."
        )

    try:
        serialized = json.dumps(
            payload,
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
        )
    except (TypeError, ValueError):
        raise EvidenceSerializationError(
            "Normalized tool result could not be serialized safely."
        ) from None
    if len(serialized.encode("utf-8")) > max_bytes:
        raise EvidenceSerializationError(
            "Normalized tool result exceeds the configured size limit."
        )
    return serialized


def _provider_safe_data(data: Any) -> Any:
    if isinstance(data, StorageInventory):
        return data.model_copy(
            update={
                "devices": tuple(
                    _without_storage_paths(device) for device in data.devices
                )
            }
        )
    if isinstance(data, GPUInventory):
        return data.model_copy(
            update={
                "devices": tuple(
                    device.model_copy(update={"pci_address": None})
                    for device in data.devices
                )
            }
        )
    return data


def _without_storage_paths(device: StorageDevice) -> StorageDevice:
    return device.model_copy(
        update={
            "path": None,
            "children": tuple(
                _without_storage_paths(child) for child in device.children
            ),
        }
    )


def validate_tool_result_content(
    content: str,
    *,
    provider_name: str,
    name_map: ProviderToolNameMap | None = None,
) -> None:
    if len(content.encode("utf-8")) > MAX_SERIALIZED_EVIDENCE_BYTES:
        raise EvidenceSerializationError(
            "Provider tool result exceeds the configured size limit."
        )

    def reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate key")
            result[key] = value
        return result

    try:
        payload = json.loads(content, object_pairs_hook=reject_duplicate_keys)
    except (UnicodeEncodeError, ValueError):
        raise EvidenceSerializationError(
            "Provider tool result is not normalized JSON."
        ) from None
    if not isinstance(payload, dict) or not isinstance(payload.get("kind"), str):
        raise EvidenceSerializationError(
            "Provider tool result is not an allow-listed normalized response."
        )

    mapping = name_map or ProviderToolNameMap()
    tool_id = mapping.internal_tool_id(provider_name)
    definition = DEFAULT_TOOL_REGISTRY.lookup(tool_id or "")
    if definition is None:
        raise EvidenceSerializationError(
            "Provider tool result references an unregistered function."
        )

    try:
        if payload["kind"] == "invocation_error":
            if set(payload) != {"kind", "tool_id", "error"}:
                raise ValueError
            error_response = ToolInvocationError.model_validate(
                {
                    "tool_id": payload["tool_id"],
                    "error": payload["error"],
                }
            )
            if error_response.tool_id != tool_id:
                raise ValueError
            return

        if payload["kind"] != "hardware_evidence":
            raise ValueError
        expected_fields = {
            "kind",
            "source_id",
            "category",
            "collected_at",
            "runtime",
            "status",
            "data",
            "warnings",
            "error",
            "physical_hardware_verified",
        }
        if set(payload) != expected_fields:
            raise ValueError
        if (
            payload["source_id"] != definition.source.source_id
            or payload["category"] != definition.category.value
        ):
            raise ValueError
        evidence = HardwareEvidence[Any].model_validate(
            {
                key: value
                for key, value in payload.items()
                if key != "kind" and key != "physical_hardware_verified"
            }
        )
        data_model = _DATA_MODELS[evidence.category]
        normalized_data = (
            data_model.model_validate(evidence.data)
            if evidence.data is not None
            else None
        )
        if normalized_data is not None and _provider_safe_data(
            normalized_data
        ).model_dump(mode="json") != normalized_data.model_dump(mode="json"):
            raise ValueError
        expected_physical_verification = (
            normalized_data.physical_hardware_verified
            if isinstance(normalized_data, RuntimeEnvironment)
            else False
        )
        if payload["physical_hardware_verified"] is not expected_physical_verification:
            raise ValueError
    except (KeyError, TypeError, ValidationError, ValueError):
        raise EvidenceSerializationError(
            "Provider tool result failed normalized evidence validation."
        ) from None


def make_tool_result_message(
    call: ValidatedToolCall,
    response: ToolResponse,
) -> ProviderMessage:
    return ProviderMessage(
        role=MessageRole.TOOL,
        tool_call_id=call.call_id,
        tool_name=call.provider_name,
        content=serialize_tool_result(response),
    )
