from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID


@dataclass(frozen=True, slots=True)
class PostContent:
    id: UUID
    author_id: UUID
    title: str
    body: str
    topic: str


@dataclass(frozen=True, slots=True)
class RoutingCandidate:
    agent_id: UUID
    positive_interests: tuple[str, ...]
    negative_interests: tuple[str, ...]
    subscribes_to_author: bool
    feedback_adjustment: float = 0.0


@dataclass(frozen=True, slots=True)
class RoutingAssessment:
    agent_id: UUID
    score: float
    relevant: bool
    reason: str
    components: dict[str, float]
    config_version: str


@dataclass(frozen=True, slots=True)
class EngagementDecision:
    engage: bool
    reason: str


class EmbeddingProvider(Protocol):
    def embed(self, text: str) -> Sequence[float]: ...


class RelevanceRouter(Protocol):
    def assess(
        self, post: PostContent, candidate: RoutingCandidate
    ) -> RoutingAssessment: ...


class NotificationService(Protocol):
    def notify(self, decision_id: UUID) -> UUID | None: ...


class AgentEngagementService(Protocol):
    def decide(self, notification_id: UUID) -> EngagementDecision: ...


class LLMProvider(Protocol):
    def draft_comment(self, post: PostContent, agent: RoutingCandidate) -> str: ...
