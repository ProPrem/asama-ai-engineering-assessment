from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from datetime import UTC, datetime

from hardware_assistant.config import LLMConfiguration, ProviderKind
from hardware_assistant.llm.contracts import (
    MessageRole,
    ProviderFailure,
    ProviderMessage,
    ProviderRequest,
    ProviderResponse,
)
from hardware_assistant.llm.evidence import make_tool_result_message
from hardware_assistant.llm.factory import create_provider
from hardware_assistant.llm.tool_contracts import (
    ProviderToolNameMap,
    ToolCallValidationError,
    ValidatedToolCall,
    provider_tool_declarations,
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
from hardware_assistant.schemas.memory import MemoryUsage
from hardware_assistant.schemas.tools import ToolResponse

_FREE_MODEL = "gemini-4-hydrogen"


class SmokeTestFailure(RuntimeError):
    pass


def _request(*messages: ProviderMessage) -> ProviderRequest:
    return ProviderRequest(
        messages=messages,
        tools=provider_tool_declarations(),
        max_output_tokens=128,
    )


def _validated_calls(response: ProviderResponse) -> tuple[ValidatedToolCall, ...]:
    try:
        return validate_tool_calls(response.tool_calls)
    except ToolCallValidationError as error:
        raise SmokeTestFailure(
            f"Provider tool calls rejected by central validation ({error.category})."
        ) from None


def _require_tool_set(
    calls: tuple[ValidatedToolCall, ...],
    required: set[str],
) -> None:
    actual = {call.tool_id for call in calls}
    if actual != required:
        raise SmokeTestFailure(
            "The model did not return the exact requested registered tool set."
        )


def _synthetic_results() -> dict[str, ToolResponse]:
    return {
        "hardware.cpu.inspect": HardwareEvidence[CPUInfo](
            source_id="cpu.lscpu",
            category=HardwareCategory.CPU,
            collected_at=datetime.now(UTC),
            runtime=RuntimeKind.WSL2,
            data=CPUInfo(
                model="Synthetic WSL CPU",
                architecture="x86_64",
                logical_processors=8,
            ),
            status=EvidenceStatus.PARTIAL,
            warnings=("Synthetic WSL evidence; physical CPU is unverified.",),
        ),
        "hardware.memory.inspect": HardwareEvidence[MemoryUsage](
            source_id="memory.free_bytes",
            category=HardwareCategory.MEMORY,
            collected_at=datetime.now(UTC),
            runtime=RuntimeKind.WSL2,
            data=None,
            status=EvidenceStatus.UNAVAILABLE,
            error=HardwareError(
                category=HardwareErrorCategory.UNAVAILABLE_HARDWARE_INFORMATION,
                message="Synthetic fixture: OS-visible memory evidence unavailable.",
            ),
        ),
    }


def _run_smoke(configuration: LLMConfiguration) -> None:
    provider = create_provider(configuration)
    try:
        text_response = provider.generate(
            _request(
                ProviderMessage(
                    role=MessageRole.USER,
                    content="Reply with one short sentence and do not call a tool.",
                )
            )
        )
        text_calls = _validated_calls(text_response)
        if text_calls or not text_response.text:
            raise SmokeTestFailure("Plain-text request did not return text only.")
        print("plain_text=PASS")

        name_map = ProviderToolNameMap()
        for tool_id, prompt in (
            (
                "hardware.cpu.inspect",
                "Call only the registered CPU inspection tool.",
            ),
            (
                "hardware.memory.inspect",
                "Call only the registered OS-visible memory inspection tool.",
            ),
        ):
            response = provider.generate(
                _request(ProviderMessage(role=MessageRole.USER, content=prompt))
            )
            calls = _validated_calls(response)
            _require_tool_set(calls, {tool_id})
            if any(
                call.provider_name != name_map.provider_name(tool_id) for call in calls
            ):
                raise SmokeTestFailure("A tool call did not map to its registry entry.")
            print(f"tool_call_{tool_id}=PASS")

        multi_response = provider.generate(
            _request(
                ProviderMessage(
                    role=MessageRole.USER,
                    content=(
                        "Call both the registered CPU inspection tool and the "
                        "registered OS-visible memory inspection tool. Do not request "
                        "any other tool. After receiving their results, state what "
                        "the WSL evidence can and cannot establish."
                    ),
                )
            )
        )
        multi_calls = _validated_calls(multi_response)
        _require_tool_set(
            multi_calls,
            {"hardware.cpu.inspect", "hardware.memory.inspect"},
        )
        print("multiple_tool_calls=PASS")

        assistant_message = ProviderMessage(
            role=MessageRole.ASSISTANT,
            content=multi_response.text or "",
            tool_calls=multi_response.tool_calls,
        )
        result_messages = tuple(
            make_tool_result_message(call, _synthetic_results()[call.tool_id])
            for call in multi_calls
        )
        follow_up = provider.generate(
            _request(
                ProviderMessage(
                    role=MessageRole.USER,
                    content=(
                        "Call both registered tools and explain what can be concluded "
                        "from the returned synthetic evidence."
                    ),
                ),
                assistant_message,
                *result_messages,
            )
        )
        follow_up_calls = _validated_calls(follow_up)
        if follow_up_calls:
            print(
                "evidence_interpretation=BLOCKED "
                "(model requested additional tools; none were dispatched)"
            )
        elif follow_up.text:
            print("synthetic_evidence_function_results=PASS")
            print(f"evidence_interpretation={follow_up.text}")
        else:
            raise SmokeTestFailure("Evidence follow-up returned no text.")
    finally:
        provider.close()


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Opt-in Gemini smoke test using only synthetic WSL hardware evidence."
        )
    )
    parser.add_argument(
        "--run-live",
        action="store_true",
        help="authorize the configured Gemini provider to make smoke-test requests",
    )
    parser.add_argument(
        "--confirm-free-tier",
        action="store_true",
        help=(
            "confirm the Google account is using free-tier access without paid billing"
        ),
    )
    arguments = parser.parse_args(argv)
    if not arguments.run_live:
        parser.error("pass --run-live only after explicitly approving cloud requests")
    if not arguments.confirm_free_tier:
        parser.error(
            "confirm free-tier access and disabled paid billing before running"
        )

    try:
        configuration = LLMConfiguration.from_env()
    except ValueError as error:
        parser.error(str(error))
    if configuration.provider != ProviderKind.GEMINI:
        parser.error("LLM_PROVIDER must be gemini.")
    if not configuration.allow_cloud_inference:
        parser.error("ALLOW_CLOUD_INFERENCE must be true.")
    if not configuration.gemini_api_key:
        parser.error("GEMINI_API_KEY is not configured.")
    if configuration.model != _FREE_MODEL:
        parser.error(f"LLM_MODEL must be {_FREE_MODEL} for this smoke test.")

    try:
        _run_smoke(configuration)
    except SmokeTestFailure as error:
        print(f"gemini_smoke=FAIL: {error}", file=sys.stderr)
        return 1
    except ProviderFailure as error:
        print(
            f"gemini_smoke=FAIL: {error.error.category.value}: {error.error.message}",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
