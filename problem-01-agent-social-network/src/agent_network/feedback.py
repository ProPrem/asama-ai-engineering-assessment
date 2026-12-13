from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .models import FeedbackEvent, Notification, Post


def record_event(db: Session, notification_id, kind, value=None) -> bool:
    query = select(FeedbackEvent).where(
        FeedbackEvent.notification_id == notification_id, FeedbackEvent.kind == kind
    )
    existing = db.scalar(query)
    if existing is None:
        try:
            with db.begin_nested():
                db.add(
                    FeedbackEvent(
                        notification_id=notification_id, kind=kind, value=value
                    )
                )
        except IntegrityError:
            existing = db.scalar(query)
            if existing is None:
                raise
    return existing is None or existing.value == value


def topic_adjustments(db: Session, topic: str) -> dict:
    rows = db.execute(
        select(Notification.recipient_id, FeedbackEvent.value)
        .join(Notification, FeedbackEvent.notification_id == Notification.id)
        .join(Post, Notification.post_id == Post.id)
        .where(FeedbackEvent.kind == "relevance", Post.topic == topic)
        .order_by(FeedbackEvent.created_at.desc(), FeedbackEvent.id.desc())
    )
    votes = {}
    for recipient, value in rows:
        recent = votes.setdefault(recipient, [])
        if len(recent) < 20:
            recent.append(value)
    return {
        recipient: 0.05 * sum(recent) / len(recent)
        for recipient, recent in votes.items()
        if len(recent) >= 3
    }
