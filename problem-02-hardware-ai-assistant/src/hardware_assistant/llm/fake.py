from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from pydantic import ValidationError

from hardware_assistant.llm.contracts import (
    MessageRole,
    ProviderCapabilities,
    ProviderErrorCategory,
    ProviderFailure,
    ProviderRequest,
    ProviderResponse,
    ProviderToolCall,
    provider_error,
)


class FakeProvider:
    """Deterministic offline contract provider; it does not perform AI inference."""

    def __init__(
        self,
        responses: Sequence[
            ProviderResponse | ProviderFailure | Mapping[str, Any]
        ] = (),
    ) -> None:
        self._responses = tuple(responses)
        self._has_configured_responses = bool(self._responses)
        self._response_index = 0
        self._simulated_call_number = 0
        self.requests_received: list[ProviderRequest] = []

    @property
    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            provider="fake",
            native_tool_calling=True,
            tool_result_messages=True,
            cloud=False,
            maximum_tool_calls=10,
        )

    def generate(self, request: ProviderRequest) -> ProviderResponse:
        self.requests_received.append(ProviderRequest.model_validate(request))
        if not self._has_configured_responses:
            return self._generate_simulation_response(request)
        if self._response_index >= len(self._responses):
            raise provider_error(
                ProviderErrorCategory.PROVIDER_FAILURE,
                "The fake provider has no configured response.",
            )
        response = self._responses[self._response_index]
        self._response_index += 1
        if isinstance(response, ProviderFailure):
            raise response
        try:
            normalized = (
                response
                if isinstance(response, ProviderResponse)
                else ProviderResponse.model_validate(response)
            )
        except ValidationError:
            raise provider_error(
                ProviderErrorCategory.MALFORMED_RESPONSE,
                "The fake provider response is malformed.",
            ) from None
        if normalized.provider != "fake":
            raise provider_error(
                ProviderErrorCategory.MALFORMED_RESPONSE,
                "A simulated response cannot identify as a live provider.",
            )
        return normalized

    def _generate_simulation_response(
        self,
        request: ProviderRequest,
    ) -> ProviderResponse:
        completed_tools = {
            message.tool_name
            for message in request.messages
            if message.role == MessageRole.TOOL
        }
        pending_tools = tuple(
            declaration
            for declaration in request.tools
            if declaration.name not in completed_tools
        )
        maximum_calls = self.capabilities.maximum_tool_calls
        if pending_tools:
            calls: list[ProviderToolCall] = []
            for declaration in pending_tools[:maximum_calls]:
                self._simulated_call_number += 1
                calls.append(
                    ProviderToolCall(
                        call_id=f"fake-call-{self._simulated_call_number}",
                        name=declaration.name,
                        arguments={},
                    )
                )
            return ProviderResponse(
                provider="fake",
                model="simulated",
                tool_calls=tuple(calls),
            )
        return ProviderResponse(
            provider="fake",
            model="simulated",
            text=(
                "Offline simulation received the normalized tool results; "
                "no AI inference was performed."
            ),
        )
