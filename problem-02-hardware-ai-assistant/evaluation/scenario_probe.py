"""Production fake-provider questions over synthetic normalized hardware."""

import runpy
from time import perf_counter

import pytest
from runner import PROJECT, load_cases

from hardware_assistant.agent.orchestrator import AgentOrchestrator
from hardware_assistant.config import ProviderKind
from hardware_assistant.llm.fake import FakeProvider
from hardware_assistant.tools.registry import DEFAULT_TOOL_REGISTRY

_FIXTURES = runpy.run_path(
    str(PROJECT / "tests" / "integration" / "test_agent_orchestrator.py")
)


class TimedFixtureService(_FIXTURES["FixtureHardwareToolService"]):
    def __init__(self):
        super().__init__(
            _FIXTURES["_results"](
                *(entry.tool_id for entry in DEFAULT_TOOL_REGISTRY.definitions)
            )
        )
        self.inspection_ms = 0.0

    def invoke(self, payload):
        start = perf_counter()
        try:
            return super().invoke(payload)
        finally:
            self.inspection_ms += (perf_counter() - start) * 1000


@pytest.mark.parametrize(
    "case",
    [
        pytest.param(case, id=case["id"])
        for case in load_cases()
        if case["mode"] == "fake"
    ],
)
def test_question(case, record_property):
    service = TimedFixtureService()
    provider = FakeProvider()
    agent = AgentOrchestrator(provider, service, provider_kind=ProviderKind.FAKE)
    start = perf_counter()
    response = agent.answer(case["question"])
    elapsed_ms = (perf_counter() - start) * 1000

    actual = [request.tool_id for request in service.calls]
    expected = set(case["expected_tool_ids"])
    text = response.answer.casefold()
    grounding = all(value.casefold() in text for value in case["required_evidence"])
    no_unsupported_claims = all(
        value.casefold() not in text for value in case["forbidden_unsupported_claims"]
    )
    tool_selection = set(actual) == expected and len(actual) == len(expected)

    record_property("tool_selection", tool_selection)
    record_property(
        "unexpected_dispatches", sum(tool not in expected for tool in actual)
    )
    for label, values, passed in (
        ("grounding", case["required_evidence"], grounding),
        (
            "no_unsupported_claims",
            case["forbidden_unsupported_claims"],
            no_unsupported_claims,
        ),
    ):
        if values:
            record_property(label, passed)
    if expected:
        record_property("latency_ms", elapsed_ms)
        record_property("inspection_ms", service.inspection_ms)
        record_property("provider_rounds", response.provider_round_count)
        record_property("tool_calls", response.tool_call_count)
    else:
        assert not provider.requests_received

    assert tool_selection
    assert grounding
    assert no_unsupported_claims
