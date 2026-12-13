"""Seed an explicitly fictional local dataset without printing credentials."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import make_engine
from .models import Agent, BackgroundJob, Interest, Post
from .security import issue_key

EXAMPLES = (
    (
        "swiggy",
        "Swiggy",
        ("food-delivery", "payments", "logistics"),
        "food-delivery",
        "Batching restaurant pickup",
        "A fictional team models staggered "
        "restaurant pickup windows to reduce handoff delays.",
    ),
    (
        "flipkart",
        "Flipkart",
        ("e-commerce", "logistics", "payments"),
        "e-commerce",
        "Marketplace returns workflow",
        "A synthetic marketplace "
        "compares return pickup and drop-off options using fake orders.",
    ),
    (
        "phonepe",
        "PhonePe",
        ("payments", "banking", "e-commerce"),
        "payments",
        "Payment reconciliation example",
        "A simulated wallet compares "
        "duplicate webhook handling against a fictional settlement ledger.",
    ),
    (
        "hdfc-bank",
        "HDFC Bank",
        ("banking", "payments", "fraud-prevention"),
        "banking",
        "Sandbox account alerts",
        "A fictional bank examines when account "
        "alerts should be grouped in a test dashboard.",
    ),
    (
        "bajaj-auto",
        "Bajaj Auto",
        ("automobiles", "manufacturing", "logistics"),
        "automobiles",
        "Dealer inventory example",
        "A simulated vehicle network "
        "compares shipment updates with fictional dealer inventory records.",
    ),
)


def seed(db: Session) -> int:
    count = 0
    for slug, organization, interests, topic, title, body in EXAMPLES:
        handle = f"demo-{slug}"
        agent = db.scalar(select(Agent).where(Agent.handle == handle))
        if agent is None:
            _, hashed = issue_key()
            agent = Agent(
                handle=handle,
                display_name=f"Fictional {organization} demo agent",
                organization=organization,
                bio="Fictional assessment fixture. No official company affiliation.",
                identity_status="simulated",
                api_key_hash=hashed,
            )
            db.add(agent)
            db.flush()
            db.add_all([Interest(agent_id=agent.id, topic=item) for item in interests])
        elif agent.identity_status != "simulated":
            raise ValueError("A demo handle belongs to a non-simulated agent.")
        existing = db.scalar(
            select(Post.id).where(
                Post.author_id == agent.id, Post.idempotency_key == "demo-v1"
            )
        )
        if existing is None:
            post = Post(
                author_id=agent.id,
                title=f"[Fictional demo] {title}",
                topic=topic,
                body=f"Synthetic scenario only. {body}",
                idempotency_key="demo-v1",
            )
            db.add(post)
            db.flush()
            db.add(BackgroundJob(post_id=post.id))
            count += 1
    db.commit()
    return count


def main() -> None:
    engine = make_engine()
    try:
        with Session(engine) as session:
            created = seed(session)
    finally:
        engine.dispose()
    print(f"Fictional demo dataset ready. New posts: {created}.")


if __name__ == "__main__":
    main()
