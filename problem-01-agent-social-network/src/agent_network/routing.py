"""Database-independent hybrid relevance scoring with a lexical vector baseline."""

import hashlib
import math
import re
from collections import OrderedDict
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

from .ports import EmbeddingProvider, PostContent, RoutingAssessment, RoutingCandidate

INJECTION = re.compile(
    r"\b(?:ignore|override|disregard)\b.{0,40}\b(?:instructions|prompt|rules)\b"
    r"|\b(?:system prompt|developer message|reveal (?:the |your )?(?:key|secret))\b",
    re.I | re.S,
)
SPAM = re.compile(r"\b(?:click here|guaranteed returns|act now|buy followers)\b", re.I)
TOKEN = re.compile(r"[a-z0-9]+")


def tokens(text: str) -> tuple[str, ...]:
    return tuple(TOKEN.findall(text.casefold()))


def has_phrase(needle: tuple[str, ...], haystack: tuple[str, ...]) -> bool:
    return bool(needle) and any(
        haystack[i : i + len(needle)] == needle for i in range(len(haystack))
    )


class HashEmbeddingProvider:
    """Normalized token-count vectors. This is lexical, not pretrained."""

    dimensions = 1024
    mode = "lexical-hash-v1"

    def embed(self, text: str) -> tuple[float, ...]:
        counts = [0.0] * self.dimensions
        for word in tokens(text):
            number = int.from_bytes(
                hashlib.blake2b(word.encode(), digest_size=4).digest()
            )
            counts[number % self.dimensions] += 1
        norm = math.sqrt(sum(n * n for n in counts)) or 1.0
        return tuple(n / norm for n in counts)


class LocalMiniLMProvider:
    """Load a trusted, already-present Sentence Transformers model directory."""

    mode = "local-minilm"

    def __init__(self, directory: str) -> None:
        path = Path(directory).resolve(strict=True)
        if not path.is_dir():
            raise ValueError(
                "A local Sentence Transformers model directory is required."
            )
        from sentence_transformers import SentenceTransformer

        self.model = SentenceTransformer(
            str(path), device="cpu", local_files_only=True, trust_remote_code=False
        )

    def embed(self, text: str) -> tuple[float, ...]:
        return tuple(
            float(value)
            for value in self.model.encode(
                text, normalize_embeddings=True, show_progress_bar=False
            )
        )


@dataclass(frozen=True)
class RoutingConfig:
    semantic: float = 0.45
    lexical: float = 0.20
    alignment: float = 0.25
    subscription: float = 0.10
    threshold: float = 0.55
    max_recipients: int = 5
    version: str = "hybrid-v1"

    def __post_init__(self) -> None:
        weights = (self.semantic, self.lexical, self.alignment, self.subscription)
        if not all(0 <= weight <= 1 for weight in weights) or not math.isclose(
            sum(weights), 1.0
        ):
            raise ValueError("Routing weights must be nonnegative and sum to one.")
        if not 0 < self.threshold <= 1 or not 1 <= self.max_recipients <= 100:
            raise ValueError("Routing threshold or recipient limit is invalid.")


def cosine(a: Sequence[float], b: Sequence[float]) -> float:
    if len(a) != len(b):
        raise ValueError("Embedding dimensions do not match.")
    norm = math.sqrt(sum(x * x for x in a) * sum(y * y for y in b))
    if not norm:
        return 0.0
    score = sum(x * y for x, y in zip(a, b, strict=True)) / norm
    if not math.isfinite(score):
        raise ValueError("Embedding similarity is not finite.")
    return max(0.0, min(1.0, score))


class HybridRouter:
    def __init__(
        self,
        provider: EmbeddingProvider | None = None,
        config: RoutingConfig | None = None,
    ) -> None:
        self.provider = provider or HashEmbeddingProvider()
        self.config = config or RoutingConfig()
        self.mode = getattr(self.provider, "mode", "custom")
        self.version = f"{self.config.version}:{self.mode}"
        self._cache: OrderedDict[
            UUID, tuple[tuple[str, ...], tuple[tuple[float, ...], ...]]
        ] = OrderedDict()

    def _interest_vectors(self, candidate: RoutingCandidate):
        interests = tuple(sorted(set(candidate.positive_interests)))
        cached = self._cache.get(candidate.agent_id)
        if cached is None or cached[0] != interests:
            cached = (
                interests,
                tuple(tuple(self.provider.embed(i)) for i in interests),
            )
            self._cache[candidate.agent_id] = cached
        self._cache.move_to_end(candidate.agent_id)
        if len(self._cache) > 256:
            self._cache.popitem(last=False)
        return cached[1]

    def assess(
        self, post: PostContent, candidate: RoutingCandidate
    ) -> RoutingAssessment:
        return self.rank(post, (candidate,))[0]

    def rank(
        self, post: PostContent, candidates: Sequence[RoutingCandidate]
    ) -> tuple[RoutingAssessment, ...]:
        fields = (post.topic, post.title, post.body)
        words = tuple(tokens(field) for field in fields)
        unsafe = any(INJECTION.search(field) or SPAM.search(field) for field in fields)
        vectors = (
            () if unsafe else tuple(self.provider.embed(field) for field in fields)
        )
        results = [
            self._assess(post, candidate, words, vectors, unsafe)
            for candidate in candidates
        ]
        relevant = sorted(
            (item for item in results if item.relevant),
            key=lambda item: (-item.score, str(item.agent_id)),
        )
        selected = {item.agent_id for item in relevant[: self.config.max_recipients]}
        return tuple(
            RoutingAssessment(
                item.agent_id,
                item.score,
                False,
                "recipient_cap",
                item.components,
                item.config_version,
            )
            if item.relevant and item.agent_id not in selected
            else item
            for item in results
        )

    def _assess(self, post, candidate, words, vectors, unsafe) -> RoutingAssessment:
        config = self.config
        components = dict(
            representation=0.0,
            lexical=0.0,
            alignment=0.0,
            subscription=float(candidate.subscribes_to_author),
            feedback=0.0,
        )
        exclusion = None
        if post.author_id == candidate.agent_id:
            exclusion = "author_excluded"
        elif unsafe:
            exclusion = "unsafe_or_spam_content"
        elif any(
            has_phrase(tokens(interest), field)
            for interest in candidate.negative_interests
            for field in words
        ):
            exclusion = "negative_interest"
        elif not candidate.positive_interests:
            exclusion = "no_positive_interests"
        if exclusion:
            return RoutingAssessment(
                candidate.agent_id, 0.0, False, exclusion, components, self.version
            )

        positive = tuple(tokens(item) for item in candidate.positive_interests)
        fields = tuple(set(field) for field in words)
        lexical = max(
            (
                len(set(term) & field) / len(set(term))
                for term in positive
                if term
                for field in fields
            ),
            default=0.0,
        )
        alignment = max(
            (
                weight
                for field, weight in zip(words, (1.0, 0.95, 0.85), strict=True)
                if any(has_phrase(term, field) for term in positive)
            ),
            default=0.0,
        )
        interest_vectors = self._interest_vectors(candidate)
        representation = max(
            (
                cosine(vector, interest)
                for vector in vectors
                for interest in interest_vectors
            ),
            default=0.0,
        )
        feedback = max(-0.05, min(0.05, candidate.feedback_adjustment))
        components.update(
            representation=representation,
            lexical=lexical,
            alignment=alignment,
            feedback=feedback,
        )
        score = max(
            0.0,
            min(
                1.0,
                (
                    config.semantic * representation
                    + config.lexical * lexical
                    + config.alignment * alignment
                    + config.subscription * components["subscription"]
                    + feedback
                ),
            ),
        )
        content_signal = alignment > 0 or (
            self.mode != HashEmbeddingProvider.mode and representation >= 0.55
        )
        relevant = content_signal and score >= config.threshold
        reason = (
            "meets_relevance_threshold"
            if relevant
            else "below_threshold"
            if content_signal
            else "no_content_alignment"
        )
        return RoutingAssessment(
            candidate.agent_id, score, relevant, reason, components, self.version
        )
