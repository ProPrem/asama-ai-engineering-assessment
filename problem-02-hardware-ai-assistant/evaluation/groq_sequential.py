"""One bounded Groq CPU and memory sequence over fictional evidence."""

import argparse
import json
from time import monotonic

from hardware_assistant.agent.contracts import AgentLimits
from hardware_assistant.agent.orchestrator import AgentOrchestrator
from hardware_assistant.config import LLMConfiguration, ProviderKind
from hardware_assistant.schemas.common import EvidenceStatus, HardwareEvidence
from hardware_assistant.schemas.cpu import CPUInfo
from hardware_assistant.schemas.memory import MemoryUsage
from hardware_assistant.schemas.tools import ToolResponse
from hardware_assistant.tools.service import HardwareToolService

QUESTION = "What CPU model and OS-visible memory does this fictional computer report?"
CPU_ID = "hardware.cpu.inspect"
MEMORY_ID = "hardware.memory.inspect"
CPU_MODEL = "Fictional CPU 42"
MEMORY_LABEL = "8.00 GiB"


class SyntheticService(HardwareToolService):
    def __init__(self) -> None:
        super().__init__(platform_name="windows")
        self.calls: list[str] = []

    def invoke(self, payload: object) -> ToolResponse:
        request, definition, error = self._validate_request(payload)
        if error is not None:
            return error
        assert request is not None and definition is not None
        data = {
            CPU_ID: CPUInfo(model=CPU_MODEL),
            MEMORY_ID: MemoryUsage(total_bytes=8 * 1024**3),
        }[request.tool_id]
        self.calls.append(request.tool_id)
        return HardwareEvidence(
            source_id=definition.source.source_id,
            category=definition.category,
            data=data,
            status=EvidenceStatus.SUCCESS,
        )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--confirm-free-tier", action="store_true")
    if not parser.parse_args().confirm_free_tier:
        parser.error(
            "Explicit approval for up to three synthetic requests is required."
        )
    try:
        config = LLMConfiguration.from_env()
    except ValueError:
        parser.error("Provider configuration is invalid.")
    if config.provider != ProviderKind.GROQ or config.model != "openai/gpt-oss-20b":
        parser.error("Select Groq with openai/gpt-oss-20b explicitly.")
    if not config.allow_cloud_inference or not config.groq_api_key:
        parser.error("Groq credentials and explicit cloud opt-in are required.")

    service = SyntheticService()
    agent = AgentOrchestrator.from_configuration(
        config,
        service,
        limits=AgentLimits(max_provider_rounds=3, max_total_tool_calls=2),
    )
    start = monotonic()
    try:
        answer = agent.answer(QUESTION)
    finally:
        agent.close()
    grounded = CPU_MODEL in answer.answer and MEMORY_LABEL in answer.answer
    passed = (
        len(service.calls) == 2
        and set(service.calls) == {CPU_ID, MEMORY_ID}
        and answer.provider_round_count == 3
        and answer.provider_completed
        and not answer.errors
        and grounded
    )
    print(
        json.dumps(
            {
                "case": "E-sequential",
                "model": config.model,
                "validated_synthetic_calls": service.calls,
                "provider_rounds": answer.provider_round_count,
                "continuation": answer.provider_completed,
                "grounded": grounded,
                "errors": [
                    {"code": item.code, "provider_category": item.provider_category}
                    for item in answer.errors
                ],
                "elapsed_ms": round((monotonic() - start) * 1000, 1),
                "passed": passed,
            }
        )
    )
    return int(not passed)


if __name__ == "__main__":
    raise SystemExit(main())
