from __future__ import annotations

import os
import re
import sys
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from typing import Any

from pydantic import ValidationError

from hardware_assistant.parsers.common import failure_payload
from hardware_assistant.parsers.runtime import parse_runtime_environment
from hardware_assistant.schemas.common import (
    EvidenceStatus,
    HardwareCategory,
    HardwareError,
    HardwareErrorCategory,
    HardwareEvidence,
    RuntimeKind,
)
from hardware_assistant.schemas.runtime import (
    RuntimeDetectionInput,
    RuntimeEnvironment,
    RuntimeMarker,
)
from hardware_assistant.schemas.tools import (
    ToolInvocationError,
    ToolRequest,
    ToolResponse,
)
from hardware_assistant.security.executor import SecureCommandExecutor
from hardware_assistant.security.files import RestrictedFileReader
from hardware_assistant.tools.registry import (
    DEFAULT_TOOL_REGISTRY,
    ToolDefinition,
    ToolInputMode,
    ToolRegistry,
)

_TOOL_ID_PATTERN = re.compile(r"^[a-z][a-z0-9_.-]{1,63}$")
_WSL_EVIDENCE_WARNING = (
    "WSL data may be virtualized or incomplete; physical hardware is unverified."
)
_UNKNOWN_RUNTIME_WARNING = (
    "Runtime could not be positively identified; physical hardware is unverified."
)
_VIRTUAL_MACHINE_WARNING = (
    "Virtual-machine data does not verify physical laptop hardware."
)

RuntimeProbe = Callable[[], HardwareEvidence[RuntimeEnvironment]]


class HardwareToolService:
    def __init__(
        self,
        *,
        registry: ToolRegistry = DEFAULT_TOOL_REGISTRY,
        executor: SecureCommandExecutor | None = None,
        file_reader: RestrictedFileReader | None = None,
        platform_name: str | None = None,
        environment: Mapping[str, str] | None = None,
        runtime_probe: RuntimeProbe | None = None,
    ) -> None:
        self._registry = registry
        self._executor = executor or SecureCommandExecutor()
        self._file_reader = file_reader or RestrictedFileReader()
        self._platform_name = platform_name or sys.platform
        self._environment = os.environ if environment is None else environment
        self._runtime_probe = runtime_probe

    def invoke(self, payload: object) -> ToolResponse:
        request, definition, request_error = self._validate_request(payload)
        if request_error is not None:
            return request_error
        if request is None or definition is None:
            return self._invocation_error(
                "invalid_request",
                HardwareErrorCategory.INVALID_ARGUMENTS,
                "The tool request is invalid.",
            )

        if self._platform_name != "linux":
            return self._failed_evidence(
                definition,
                HardwareError(
                    category=HardwareErrorCategory.UNSUPPORTED_RUNTIME,
                    message=(
                        "Live hardware inspection is supported only on Linux; run "
                        "the assistant on Linux or WSL 2."
                    ),
                ),
                runtime=RuntimeKind.UNKNOWN,
            )

        runtime_evidence = self._detect_runtime()
        runtime_kind = runtime_evidence.runtime
        if runtime_kind not in definition.supported_runtimes:
            return self._failed_evidence(
                definition,
                HardwareError(
                    category=HardwareErrorCategory.UNSUPPORTED_RUNTIME,
                    message="This tool is not supported in the detected runtime.",
                ),
                runtime=runtime_kind,
            )

        if definition.input_mode == ToolInputMode.RUNTIME_MARKERS:
            evidence = runtime_evidence
            read_warnings: tuple[str, ...] = ()
        elif definition.input_mode == ToolInputMode.COMMAND_TEXT:
            evidence, read_warnings = self._run_command(definition, runtime_kind)
        else:
            evidence, read_warnings = self._read_files(definition, runtime_kind)

        return self._annotate_evidence(
            evidence,
            runtime=runtime_kind,
            warnings=read_warnings,
        )

    def _validate_request(
        self,
        payload: object,
    ) -> tuple[ToolRequest | None, ToolDefinition | None, ToolInvocationError | None]:
        if isinstance(payload, ToolRequest):
            request_id = payload.tool_id
        elif isinstance(payload, Mapping):
            raw_id = payload.get("tool_id")
            request_id = (
                raw_id
                if isinstance(raw_id, str) and _TOOL_ID_PATTERN.fullmatch(raw_id)
                else "invalid_request"
            )
            if request_id == "invalid_request":
                return (
                    None,
                    None,
                    self._invocation_error(
                        request_id,
                        HardwareErrorCategory.INVALID_ARGUMENTS,
                        "A valid registered tool identifier is required.",
                    ),
                )
            definition = self._registry.lookup(request_id)
            if definition is None:
                return (
                    None,
                    None,
                    self._invocation_error(
                        request_id,
                        HardwareErrorCategory.UNKNOWN_TOOL,
                        "The requested hardware tool is not registered.",
                    ),
                )
        else:
            return (
                None,
                None,
                self._invocation_error(
                    "invalid_request",
                    HardwareErrorCategory.INVALID_ARGUMENTS,
                    "The tool request must be a validated object.",
                ),
            )

        definition = self._registry.lookup(request_id)
        if definition is None:
            return (
                None,
                None,
                self._invocation_error(
                    request_id,
                    HardwareErrorCategory.UNKNOWN_TOOL,
                    "The requested hardware tool is not registered.",
                ),
            )
        try:
            request = ToolRequest.model_validate(payload)
            definition.arguments_schema.model_validate(request.arguments)
        except ValidationError:
            return (
                None,
                None,
                self._invocation_error(
                    request_id,
                    HardwareErrorCategory.INVALID_ARGUMENTS,
                    "The tool request contains unsupported or invalid arguments.",
                ),
            )
        return request, definition, None

    @staticmethod
    def _invocation_error(
        tool_id: str,
        category: HardwareErrorCategory,
        message: str,
    ) -> ToolInvocationError:
        return ToolInvocationError(
            tool_id=tool_id,
            error=HardwareError(category=category, message=message),
        )

    def _detect_runtime(self) -> HardwareEvidence[RuntimeEnvironment]:
        if self._runtime_probe is not None:
            return self._timestamp(self._runtime_probe())
        definition = self._registry.lookup("hardware.runtime.inspect")
        if definition is None:
            return self._runtime_failure(
                HardwareError(
                    category=HardwareErrorCategory.EXECUTION_FAILED,
                    message="The runtime inspection source is not registered.",
                )
            )
        read_result = self._file_reader.read_tool(definition)
        values = dict(read_result.values)
        markers = tuple(
            RuntimeMarker(name=name, value=value)
            for name in ("proc_version", "sys_vendor", "product_name")
            if (value := values.get(name)) is not None
        )
        detection = RuntimeDetectionInput(
            kernel_release=values.get("kernel_release"),
            wsl_interop_present="WSL_INTEROP" in self._environment,
            markers=markers,
        )
        evidence = parse_runtime_environment(detection)
        warnings = tuple(
            "Some approved runtime markers were unavailable."
            for _ in read_result.errors
        )
        return self._annotate_evidence(
            evidence,
            runtime=evidence.runtime,
            warnings=warnings,
        )

    def _runtime_failure(
        self,
        error: HardwareError,
    ) -> HardwareEvidence[RuntimeEnvironment]:
        return HardwareEvidence[RuntimeEnvironment](
            **failure_payload(
                source_id="runtime.markers",
                category=HardwareCategory.RUNTIME,
                error=error,
            )
        )

    def _run_command(
        self,
        definition: ToolDefinition,
        runtime: RuntimeKind,
    ) -> tuple[HardwareEvidence[Any], tuple[str, ...]]:
        outcome = self._executor.execute(
            definition.source,
            timeout_seconds=definition.timeout_seconds,
            output_limit_bytes=definition.output_limit_bytes,
        )
        if outcome.error is not None:
            return self._failed_evidence(definition, outcome.error, runtime), ()
        if outcome.stdout is None:
            return (
                self._failed_evidence(
                    definition,
                    HardwareError(
                        category=HardwareErrorCategory.EXECUTION_FAILED,
                        message="The hardware utility returned no output stream.",
                    ),
                    runtime,
                ),
                (),
            )
        try:
            raw_text = outcome.stdout.decode("utf-8", errors="strict")
        except UnicodeDecodeError:
            return (
                self._failed_evidence(
                    definition,
                    HardwareError(
                        category=HardwareErrorCategory.MALFORMED_OUTPUT,
                        message="The hardware utility returned non-text output.",
                    ),
                    runtime,
                ),
                (),
            )
        try:
            evidence = definition.parser(raw_text)
        except (ValueError, TypeError, ValidationError):
            evidence = self._failed_evidence(
                definition,
                HardwareError(
                    category=HardwareErrorCategory.MALFORMED_OUTPUT,
                    message="Hardware output could not be normalized.",
                ),
                runtime,
            )
        warnings = (
            ("The hardware utility wrote diagnostic output to stderr.",)
            if outcome.stderr
            else ()
        )
        return evidence, warnings

    def _read_files(
        self,
        definition: ToolDefinition,
        runtime: RuntimeKind,
    ) -> tuple[HardwareEvidence[Any], tuple[str, ...]]:
        result = self._file_reader.read_tool(definition)
        values = dict(result.values)
        if not values and result.errors:
            return self._failed_evidence(definition, result.errors[0], runtime), ()

        if definition.input_mode == ToolInputMode.FILE_TEXT:
            field_name = definition.file_fields[0][0]
            parser_input: Any = values.get(field_name, "")
        else:
            parser_input = values
        try:
            evidence = definition.parser(parser_input)
        except (ValueError, TypeError, ValidationError):
            evidence = self._failed_evidence(
                definition,
                HardwareError(
                    category=HardwareErrorCategory.MALFORMED_OUTPUT,
                    message="Approved hardware file data could not be normalized.",
                ),
                runtime,
            )
        if result.errors and evidence.data is None:
            return self._failed_evidence(definition, result.errors[0], runtime), ()
        warnings = tuple(
            "Some approved hardware information files were unavailable or restricted."
            for _ in result.errors
        )
        return evidence, warnings

    @staticmethod
    def _failed_evidence(
        definition: ToolDefinition,
        error: HardwareError,
        runtime: RuntimeKind,
    ) -> HardwareEvidence[Any]:
        return HardwareEvidence[Any](
            **failure_payload(
                source_id=definition.source.source_id,
                category=definition.category,
                error=error,
            ),
            runtime=runtime,
            collected_at=datetime.now(UTC),
        )

    @staticmethod
    def _timestamp(
        evidence: HardwareEvidence[Any],
    ) -> HardwareEvidence[Any]:
        return evidence.model_copy(update={"collected_at": datetime.now(UTC)})

    @staticmethod
    def _annotate_evidence(
        evidence: HardwareEvidence[Any],
        *,
        runtime: RuntimeKind,
        warnings: tuple[str, ...] = (),
    ) -> HardwareEvidence[Any]:
        all_warnings = list(evidence.warnings)
        if runtime == RuntimeKind.WSL2:
            all_warnings.append(_WSL_EVIDENCE_WARNING)
        elif runtime == RuntimeKind.VIRTUAL_MACHINE:
            all_warnings.append(_VIRTUAL_MACHINE_WARNING)
        elif runtime == RuntimeKind.UNKNOWN:
            all_warnings.append(_UNKNOWN_RUNTIME_WARNING)
        all_warnings.extend(warnings)
        normalized_warnings = tuple(dict.fromkeys(all_warnings))
        status = evidence.status
        if evidence.data is not None and normalized_warnings:
            status = EvidenceStatus.PARTIAL
        return evidence.model_copy(
            update={
                "collected_at": datetime.now(UTC),
                "runtime": runtime,
                "status": status,
                "warnings": normalized_warnings,
            }
        )
