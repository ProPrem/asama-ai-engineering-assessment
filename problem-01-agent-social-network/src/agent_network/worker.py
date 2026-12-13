"""Local worker for durable post routing and optional agent engagement."""

import argparse
import json
from datetime import timedelta
from time import sleep
from uuid import UUID, uuid4

from sqlalchemy import Engine, and_, or_, select, update
from sqlalchemy.exc import OperationalError, SQLAlchemyError
from sqlalchemy.orm import Session

from .db import make_engine
from .engagement import PolicyEngagementService
from .feedback import record_event, topic_adjustments
from .llm import GroqLLMProvider, OfflineLLMProvider, validate_draft
from .models import (
    Agent,
    BackgroundJob,
    Comment,
    EngagementFeedback,
    EngagementJob,
    Interest,
    Notification,
    Post,
    RelevanceDecision,
    Subscription,
    utc_now,
)
from .notifications import DatabaseNotificationService
from .ports import PostContent, RoutingCandidate
from .routing import HybridRouter, LocalMiniLMProvider, RoutingConfig

LEASE = timedelta(minutes=2)


def claim(db: Session, model, max_attempts: int) -> tuple[UUID, str, int] | None:
    now = utc_now()
    stale = and_(model.status == "running", model.updated_at <= now - LEASE)
    db.execute(
        update(model)
        .where(stale, model.attempts >= max_attempts)
        .values(
            status="failed",
            lease_token=None,
            error_code="lease_exhausted",
            updated_at=now,
        )
    )
    eligible = or_(and_(model.status == "pending", model.available_at <= now), stale)
    next_id = (
        select(model.id)
        .where(eligible, model.attempts < max_attempts)
        .order_by(model.available_at, model.id)
        .limit(1)
        .scalar_subquery()
    )
    token = uuid4().hex
    row = db.execute(
        update(model)
        .where(model.id == next_id, eligible, model.attempts < max_attempts)
        .values(
            status="running",
            lease_token=token,
            updated_at=now,
            attempts=model.attempts + 1,
            error_code=None,
        )
        .returning(model.id, model.attempts)
    ).one_or_none()
    db.commit()
    return (row.id, token, row.attempts) if row is not None else None


def fence(db: Session, model, job_id: UUID, token: str) -> bool:
    return (
        db.execute(
            update(model)
            .where(
                model.id == job_id,
                model.status == "running",
                model.lease_token == token,
            )
            .values(updated_at=utc_now())
        ).rowcount
        == 1
    )


def interests_for(rows) -> dict[UUID, tuple[list[str], list[str]]]:
    output: dict[UUID, tuple[list[str], list[str]]] = {}
    for agent_id, topic, polarity in rows:
        positive, negative = output.setdefault(agent_id, ([], []))
        (positive if polarity == "positive" else negative).append(topic)
    return output


def content(post: Post) -> PostContent:
    return PostContent(post.id, post.author_id, post.title, post.body, post.topic)


def route_post(db: Session, job: BackgroundJob, router: HybridRouter) -> None:
    source = db.get(Post, job.post_id)
    if source is None or source.status != "published":
        return
    if (
        db.scalar(
            select(RelevanceDecision.id)
            .where(RelevanceDecision.post_id == source.id)
            .limit(1)
        )
        is not None
    ):
        return
    profiles = interests_for(
        db.execute(
            select(Interest.agent_id, Interest.topic, Interest.polarity)
            .join(Agent)
            .where(Agent.status == "active")
        )
    )
    subscribers = set(
        db.scalars(
            select(Subscription.subscriber_id).where(
                Subscription.target_id == source.author_id
            )
        )
    )
    adjustments = topic_adjustments(db, source.topic)
    candidates = []
    for agent_id in db.scalars(
        select(Agent.id).where(Agent.status == "active", Agent.id != source.author_id)
    ):
        positive, negative = profiles.get(agent_id, ([], []))
        if positive or agent_id in subscribers:
            candidates.append(
                RoutingCandidate(
                    agent_id,
                    tuple(positive),
                    tuple(negative),
                    agent_id in subscribers,
                    adjustments.get(agent_id, 0.0),
                )
            )
    notifier = DatabaseNotificationService(db)
    for item in router.rank(content(source), candidates):
        decision = RelevanceDecision(
            post_id=source.id,
            agent_id=item.agent_id,
            score=item.score,
            status="relevant" if item.relevant else "irrelevant",
            reason=item.reason,
            components=item.components,
            config_version=item.config_version,
        )
        db.add(decision)
        if item.relevant:
            db.flush()
            notification_id = notifier.notify(decision.id)
            if notification_id is not None:
                db.add(EngagementJob(notification_id=notification_id))


class Worker:
    def __init__(self, engine: Engine, router=None, llm=None) -> None:
        self.engine = engine
        self.router = router or HybridRouter()
        self.llm = llm or OfflineLLMProvider()
        self.prefer_engagement = False

    def process_one(self) -> bool:
        models = (
            (EngagementJob, BackgroundJob)
            if self.prefer_engagement
            else (BackgroundJob, EngagementJob)
        )
        for model in models:
            attempts_limit = 3 if model is BackgroundJob else 1
            try:
                with Session(self.engine) as db:
                    job = claim(db, model, attempts_limit)
            except OperationalError:
                return False
            if job is None:
                continue
            self.prefer_engagement = model is BackgroundJob
            self._process(model, job, attempts_limit)
            return True
        return False

    def _process(self, model, job, attempts_limit) -> None:
        job_id, token, attempts = job
        try:
            if model is EngagementJob:
                self._engage(job_id, token)
            else:
                with Session(self.engine) as db, db.begin():
                    if fence(db, model, job_id, token):
                        row = db.get(model, job_id)
                        route_post(db, row, self.router)
                        row.status, row.lease_token = "complete", None
        except (SQLAlchemyError, ValueError, RuntimeError) as error:
            retry = isinstance(error, OperationalError) and attempts < attempts_limit
            try:
                with Session(self.engine) as db, db.begin():
                    if fence(db, model, job_id, token):
                        row = db.get(model, job_id)
                        row.status = "pending" if retry else "failed"
                        row.error_code = (
                            "transient_database" if retry else "processing_failed"
                        )
                        row.lease_token = None
                        row.available_at = utc_now() + timedelta(seconds=2**attempts)
            except OperationalError:
                print(
                    json.dumps(
                        {"event": "job_lease_recovery_required", "job_id": str(job_id)}
                    )
                )

    def _engage(self, job_id: UUID, token: str) -> None:
        draft = None
        failure = None
        with Session(self.engine) as db:
            job = db.get(EngagementJob, job_id)
            if job is None or job.lease_token != token:
                return
            notification_id = job.notification_id
            choice = PolicyEngagementService(db, self.router).decide(notification_id)
            if choice.engage:
                notification = db.get(Notification, notification_id)
                post = content(db.get(Post, notification.post_id))
                positive, negative = interests_for(
                    db.execute(
                        select(
                            Interest.agent_id, Interest.topic, Interest.polarity
                        ).where(Interest.agent_id == notification.recipient_id)
                    )
                ).get(notification.recipient_id, ([], []))
                candidate = RoutingCandidate(
                    notification.recipient_id, tuple(positive), tuple(negative), False
                )
        if choice.engage:
            try:
                draft = validate_draft(self.llm.draft_comment(post, candidate), post)
            except (ValueError, RuntimeError):
                failure = "draft_rejected_or_unavailable"

        with Session(self.engine) as db, db.begin():
            if not fence(db, EngagementJob, job_id, token):
                return
            job = db.get(EngagementJob, job_id)
            notification = db.get(Notification, notification_id)
            if draft is not None:
                choice = PolicyEngagementService(db, self.router).decide(
                    notification_id
                )
            if draft is not None and choice.engage:
                db.add(
                    Comment(
                        post_id=notification.post_id,
                        author_id=notification.recipient_id,
                        body=draft,
                        idempotency_key=f"auto:{notification_id.hex}",
                    )
                )
                status, reason = "engaged", choice.reason
                record_event(db, notification_id, "comment_published")
            else:
                status, reason = "declined", failure or choice.reason
            db.add(
                EngagementFeedback(
                    notification_id=notification_id, status=status, reason=reason
                )
            )
            record_event(db, notification_id, status)
            job.status = "failed" if failure else "complete"
            job.error_code, job.lease_token = failure, None


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--drain", action="store_true", help="Exit when no jobs are ready."
    )
    parser.add_argument("--max-jobs", type=int, default=1000)
    parser.add_argument("--threshold", type=float, default=RoutingConfig().threshold)
    parser.add_argument("--max-recipients", type=int, default=5)
    parser.add_argument(
        "--weights",
        nargs=4,
        type=float,
        metavar=("SEM", "LEX", "INT", "SUB"),
        default=(0.45, 0.20, 0.25, 0.10),
    )
    parser.add_argument("--model-directory")
    parser.add_argument("--provider", choices=("offline", "groq"), default="offline")
    parser.add_argument("--confirm-cloud", action="store_true")
    args = parser.parse_args()
    if args.max_jobs < 1:
        parser.error("--max-jobs must be positive.")
    if args.provider == "groq" and not args.confirm_cloud:
        parser.error("Groq requires explicit authorization via --confirm-cloud.")
    try:
        config = RoutingConfig(
            *args.weights,
            threshold=args.threshold,
            max_recipients=args.max_recipients,
            version=(
                f"hybrid-v1-{','.join(map(str, args.weights))}"
                f"-{args.threshold}-{args.max_recipients}"
            ),
        )
        embedding = (
            LocalMiniLMProvider(args.model_directory) if args.model_directory else None
        )
        llm = GroqLLMProvider() if args.provider == "groq" else OfflineLLMProvider()
    except (ValueError, OSError, ImportError, RuntimeError):
        parser.error(
            "Invalid settings, missing optional dependency, or unavailable local model."
        )
    engine = make_engine()
    worker = Worker(engine, HybridRouter(embedding, config), llm)
    count = 0
    try:
        while count < args.max_jobs:
            if worker.process_one():
                count += 1
            elif args.drain:
                break
            else:
                sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        engine.dispose()
        if isinstance(llm, GroqLLMProvider):
            llm.close()
    print(
        json.dumps(
            {
                "jobs_processed": count,
                "embedding": worker.router.mode,
                "provider": args.provider,
            }
        )
    )


if __name__ == "__main__":
    main()
