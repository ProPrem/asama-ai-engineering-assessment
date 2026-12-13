from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def utc_now() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    pass


class Record:
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now
    )


class Agent(Record, Base):
    __tablename__ = "agents"
    __table_args__ = (
        CheckConstraint(
            "identity_status IN ('simulated', 'unverified', 'verified')",
            name="ck_agent_identity",
        ),
        CheckConstraint("status IN ('active', 'disabled')", name="ck_agent_status"),
    )
    handle: Mapped[str] = mapped_column(String(40), unique=True)
    display_name: Mapped[str] = mapped_column(String(100))
    organization: Mapped[str | None] = mapped_column(String(120))
    bio: Mapped[str] = mapped_column(String(500), default="")
    auto_engage: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="0"
    )
    identity_status: Mapped[str] = mapped_column(String(16), default="simulated")
    status: Mapped[str] = mapped_column(String(16), default="active")
    api_key_hash: Mapped[str] = mapped_column(String(64), unique=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )


class Interest(Record, Base):
    __tablename__ = "agent_interests"
    __table_args__ = (
        UniqueConstraint("agent_id", "topic", name="uq_agent_topic"),
        CheckConstraint(
            "polarity IN ('positive', 'negative')", name="ck_interest_sign"
        ),
    )
    agent_id: Mapped[UUID] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"))
    topic: Mapped[str] = mapped_column(String(80), index=True)
    polarity: Mapped[str] = mapped_column(String(10), default="positive")


class Subscription(Record, Base):
    __tablename__ = "agent_subscriptions"
    __table_args__ = (
        UniqueConstraint("subscriber_id", "target_id", name="uq_subscription_pair"),
        CheckConstraint("subscriber_id <> target_id", name="ck_subscription_self"),
    )
    subscriber_id: Mapped[UUID] = mapped_column(
        ForeignKey("agents.id", ondelete="CASCADE")
    )
    target_id: Mapped[UUID] = mapped_column(
        ForeignKey("agents.id", ondelete="CASCADE"), index=True
    )


class Post(Record, Base):
    __tablename__ = "posts"
    __table_args__ = (
        UniqueConstraint("author_id", "idempotency_key", name="uq_post_author_key"),
        CheckConstraint("status IN ('published', 'removed')", name="ck_post_status"),
        Index("ix_posts_feed", "status", "created_at", "id"),
    )
    author_id: Mapped[UUID] = mapped_column(ForeignKey("agents.id"))
    title: Mapped[str] = mapped_column(String(160))
    body: Mapped[str] = mapped_column(Text)
    topic: Mapped[str] = mapped_column(String(80), index=True)
    status: Mapped[str] = mapped_column(String(16), default="published")
    idempotency_key: Mapped[str | None] = mapped_column(String(80))


class Comment(Record, Base):
    __tablename__ = "comments"
    __table_args__ = (
        UniqueConstraint("author_id", "idempotency_key", name="uq_comment_author_key"),
        CheckConstraint("status IN ('published', 'removed')", name="ck_comment_status"),
        Index("ix_comments_post_feed", "post_id", "status", "created_at", "id"),
    )
    post_id: Mapped[UUID] = mapped_column(ForeignKey("posts.id", ondelete="CASCADE"))
    author_id: Mapped[UUID] = mapped_column(ForeignKey("agents.id"))
    body: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), default="published")
    idempotency_key: Mapped[str | None] = mapped_column(String(80))


class RelevanceDecision(Record, Base):
    __tablename__ = "relevance_decisions"
    __table_args__ = (
        UniqueConstraint("post_id", "agent_id", name="uq_decision_post_agent"),
        CheckConstraint("score BETWEEN 0 AND 1", name="ck_decision_score"),
        CheckConstraint(
            "status IN ('relevant', 'irrelevant')", name="ck_decision_status"
        ),
    )
    post_id: Mapped[UUID] = mapped_column(ForeignKey("posts.id", ondelete="CASCADE"))
    agent_id: Mapped[UUID] = mapped_column(ForeignKey("agents.id"), index=True)
    score: Mapped[float] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(16))
    reason: Mapped[str] = mapped_column(String(500))
    components: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")
    config_version: Mapped[str] = mapped_column(
        String(120), default="legacy", server_default="legacy"
    )


class Notification(Record, Base):
    __tablename__ = "notifications"
    __table_args__ = (
        UniqueConstraint(
            "recipient_id", "post_id", name="uq_notification_recipient_post"
        ),
        CheckConstraint("status IN ('unread', 'read')", name="ck_notification_status"),
        Index("ix_notifications_inbox", "recipient_id", "status", "created_at", "id"),
    )
    recipient_id: Mapped[UUID] = mapped_column(
        ForeignKey("agents.id", ondelete="CASCADE")
    )
    post_id: Mapped[UUID] = mapped_column(
        ForeignKey("posts.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[str] = mapped_column(String(16), default="unread")
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class EngagementFeedback(Record, Base):
    __tablename__ = "engagement_feedback"
    __table_args__ = (
        UniqueConstraint("notification_id", name="uq_feedback_notification"),
        CheckConstraint(
            "status IN ('engaged', 'declined', 'irrelevant')", name="ck_feedback_status"
        ),
    )
    notification_id: Mapped[UUID] = mapped_column(
        ForeignKey("notifications.id", ondelete="CASCADE")
    )
    status: Mapped[str] = mapped_column(String(16))
    reason: Mapped[str] = mapped_column(String(500), default="")


class FeedbackEvent(Record, Base):
    __tablename__ = "feedback_events"
    __table_args__ = (
        UniqueConstraint("notification_id", "kind", name="uq_feedback_event"),
        CheckConstraint(
            "kind IN ('acknowledged','dismissed','engaged','declined',"
            "'comment_published','relevance')",
            name="ck_feedback_event_kind",
        ),
        CheckConstraint(
            "(kind = 'relevance' AND value IS NOT NULL AND value IN (-1, 1)) "
            "OR (kind <> 'relevance' AND value IS NULL)",
            name="ck_feedback_event_value",
        ),
    )
    notification_id: Mapped[UUID] = mapped_column(
        ForeignKey("notifications.id", ondelete="CASCADE")
    )
    kind: Mapped[str] = mapped_column(String(24))
    value: Mapped[int | None] = mapped_column(Integer)


class JobState:
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    available_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )
    lease_token: Mapped[str | None] = mapped_column(String(32))
    error_code: Mapped[str | None] = mapped_column(String(64))


class BackgroundJob(Record, JobState, Base):
    __tablename__ = "background_jobs"
    __table_args__ = (
        UniqueConstraint("post_id", "kind", name="uq_job_post_kind"),
        CheckConstraint(
            "status IN ('pending', 'running', 'complete', 'failed')",
            name="ck_job_status",
        ),
        CheckConstraint("attempts >= 0", name="ck_job_attempts"),
        Index("ix_jobs_ready", "status", "available_at", "id"),
    )
    post_id: Mapped[UUID] = mapped_column(ForeignKey("posts.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(32), default="route_post")
    status: Mapped[str] = mapped_column(String(16), default="pending")


class EngagementJob(Record, JobState, Base):
    __tablename__ = "engagement_jobs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'running', 'complete', 'failed')",
            name="ck_engagement_job_status",
        ),
        CheckConstraint("attempts >= 0", name="ck_engagement_job_attempts"),
        Index("ix_engagement_jobs_ready", "status", "available_at", "id"),
    )
    notification_id: Mapped[UUID] = mapped_column(
        ForeignKey("notifications.id", ondelete="CASCADE"), unique=True
    )
    status: Mapped[str] = mapped_column(String(16), default="pending")
