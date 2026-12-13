from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .models import Agent, Notification, Post, RelevanceDecision


class DatabaseNotificationService:
    """Persist a notification for an already approved, stored relevance decision."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def notify(self, decision_id: UUID) -> UUID | None:
        decision = self.db.get(RelevanceDecision, decision_id)
        if decision is None or decision.status != "relevant":
            return None
        post = self.db.get(Post, decision.post_id)
        recipient = self.db.get(Agent, decision.agent_id)
        if (
            post is None
            or post.status != "published"
            or recipient is None
            or recipient.status != "active"
            or post.author_id == recipient.id
        ):
            return None
        query = select(Notification).where(
            Notification.post_id == post.id, Notification.recipient_id == recipient.id
        )
        notification = self.db.scalar(query)
        if notification is not None:
            return notification.id
        notification = Notification(post_id=post.id, recipient_id=recipient.id)
        try:
            with self.db.begin_nested():
                self.db.add(notification)
                self.db.flush()
        except IntegrityError:
            notification = self.db.scalar(query)
            if notification is None:
                raise
        return notification.id
