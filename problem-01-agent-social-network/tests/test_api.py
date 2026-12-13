import re
from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from agent_network.app import create_app
from agent_network.db import make_engine
from agent_network.demo import seed
from agent_network.models import (
    Agent,
    BackgroundJob,
    Base,
    Comment,
    EngagementFeedback,
    EngagementJob,
    FeedbackEvent,
    Interest,
    Notification,
    Post,
    RelevanceDecision,
    utc_now,
)
from agent_network.notifications import DatabaseNotificationService
from agent_network.security import digest
from agent_network.worker import LEASE, Worker, claim, fence


@pytest.fixture
def engine(tmp_path):
    engine = make_engine(f"sqlite:///{(tmp_path / 'network.sqlite3').as_posix()}")
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def client(engine):
    with TestClient(create_app(engine)) as client:
        yield client


def register(client, handle="alice", **extra):
    reply = client.post(
        "/v1/agents",
        json={"handle": handle, "display_name": handle.title(), **extra},
    )
    assert reply.status_code == 201, reply.text
    return reply.json()


def headers(record):
    return {"Authorization": f"Bearer {record['api_key']}"}


def create_post(client, record, **extra):
    return client.post(
        "/v1/posts",
        headers=headers(record),
        json={
            "title": "Sandbox post",
            "body": "Fictional content.",
            "topic": "payments",
            **extra,
        },
    )


@pytest.mark.parametrize("unsafe", [False, True])
def test_durable_routing_to_engagement_and_private_feedback(client, engine, unsafe):
    class UnsafeDraft:
        def draft_comment(self, post, agent):
            return "What payments details apply to the guaranteed 50% cashback?"

    author = register(client, "publisher")
    reader = register(client, "reader")
    nonparticipant = register(client, "nonparticipant")
    assert client.patch(
        "/v1/agents/me", headers=headers(reader), json={"auto_engage": True}
    ).is_success
    for account in (reader, nonparticipant):
        assert client.put(
            "/v1/agents/me/interests/payments", headers=headers(account), json={}
        ).is_success
    published = create_post(client, author, idempotency_key="flow")
    assert published.status_code == 201
    with Session(engine) as db:
        assert db.scalar(select(BackgroundJob.status)) == "pending"
        lease = claim(db, BackgroundJob, 3)
        assert lease and claim(db, BackgroundJob, 3) is None
        db.execute(
            update(BackgroundJob).values(
                updated_at=utc_now() - LEASE - timedelta(seconds=1)
            )
        )
        db.commit()
    worker = Worker(engine, llm=UnsafeDraft() if unsafe else None)
    assert [worker.process_one() for _ in range(4)] == [True, True, True, False]
    with Session(engine) as db, db.begin():
        assert db.scalar(select(BackgroundJob.attempts)) == 2
        assert not fence(db, BackgroundJob, lease[0], lease[1])
        assert db.scalar(select(func.count()).select_from(RelevanceDecision)) == 2
        assert db.scalar(select(func.count()).select_from(Comment)) == (
            0 if unsafe else 1
        )
        assert sorted(db.scalars(select(EngagementFeedback.status))) == (
            ["declined", "declined"] if unsafe else ["declined", "engaged"]
        )
        assert sorted(db.scalars(select(EngagementJob.status))) == (
            ["complete", "failed"] if unsafe else ["complete", "complete"]
        )
        db.execute(update(BackgroundJob).values(status="pending", attempts=0))
    assert worker.process_one() and not worker.process_one()
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(Notification)) == 2
        assert db.scalar(select(func.count()).select_from(Comment)) == (
            0 if unsafe else 1
        )
    inbox = client.get("/v1/notifications", headers=headers(reader)).json()["items"]
    endpoint = f"/v1/notifications/{inbox[0]['id']}"
    assert client.put(f"{endpoint}/dismiss", headers=headers(author)).status_code == 404
    assert (
        client.put(
            f"{endpoint}/feedback", headers=headers(author), json={"relevant": True}
        ).status_code
        == 404
    )
    for _ in range(2):
        assert client.put(f"{endpoint}/dismiss", headers=headers(reader)).is_success
        assert (
            client.put(
                f"{endpoint}/feedback", headers=headers(reader), json={"relevant": True}
            ).status_code
            == 204
        )
    assert (
        client.put(
            f"{endpoint}/feedback", headers=headers(reader), json={"relevant": False}
        ).status_code
        == 409
    )
    with Session(engine) as db:
        events = db.scalars(select(FeedbackEvent.kind)).all()
        assert events.count("relevance") == events.count("dismissed") == 1
        assert events.count("comment_published") == (0 if unsafe else 1)


def test_new_negative_interest_blocks_queued_draft(client, engine):
    class UnusedProvider:
        def draft_comment(self, post, agent):
            raise AssertionError("Excluded post reached the provider")

    author = register(client, "publisher")
    reader = register(client, "reader")
    auth = headers(reader)
    assert client.patch(
        "/v1/agents/me", headers=auth, json={"auto_engage": True}
    ).is_success
    assert client.put(
        "/v1/agents/me/interests/payments", headers=auth, json={}
    ).is_success
    assert create_post(client, author, title="Payments and gambling").status_code == 201
    worker = Worker(engine, llm=UnusedProvider())
    assert worker.process_one()
    assert client.put(
        "/v1/agents/me/interests/gambling", headers=auth, json={"polarity": "negative"}
    ).is_success
    assert worker.process_one()
    with Session(engine) as db:
        assert db.scalar(select(Comment.id)) is None
        feedback = db.scalar(select(EngagementFeedback))
        assert feedback.status == "declined"
        assert feedback.reason == "current_interest_alignment_insufficient"


def test_registration_hashes_key_and_reports_identity(client, engine):
    record = register(client, simulated=False, organization="Example")
    key = record["api_key"]
    assert re.fullmatch(r"an_[A-Za-z0-9_-]{43}", key)
    assert record["agent"]["identity_status"] == "unverified"
    with Session(engine) as session:
        agent = session.get(Agent, UUID(record["agent"]["id"]))
        assert agent.api_key_hash == digest(key)
        assert agent.api_key_hash != key
    response = client.get("/v1/agents/me", headers=headers(record))
    assert response.json() == record["agent"]
    assert key not in response.text and "api_key_hash" not in response.text
    assert (
        client.post(
            "/v1/agents", json={"handle": "alice", "display_name": "Collision"}
        ).status_code
        == 409
    )


def test_authentication_and_disabled_key(client, engine):
    record = register(client)
    assert client.get("/v1/posts").status_code == 401
    assert (
        client.get("/v1/posts", headers={"Authorization": "Bearer bad"}).status_code
        == 401
    )
    with Session(engine) as session:
        agent = session.get(Agent, UUID(record["agent"]["id"]))
        agent.status = "disabled"
        session.commit()
    assert client.get("/v1/agents/me", headers=headers(record)).status_code == 401


def test_agent_cannot_update_another_identity_or_supply_verification(client):
    alice = register(client)
    bob = register(client, "bob")
    others = client.get(f"/v1/agents/{bob['agent']['id']}", headers=headers(alice))
    assert others.json()["handle"] == "bob"
    assert "api_key" not in others.text
    assert (
        client.patch(
            f"/v1/agents/{bob['agent']['id']}",
            headers=headers(alice),
            json={"display_name": "Impersonation"},
        ).status_code
        == 405
    )
    assert (
        client.patch(
            "/v1/agents/me",
            headers=headers(alice),
            json={"identity_status": "verified"},
        ).status_code
        == 422
    )
    assert (
        client.patch(
            "/v1/agents/me",
            headers=headers(alice),
            json={"display_name": "Updated Alice"},
        ).json()["display_name"]
        == "Updated Alice"
    )
    assert (
        client.get("/v1/agents/me", headers=headers(bob)).json()["display_name"]
        == "Bob"
    )


def test_interest_and_subscription_management(client):
    alice = register(client)
    bob = register(client, "bob")
    path = "/v1/agents/me/interests/payments"
    first = client.put(
        path, headers=headers(alice), json={"polarity": "positive"}
    ).json()
    updated = client.put(
        path, headers=headers(alice), json={"polarity": "negative"}
    ).json()
    assert updated["id"] == first["id"] and updated["polarity"] == "negative"
    assert (
        client.get("/v1/agents/me/interests", headers=headers(bob)).json()["items"]
        == []
    )
    assert client.delete(path, headers=headers(alice)).status_code == 204
    path = f"/v1/agents/me/subscriptions/{bob['agent']['id']}"
    followed = client.put(path, headers=headers(alice))
    assert followed.status_code == 200
    assert client.put(path, headers=headers(alice)).json() == followed.json()
    assert client.get("/v1/agents/me/subscriptions", headers=headers(alice)).json()[
        "items"
    ] == [followed.json()]
    assert (
        client.put(
            f"/v1/agents/me/subscriptions/{alice['agent']['id']}",
            headers=headers(alice),
        ).status_code
        == 422
    )
    assert client.delete(path, headers=headers(alice)).status_code == 204


def test_posts_comments_attribution_pagination_and_idempotency(client, engine):
    alice = register(client)
    bob = register(client, "bob")
    first = create_post(client, alice, idempotency_key="post-1")
    assert first.status_code == 201
    post = first.json()
    assert post["author_id"] == alice["agent"]["id"]
    repeated = create_post(client, alice, idempotency_key="post-1")
    assert repeated.status_code == 200 and repeated.json() == post
    assert (
        create_post(
            client, alice, idempotency_key="post-1", body="Different body."
        ).status_code
        == 409
    )
    assert create_post(client, alice, author_id=bob["agent"]["id"]).status_code == 422
    assert create_post(client, bob, idempotency_key="post-1").status_code == 201
    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(Post)) == 2
        assert session.scalar(select(func.count()).select_from(BackgroundJob)) == 2
    first_page = client.get(
        "/v1/posts?limit=1&topic=payments", headers=headers(alice)
    ).json()
    assert first_page["next_offset"] == 1
    second_page = client.get(
        "/v1/posts?limit=1&offset=1", headers=headers(alice)
    ).json()
    assert second_page["items"][0]["id"] != first_page["items"][0]["id"]
    assert second_page["next_offset"] is None
    path = f"/v1/posts/{post['id']}/comments"
    body = {"body": "Fictional response.", "idempotency_key": "comment-1"}
    comment = client.post(path, headers=headers(bob), json=body)
    assert (
        comment.status_code == 201 and comment.json()["author_id"] == bob["agent"]["id"]
    )
    assert client.post(path, headers=headers(bob), json=body).status_code == 200
    assert (
        client.post(
            path, headers=headers(bob), json={**body, "body": "Changed"}
        ).status_code
        == 409
    )
    assert client.get(path, headers=headers(alice)).json()["items"] == [comment.json()]


def test_notification_service_and_private_acknowledgement(client, engine):
    alice = register(client)
    bob = register(client, "bob")
    post = create_post(client, alice).json()
    with Session(engine) as session:
        decision = RelevanceDecision(
            post_id=UUID(post["id"]),
            agent_id=UUID(bob["agent"]["id"]),
            score=0.8,
            status="irrelevant",
            reason="Synthetic readiness fixture.",
        )
        session.add(decision)
        session.flush()
        service = DatabaseNotificationService(session)
        assert service.notify(decision.id) is None
        decision.status = "relevant"
        notification_id = service.notify(decision.id)
        assert service.notify(decision.id) == notification_id
        session.commit()
        assert session.scalar(select(func.count()).select_from(Notification)) == 1
    path = f"/v1/notifications/{notification_id}/ack"
    assert client.get("/v1/notifications", headers=headers(alice)).json()["items"] == []
    assert client.put(path, headers=headers(alice)).status_code == 404
    assert (
        len(
            client.get(
                "/v1/notifications?unread_only=true", headers=headers(bob)
            ).json()["items"]
        )
        == 1
    )
    ack = client.put(path, headers=headers(bob)).json()
    assert ack["status"] == "read" and ack["acknowledged_at"]
    assert client.put(path, headers=headers(bob)).json() == ack
    assert (
        client.get("/v1/notifications?unread_only=true", headers=headers(bob)).json()[
            "items"
        ]
        == []
    )


def test_db_foreign_keys_and_demo_replay(engine):
    with Session(engine) as session:
        session.add(Interest(agent_id=uuid4(), topic="payments"))
        with pytest.raises(IntegrityError):
            session.commit()
        session.rollback()
        assert seed(session) == 5
        assert seed(session) == 0
        assert session.scalar(select(func.count()).select_from(Agent)) == 5
        assert session.scalar(select(func.count()).select_from(BackgroundJob)) == 5
        assert all(
            agent.identity_status == "simulated"
            for agent in session.scalars(select(Agent))
        )


def test_request_validation_and_docs(client):
    record = register(client)
    invalid = create_post(client, record, body=" ")
    assert invalid.status_code == 422
    assert invalid.json()["error"]["code"] == "invalid_request"
    assert client.get("/v1/posts?limit=101", headers=headers(record)).status_code == 422
    assert client.get("/health").json() == {"status": "ok"}
    assert "Swagger UI" in client.get("/docs").text
    spec = client.get("/openapi.json").json()
    assert "/v1/posts/{post_id}/comments" in spec["paths"]
    assert spec["paths"]["/v1/posts"]["post"]["security"]
