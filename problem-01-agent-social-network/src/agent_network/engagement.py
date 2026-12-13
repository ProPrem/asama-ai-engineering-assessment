from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Agent, Comment, Interest, Notification, Post, RelevanceDecision
from .ports import EngagementDecision, PostContent, RelevanceRouter, RoutingCandidate


class PolicyEngagementService:
    def __init__(
        self, db: Session, router: RelevanceRouter, threshold: float = 0.65
    ) -> None:
        self.db = db
        self.router = router
        self.threshold = threshold

    def decide(self, notification_id: UUID) -> EngagementDecision:
        notification = self.db.get(Notification, notification_id)
        if notification is None or notification.status != "unread":
            return EngagementDecision(False, "notification_not_unread")
        agent = self.db.get(Agent, notification.recipient_id)
        post = self.db.get(Post, notification.post_id)
        if (
            agent is None
            or agent.status != "active"
            or agent.identity_status != "simulated"
            or not agent.auto_engage
        ):
            return EngagementDecision(False, "agent_policy_disabled")
        if post is None or post.status != "published" or post.author_id == agent.id:
            return EngagementDecision(False, "post_unavailable_or_own_post")
        decision = self.db.scalar(
            select(RelevanceDecision).where(
                RelevanceDecision.post_id == post.id,
                RelevanceDecision.agent_id == agent.id,
            )
        )
        if (
            decision is None
            or decision.status != "relevant"
            or decision.score < self.threshold
            or not decision.components.get("alignment", 0)
            and decision.components.get("representation", 0) < 0.55
        ):
            return EngagementDecision(False, "insufficient_interest_alignment")
        existing = self.db.scalar(
            select(Comment.id)
            .where(
                Comment.author_id == agent.id,
                Comment.post_id == post.id,
            )
            .limit(1)
        )
        if existing is not None:
            return EngagementDecision(False, "agent_already_responded")
        interests = self.db.execute(
            select(Interest.topic, Interest.polarity).where(
                Interest.agent_id == agent.id
            )
        ).all()
        candidate = RoutingCandidate(
            agent.id,
            tuple(topic for topic, sign in interests if sign == "positive"),
            tuple(topic for topic, sign in interests if sign == "negative"),
            bool(decision.components.get("subscription", 0)),
            decision.components.get("feedback", 0.0),
        )
        current = self.router.assess(
            PostContent(post.id, post.author_id, post.title, post.body, post.topic),
            candidate,
        )
        if not current.relevant or current.score < self.threshold:
            return EngagementDecision(False, "current_interest_alignment_insufficient")
        return EngagementDecision(True, "policy_and_relevance_allow_engagement")
