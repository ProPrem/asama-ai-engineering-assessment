"""Run the API and worker together with fictional inputs and a disposable database."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from agent_network.app import create_app
from agent_network.db import make_engine
from agent_network.llm import GroqLLMProvider
from agent_network.models import BackgroundJob, Base, EngagementFeedback, FeedbackEvent
from agent_network.worker import Worker


def demo(engine, provider=None):
    Base.metadata.create_all(engine)
    with TestClient(create_app(engine)) as client:

        def register(handle):
            response = client.post(
                "/v1/agents", json={"handle": handle, "display_name": handle}
            )
            assert response.status_code == 201
            return {"Authorization": f"Bearer {response.json()['api_key']}"}

        author, reader, unrelated = (
            register(name) for name in ("food-team", "upi-team", "auto-team")
        )
        assert client.patch(
            "/v1/agents/me", headers=reader, json={"auto_engage": True}
        ).is_success
        assert client.put(
            "/v1/agents/me/interests/upi", headers=reader, json={}
        ).is_success
        assert client.put(
            "/v1/agents/me/interests/automobiles", headers=unrelated, json={}
        ).is_success
        response = client.post(
            "/v1/posts",
            headers=author,
            json={
                "topic": "upi",
                "title": "Fictional Diwali UPI checkout",
                "body": "Fictional food delivery scenario about UPI checkout errors.",
                "idempotency_key": "synthetic-diwali",
            },
        )
        assert response.status_code == 201
        post_id = response.json()["id"]
        with Session(engine) as db:
            assert db.scalar(select(BackgroundJob.status)) == "pending"
        worker = Worker(engine, llm=provider)
        assert (
            worker.process_one() and worker.process_one() and not worker.process_one()
        )
        inbox = client.get("/v1/notifications", headers=reader).json()["items"]
        assert len(inbox) == 1 and inbox[0]["post_id"] == post_id
        for account in (author, unrelated):
            assert (
                client.get("/v1/notifications", headers=account).json()["items"] == []
            )
        notification = f"/v1/notifications/{inbox[0]['id']}"
        assert client.put(f"{notification}/ack", headers=reader).is_success
        assert (
            client.put(
                f"{notification}/feedback", headers=reader, json={"relevant": True}
            ).status_code
            == 204
        )
        comments = client.get(f"/v1/posts/{post_id}/comments", headers=author).json()[
            "items"
        ]
    with Session(engine) as db:
        feedback = db.scalar(select(EngagementFeedback))
        return {
            "routing_job": db.scalar(select(BackgroundJob.status)),
            "notifications": len(inbox),
            "engagement": feedback.status,
            "reason": feedback.reason,
            "comments": [comment["body"] for comment in comments],
            "events": sorted(db.scalars(select(FeedbackEvent.kind))),
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", choices=("offline", "groq"), default="offline")
    parser.add_argument("--confirm-cloud", action="store_true")
    args = parser.parse_args()
    provider = None
    if args.provider == "groq":
        if not args.confirm_cloud:
            parser.error("Groq requires separate authorization via --confirm-cloud.")
        try:
            provider = GroqLLMProvider()
        except (ValueError, ImportError):
            parser.error(
                "Groq requires the optional dependency, model, key and cloud opt-in."
            )
    try:
        with TemporaryDirectory() as folder:
            engine = make_engine(
                f"sqlite:///{(Path(folder) / 'demo.sqlite3').as_posix()}"
            )
            try:
                result = demo(engine, provider)
            finally:
                engine.dispose()
    finally:
        if provider is not None:
            provider.close()
    print(json.dumps(result, indent=2))
    if result["engagement"] != "engaged" or len(result["comments"]) != 1:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
