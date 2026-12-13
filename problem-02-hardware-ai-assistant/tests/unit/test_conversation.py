from __future__ import annotations

from hardware_assistant.conversation import (
    ConversationLimits,
    ConversationManager,
    ConversationTopic,
)


def _record(
    manager: ConversationManager,
    question: str,
    topics: tuple[ConversationTopic, ...],
    answer: str = "Evidence-backed answer.",
) -> None:
    manager.record(question, answer, topics)


def test_followups_resolve_only_from_matching_recent_context() -> None:
    manager = ConversationManager()
    assert manager.resolve("How many cores does it have?").clarification

    cpu_question = "What processor do I have?"
    cpu_resolution = manager.resolve(cpu_question)
    assert cpu_resolution.topics == (ConversationTopic.CPU,)
    _record(manager, cpu_question, cpu_resolution.topics)

    core_followup = manager.resolve("How many cores does it have?")
    assert core_followup.clarification is None
    assert core_followup.topics == (ConversationTopic.CPU,)

    architecture_followup = manager.resolve("What about its architecture?")
    assert architecture_followup.clarification is None
    assert architecture_followup.topics == (ConversationTopic.CPU,)
    assert manager.resolve("How is it?").clarification

    assert manager.resolve("What is its capacity?").clarification


def test_ram_and_storage_followups_resolve_from_the_latest_topic() -> None:
    manager = ConversationManager()
    ram_question = "How much RAM do I have?"
    ram_resolution = manager.resolve(ram_question)
    assert ram_resolution.topics == (ConversationTopic.RAM,)
    _record(manager, ram_question, ram_resolution.topics)

    assert manager.resolve("Can I upgrade it?").topics == (ConversationTopic.RAM,)
    assert manager.resolve("How many slots are available?").topics == (
        ConversationTopic.RAM,
    )

    storage_question = "Is my storage an SSD?"
    storage_resolution = manager.resolve(storage_question)
    assert storage_resolution.topics == (ConversationTopic.STORAGE,)
    _record(manager, storage_question, storage_resolution.topics)

    capacity = manager.resolve("What is its capacity?")
    assert capacity.clarification is None
    assert capacity.topics == (ConversationTopic.STORAGE,)


def test_ambiguous_upgrade_and_capacity_followups_request_clarification() -> None:
    manager = ConversationManager()
    assert manager.resolve("Can I upgrade it?").clarification
    assert manager.resolve("How many slots are available?").clarification
    assert manager.resolve("What is its capacity?").clarification

    _record(
        manager,
        "Tell me about the CPU and storage.",
        (ConversationTopic.CPU, ConversationTopic.STORAGE),
    )
    assert manager.resolve("What is its capacity?").clarification
    assert manager.resolve("Can I upgrade it?").clarification


def test_explicit_category_switch_does_not_inherit_the_previous_topic() -> None:
    manager = ConversationManager()
    question = "What CPU model do I have?"
    resolution = manager.resolve(question)
    _record(manager, question, resolution.topics)

    memory = manager.resolve("How much OS-visible memory is available?")
    assert memory.clarification is None
    assert memory.topics == (ConversationTopic.MEMORY,)


def test_exchange_and_serialized_context_bounds_evict_whole_turns() -> None:
    manager = ConversationManager(
        ConversationLimits(max_exchanges=2, max_context_bytes=32_768)
    )
    for index in range(3):
        question = f"What CPU model do I have? Turn {index}."
        _record(manager, question, (ConversationTopic.CPU,), "A" * 100)

    assert len(manager.exchanges) == 2
    assert "Turn 0" not in manager.provider_context()
    assert "Turn 1" in manager.provider_context()
    assert manager.context_bytes <= 32_768


def test_large_unicode_response_is_summarized_without_breaking_exchange() -> None:
    manager = ConversationManager()
    _record(
        manager,
        "What CPU model do I have?",
        (ConversationTopic.CPU,),
        "芯" * 12_000,
    )

    assert len(manager.exchanges) == 1
    assert "omitted from retained context" in manager.exchanges[0].assistant_message
    assert manager.context_bytes <= 32_768


def test_clear_and_question_length_limit() -> None:
    manager = ConversationManager()
    assert manager.resolve("x" * 4097).clarification

    _record(manager, "What CPU model do I have?", (ConversationTopic.CPU,))
    manager.clear()

    assert manager.exchanges == ()
    assert manager.context_bytes == 2
