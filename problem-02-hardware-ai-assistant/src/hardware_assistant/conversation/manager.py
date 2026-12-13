from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from enum import StrEnum
from typing import Annotated

from pydantic import Field, StringConstraints, model_validator

from hardware_assistant.agent.answering import required_tool_ids
from hardware_assistant.schemas.common import StrictHardwareModel

ConversationText = Annotated[
    str,
    StringConstraints(strict=True, strip_whitespace=False, min_length=1),
]

_UPGRADE_PATTERN = re.compile(r"\bupgrad(?:e[sd]?|ing|e?able|e?ability)\b", re.I)
_SLOT_PATTERN = re.compile(r"\bslots?\b", re.I)
_CAPACITY_PATTERN = re.compile(r"\b(capacity|size)\b", re.I)
_PRONOUN_PATTERN = re.compile(r"\b(it|its|they|them|their|this|that)\b", re.I)
_CPU_ATTRIBUTE_PATTERN = re.compile(
    r"\b(core|cores|thread|threads|architecture|processor|cpu)\b",
    re.I,
)


class ConversationTopic(StrEnum):
    CPU = "cpu"
    MEMORY = "memory"
    RAM = "ram"
    STORAGE = "storage"
    GPU = "gpu"
    FIRMWARE = "firmware"
    RUNTIME = "runtime"


class ConversationLimits(StrictHardwareModel):
    max_exchanges: int = Field(default=10, strict=True, ge=1, le=10)
    max_context_bytes: int = Field(default=32_768, strict=True, ge=256, le=32_768)
    max_question_length: int = Field(default=4096, strict=True, ge=1, le=4096)


class ConversationExchange(StrictHardwareModel):
    user_message: Annotated[
        ConversationText,
        StringConstraints(max_length=4096),
    ]
    assistant_message: Annotated[
        ConversationText,
        StringConstraints(max_length=16_384),
    ]
    topics: tuple[ConversationTopic, ...] = Field(default=(), max_length=7)
    created_at: datetime


class QuestionResolution(StrictHardwareModel):
    effective_question: Annotated[
        str,
        StringConstraints(strict=True, max_length=4096),
    ]
    topics: tuple[ConversationTopic, ...] = Field(default=(), max_length=7)
    clarification: (
        Annotated[str, StringConstraints(strict=True, min_length=1, max_length=256)]
        | None
    ) = None

    @model_validator(mode="after")
    def validate_resolution(self) -> QuestionResolution:
        if self.clarification is None and not self.effective_question:
            raise ValueError("A resolved question is required.")
        if self.clarification is not None and self.effective_question:
            raise ValueError("A clarification cannot also resolve a question.")
        return self


_TOOL_TOPICS: tuple[tuple[str, ConversationTopic], ...] = (
    ("hardware.cpu.inspect", ConversationTopic.CPU),
    ("hardware.memory.inspect", ConversationTopic.MEMORY),
    ("hardware.memory.proc_inspect", ConversationTopic.MEMORY),
    ("hardware.ram.inspect", ConversationTopic.RAM),
    ("hardware.storage.inspect", ConversationTopic.STORAGE),
    ("hardware.gpu.inspect", ConversationTopic.GPU),
    ("hardware.motherboard.inspect", ConversationTopic.FIRMWARE),
    ("hardware.bios.inspect", ConversationTopic.FIRMWARE),
    ("hardware.firmware.smbios_inspect", ConversationTopic.FIRMWARE),
    ("hardware.runtime.inspect", ConversationTopic.RUNTIME),
)


class ConversationManager:
    """Bounded, in-memory context; stored evidence is never reused as current."""

    def __init__(self, limits: ConversationLimits | None = None) -> None:
        self._limits = limits or ConversationLimits()
        self._exchanges: list[ConversationExchange] = []

    @property
    def exchanges(self) -> tuple[ConversationExchange, ...]:
        return tuple(self._exchanges)

    @property
    def limits(self) -> ConversationLimits:
        return self._limits

    @property
    def context_bytes(self) -> int:
        return len(self.provider_context().encode("utf-8"))

    def provider_context(self) -> str:
        return json.dumps(
            [exchange.model_dump(mode="json") for exchange in self._exchanges],
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
        )

    def clear(self) -> None:
        self._exchanges.clear()

    def resolve(self, question: str) -> QuestionResolution:
        if not isinstance(question, str) or not question.strip():
            return QuestionResolution(
                effective_question="",
                clarification="Please enter a non-empty hardware question.",
            )
        if len(question) > self._limits.max_question_length:
            return QuestionResolution(
                effective_question="",
                clarification="That question exceeds the 4,096-character limit.",
            )

        tool_ids = required_tool_ids(question)
        topics = _topics_for_question(question, tool_ids)
        last_topics = self._exchanges[-1].topics if self._exchanges else ()
        last_topic = last_topics[0] if len(last_topics) == 1 else None
        has_pronoun = _PRONOUN_PATTERN.search(question) is not None
        has_explicit_target = _has_explicit_target(question)

        if _UPGRADE_PATTERN.search(question) and not has_explicit_target:
            if last_topic == ConversationTopic.RAM:
                return _resolution_with_added_subject(
                    question,
                    "RAM",
                    topics=(ConversationTopic.RAM,),
                )
            return _clarification(
                "Do you mean upgrading RAM, storage, or another component?"
            )

        if _SLOT_PATTERN.search(question) and not has_explicit_target:
            if last_topic == ConversationTopic.RAM:
                return _resolution_with_added_subject(
                    question,
                    "RAM",
                    topics=(ConversationTopic.RAM,),
                )
            return _clarification("Which component's slots do you mean?")

        if _CAPACITY_PATTERN.search(question) and has_pronoun:
            if last_topic == ConversationTopic.STORAGE:
                return _resolution_with_added_subject(
                    question,
                    "storage",
                    topics=(ConversationTopic.STORAGE,),
                )
            return _clarification(
                "Do you mean storage capacity or installed memory capacity?"
            )

        if has_pronoun and not has_explicit_target:
            if not last_topics:
                return _clarification("Which hardware component are you referring to?")
            if topics and not any(topic in last_topics for topic in topics):
                return _clarification("Which hardware component are you referring to?")
            if (
                _CPU_ATTRIBUTE_PATTERN.search(question)
                and ConversationTopic.CPU not in last_topics
            ):
                return _clarification(
                    "Are you asking about the CPU or a different component?"
                )
            if topics:
                return QuestionResolution(
                    effective_question=question,
                    topics=topics,
                )
            return _clarification("Which hardware component are you referring to?")

        if not topics and _CAPACITY_PATTERN.search(question):
            if last_topic == ConversationTopic.STORAGE:
                return _resolution_with_added_subject(
                    question,
                    "storage",
                    topics=(ConversationTopic.STORAGE,),
                )
            return _clarification(
                "Do you mean storage capacity or installed memory capacity?"
            )
        if not topics and _SLOT_PATTERN.search(question):
            if last_topic == ConversationTopic.RAM:
                return _resolution_with_added_subject(
                    question,
                    "RAM",
                    topics=(ConversationTopic.RAM,),
                )
            return _clarification("Which component's slots do you mean?")

        return QuestionResolution(effective_question=question, topics=topics)

    def record(
        self,
        user_message: str,
        assistant_message: str,
        topics: tuple[ConversationTopic, ...],
    ) -> None:
        if len(user_message) > self._limits.max_question_length:
            raise ValueError("The user message exceeds the configured length limit.")
        exchange = ConversationExchange(
            user_message=user_message,
            assistant_message=assistant_message,
            topics=topics,
            created_at=datetime.now(UTC),
        )
        self._exchanges.append(exchange)
        self._fit_context()

    def _fit_context(self) -> None:
        while (
            len(self._exchanges) > self._limits.max_exchanges
            or self.context_bytes > self._limits.max_context_bytes
        ):
            if len(self._exchanges) > 1:
                self._exchanges.pop(0)
                continue
            exchange = self._exchanges[0].model_copy(
                update={
                    "assistant_message": (
                        "The earlier assistant response was omitted from retained "
                        "context to meet the size limit."
                    )
                }
            )
            self._exchanges[0] = exchange
            while self.context_bytes > self._limits.max_context_bytes:
                if len(exchange.user_message) <= 1:
                    raise ValueError(
                        "The context-size limit is too small to retain an exchange."
                    )
                shortened = _clip_utf8(
                    exchange.user_message,
                    max(1, len(exchange.user_message.encode("utf-8")) // 2),
                )
                exchange = exchange.model_copy(update={"user_message": shortened})
                self._exchanges[0] = exchange


def _topics_for_question(
    question: str,
    tool_ids: tuple[str, ...],
) -> tuple[ConversationTopic, ...]:
    explicit_patterns: tuple[tuple[ConversationTopic, str], ...] = (
        (ConversationTopic.CPU, r"\b(cpus?|processors?)\b"),
        (
            ConversationTopic.RAM,
            r"\b(ram|dimm|memory modules?|memory slots?|ram slots?)\b",
        ),
        (ConversationTopic.MEMORY, r"\b(memory|swap)\b"),
        (
            ConversationTopic.STORAGE,
            r"\b(storage|disks?|drives?|ssds?|hdds?|nvme|sata|block devices?)\b",
        ),
        (
            ConversationTopic.GPU,
            r"\b(gpu|graphics|video card|display adapter)\b",
        ),
        (
            ConversationTopic.FIRMWARE,
            r"\b(motherboard|mainboard|bios|firmware|smbios)\b",
        ),
        (
            ConversationTopic.RUNTIME,
            r"\b(runtime|wsl|linux|virtual machine|vm)\b",
        ),
    )
    explicit_topics = tuple(
        topic
        for topic, pattern in explicit_patterns
        if re.search(pattern, question, re.I)
    )
    if explicit_topics:
        return explicit_topics

    selected = set(tool_ids)
    return tuple(
        dict.fromkeys(topic for tool_id, topic in _TOOL_TOPICS if tool_id in selected)
    )


def _has_explicit_target(question: str) -> bool:
    return bool(
        re.search(
            r"\b(cpus?|processors?|ram|dimms?|memory modules?|memory slots?|ram slots?|"
            r"memory|swap|storage|disks?|drives?|ssds?|hdds?|nvme|sata|gpu|graphics|"
            r"video card|display adapter|motherboard|mainboard|bios|firmware|"
            r"smbios|runtime|wsl|linux|virtual machine|vm)\b",
            question,
            re.I,
        )
    )


def _resolution_with_added_subject(
    question: str,
    subject: str,
    *,
    topics: tuple[ConversationTopic, ...],
) -> QuestionResolution:
    effective = f"{subject}: {question}"
    if len(effective) > 4096:
        return _clarification(
            "Please repeat that follow-up more briefly so I can resolve it safely."
        )
    return QuestionResolution(effective_question=effective, topics=topics)


def _clarification(message: str) -> QuestionResolution:
    return QuestionResolution(effective_question="", clarification=message)


def _clip_utf8(value: str, byte_limit: int) -> str:
    encoded = value.encode("utf-8")
    if len(encoded) <= byte_limit:
        return value
    return encoded[:byte_limit].decode("utf-8", errors="ignore") or "?"
