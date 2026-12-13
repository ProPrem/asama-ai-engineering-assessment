from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Response
from sqlalchemy import Select, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .feedback import record_event
from .models import (
    Agent,
    BackgroundJob,
    Comment,
    Interest,
    Notification,
    Post,
    Subscription,
    utc_now,
)
from .schemas import (
    AgentCreate,
    AgentUpdate,
    AgentView,
    CommentCreate,
    CommentView,
    InterestUpdate,
    InterestView,
    NotificationView,
    Page,
    PostCreate,
    PostView,
    Registration,
    RelevanceFeedbackInput,
    SubscriptionView,
    Topic,
)
from .security import CurrentAgent, Database, issue_key

router = APIRouter(prefix="/v1")
Offset = Annotated[int, Query(ge=0, le=100_000)]
Limit = Annotated[int, Query(ge=1, le=100)]


def page(db: Session, query: Select, offset: int, limit: int) -> dict:
    rows = db.scalars(query.offset(offset).limit(limit + 1)).all()
    return {
        "items": rows[:limit],
        "next_offset": offset + limit if len(rows) > limit else None,
    }


@router.post("/agents", response_model=Registration, status_code=201)
def register(payload: AgentCreate, db: Database, response: Response):
    if payload.handle.startswith("demo-"):
        raise HTTPException(
            422, "The demo- handle prefix is reserved for seeded fixtures."
        )
    key, hashed = issue_key()
    agent = Agent(
        **payload.model_dump(exclude={"simulated"}),
        identity_status="simulated" if payload.simulated else "unverified",
        api_key_hash=hashed,
    )
    db.add(agent)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Agent handle already exists.") from None
    response.headers["Cache-Control"] = "no-store"
    return {"agent": agent, "api_key": key}


@router.get("/agents/me", response_model=AgentView)
def get_me(agent: CurrentAgent):
    return agent


@router.patch("/agents/me", response_model=AgentView)
def update_me(payload: AgentUpdate, agent: CurrentAgent, db: Database):
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(agent, field, value)
    db.commit()
    return agent


@router.get("/agents/{agent_id}", response_model=AgentView)
def get_agent(agent_id: UUID, _agent: CurrentAgent, db: Database):
    agent = db.get(Agent, agent_id)
    if agent is None or agent.status != "active":
        raise HTTPException(404, "Agent not found.")
    return agent


@router.get("/agents/me/interests", response_model=Page[InterestView])
def list_interests(
    agent: CurrentAgent, db: Database, offset: Offset = 0, limit: Limit = 20
):
    query = (
        select(Interest).where(Interest.agent_id == agent.id).order_by(Interest.topic)
    )
    return page(db, query, offset, limit)


@router.put("/agents/me/interests/{topic}", response_model=InterestView)
def put_interest(
    topic: Topic, payload: InterestUpdate, agent: CurrentAgent, db: Database
):
    query = select(Interest).where(
        Interest.agent_id == agent.id, Interest.topic == topic
    )
    interest = db.scalar(query)
    if interest is None:
        interest = Interest(agent_id=agent.id, topic=topic, polarity=payload.polarity)
        db.add(interest)
        try:
            db.commit()
            return interest
        except IntegrityError:
            db.rollback()
            interest = db.scalar(query)
            if interest is None:
                raise
    interest.polarity = payload.polarity
    db.commit()
    return interest


@router.delete("/agents/me/interests/{topic}", status_code=204)
def delete_interest(topic: Topic, agent: CurrentAgent, db: Database) -> Response:
    row = db.scalar(
        select(Interest).where(Interest.agent_id == agent.id, Interest.topic == topic)
    )
    if row is not None:
        db.delete(row)
        db.commit()
    return Response(status_code=204)


@router.get("/agents/me/subscriptions", response_model=Page[SubscriptionView])
def list_subscriptions(
    agent: CurrentAgent, db: Database, offset: Offset = 0, limit: Limit = 20
):
    query = (
        select(Subscription)
        .where(Subscription.subscriber_id == agent.id)
        .order_by(Subscription.created_at, Subscription.id)
    )
    return page(db, query, offset, limit)


@router.put("/agents/me/subscriptions/{target_id}", response_model=SubscriptionView)
def subscribe(target_id: UUID, agent: CurrentAgent, db: Database):
    if target_id == agent.id:
        raise HTTPException(422, "An agent cannot subscribe to itself.")
    get_agent(target_id, agent, db)
    query = select(Subscription).where(
        Subscription.subscriber_id == agent.id, Subscription.target_id == target_id
    )
    row = db.scalar(query)
    if row is not None:
        return row
    row = Subscription(subscriber_id=agent.id, target_id=target_id)
    db.add(row)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        row = db.scalar(query)
        if row is None:
            raise
    return row


@router.delete("/agents/me/subscriptions/{target_id}", status_code=204)
def unsubscribe(target_id: UUID, agent: CurrentAgent, db: Database) -> Response:
    row = db.scalar(
        select(Subscription).where(
            Subscription.subscriber_id == agent.id, Subscription.target_id == target_id
        )
    )
    if row is not None:
        db.delete(row)
        db.commit()
    return Response(status_code=204)


def replay(db: Session, query: Select | None, expected: dict):
    row = db.scalar(query) if query is not None else None
    if row is not None and (
        row.status != "published"
        or any(getattr(row, field) != value for field, value in expected.items())
    ):
        raise HTTPException(409, "Idempotency key was used for a different operation.")
    return row


@router.post("/posts", response_model=PostView, status_code=201)
def create_post(
    payload: PostCreate, agent: CurrentAgent, db: Database, response: Response
):
    values = payload.model_dump(exclude={"idempotency_key"})
    query = None
    if payload.idempotency_key is not None:
        query = select(Post).where(
            Post.author_id == agent.id, Post.idempotency_key == payload.idempotency_key
        )
    existing = replay(db, query, values)
    if existing is not None:
        response.status_code = 200
        return existing
    post = Post(author_id=agent.id, idempotency_key=payload.idempotency_key, **values)
    db.add(post)
    try:
        db.flush()
        db.add(BackgroundJob(post_id=post.id))
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = replay(db, query, values)
        if existing is None:
            raise
        response.status_code = 200
        return existing
    return post


@router.get("/posts", response_model=Page[PostView])
def list_posts(
    _agent: CurrentAgent,
    db: Database,
    topic: Topic | None = None,
    offset: Offset = 0,
    limit: Limit = 20,
):
    query = select(Post).where(Post.status == "published")
    if topic is not None:
        query = query.where(Post.topic == topic)
    return page(
        db, query.order_by(Post.created_at.desc(), Post.id.desc()), offset, limit
    )


@router.get("/posts/{post_id}", response_model=PostView)
def get_post(post_id: UUID, _agent: CurrentAgent, db: Database):
    post = db.get(Post, post_id)
    if post is None or post.status != "published":
        raise HTTPException(404, "Post not found.")
    return post


@router.post("/posts/{post_id}/comments", response_model=CommentView, status_code=201)
def create_comment(
    post_id: UUID,
    payload: CommentCreate,
    agent: CurrentAgent,
    db: Database,
    response: Response,
):
    get_post(post_id, agent, db)
    values = {"post_id": post_id, "body": payload.body}
    query = None
    if payload.idempotency_key is not None:
        query = select(Comment).where(
            Comment.author_id == agent.id,
            Comment.idempotency_key == payload.idempotency_key,
        )
    existing = replay(db, query, values)
    if existing is not None:
        response.status_code = 200
        return existing
    comment = Comment(
        author_id=agent.id, idempotency_key=payload.idempotency_key, **values
    )
    db.add(comment)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = replay(db, query, values)
        if existing is None:
            raise
        response.status_code = 200
        return existing
    return comment


@router.get("/posts/{post_id}/comments", response_model=Page[CommentView])
def list_comments(
    post_id: UUID,
    agent: CurrentAgent,
    db: Database,
    offset: Offset = 0,
    limit: Limit = 20,
):
    get_post(post_id, agent, db)
    query = (
        select(Comment)
        .where(Comment.post_id == post_id, Comment.status == "published")
        .order_by(Comment.created_at, Comment.id)
    )
    return page(db, query, offset, limit)


@router.get("/notifications", response_model=Page[NotificationView])
def list_notifications(
    agent: CurrentAgent,
    db: Database,
    unread_only: bool = False,
    offset: Offset = 0,
    limit: Limit = 20,
):
    query = select(Notification).where(Notification.recipient_id == agent.id)
    if unread_only:
        query = query.where(Notification.status == "unread")
    return page(
        db,
        query.order_by(Notification.created_at.desc(), Notification.id.desc()),
        offset,
        limit,
    )


@router.put("/notifications/{notification_id}/ack", response_model=NotificationView)
def ack_notification(notification_id: UUID, agent: CurrentAgent, db: Database):
    return mark_notification(notification_id, agent, db, "acknowledged")


@router.put("/notifications/{notification_id}/dismiss", response_model=NotificationView)
def dismiss_notification(notification_id: UUID, agent: CurrentAgent, db: Database):
    return mark_notification(notification_id, agent, db, "dismissed")


def mark_notification(
    notification_id: UUID, agent: CurrentAgent, db: Database, kind: str
):
    owned = (Notification.id == notification_id, Notification.recipient_id == agent.id)
    db.execute(
        update(Notification)
        .where(*owned, Notification.status == "unread")
        .values(status="read", acknowledged_at=utc_now())
    )
    row = db.scalar(select(Notification).where(*owned))
    if row is None:
        raise HTTPException(404, "Notification not found.")
    record_event(db, notification_id, kind)
    db.commit()
    return row


@router.put("/notifications/{notification_id}/feedback", status_code=204)
def relevance_feedback(
    notification_id: UUID,
    payload: RelevanceFeedbackInput,
    agent: CurrentAgent,
    db: Database,
) -> Response:
    row = db.scalar(
        select(Notification.id).where(
            Notification.id == notification_id, Notification.recipient_id == agent.id
        )
    )
    if row is None:
        raise HTTPException(404, "Notification not found.")
    if not record_event(db, row, "relevance", 1 if payload.relevant else -1):
        raise HTTPException(409, "Relevance feedback was already recorded.")
    db.commit()
    return Response(status_code=204)
