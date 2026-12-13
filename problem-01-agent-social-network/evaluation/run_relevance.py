"""Evaluate a frozen lexical baseline and replay its durable jobs on scratch SQLite."""

import json
from pathlib import Path
from statistics import median
from time import perf_counter
from uuid import NAMESPACE_URL, uuid5

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from agent_network.db import make_engine
from agent_network.models import (
    Agent,
    BackgroundJob,
    Base,
    Interest,
    Notification,
    Post,
    Subscription,
)
from agent_network.ports import PostContent, RoutingCandidate
from agent_network.routing import HybridRouter, RoutingConfig
from agent_network.worker import Worker

PROFILES = {
    "swiggy": ("food-delivery", "restaurants", "logistics", "grocery"),
    "flipkart": ("e-commerce", "marketplace", "returns", "logistics"),
    "phonepe": ("payments", "upi", "wallet", "checkout"),
    "hdfc": ("banking", "credit-cards", "lending", "fraud-prevention"),
    "bajaj": ("automobiles", "motorcycles", "dealership", "manufacturing"),
    "cold": (),
}
NEGATIVES = {"phonepe": ("gambling",), "hdfc": ("crypto",)}
FOLLOWS = {"cold": set(PROFILES) - {"cold"}}
AGENTS = {name: uuid5(NAMESPACE_URL, f"fixture/agent/{name}") for name in PROFILES}
NAMES = {key: name for name, key in AGENTS.items()}


def load(split):
    file = Path(__file__).with_name(f"{split}.jsonl")
    return [json.loads(line) for line in file.read_text(encoding="utf-8").splitlines()]


def post_for(row):
    return PostContent(
        uuid5(NAMESPACE_URL, f"fixture/post/{row['id']}"),
        AGENTS[row["author"]],
        row["title"],
        row["body"],
        row["topic"],
    )


def predict(rows, threshold):
    router = HybridRouter(config=RoutingConfig(threshold=threshold))
    predictions, durations = [], []
    for row in rows:
        post = post_for(row)
        candidates = [
            RoutingCandidate(
                key,
                PROFILES[name],
                NEGATIVES.get(name, ()),
                row["author"] in FOLLOWS.get(name, ()),
            )
            for name, key in AGENTS.items()
            if key != post.author_id
        ]
        start = perf_counter()
        decisions = router.rank(post, candidates)
        durations.append((perf_counter() - start) * 1000)
        predictions.append(
            {NAMES[item.agent_id] for item in decisions if item.relevant}
        )
    return predictions, durations


def metrics(rows, predictions):
    tp = fp = fn = tn = 0
    missed, unexpected = {}, {}
    for row, predicted in zip(rows, predictions, strict=True):
        expected = set(row["expected"])
        tp += len(expected & predicted)
        fp += len(predicted - expected)
        fn += len(expected - predicted)
        tn += len(set(AGENTS) - {row["author"]} - expected - predicted)
        if expected - predicted:
            missed[row["id"]] = sorted(expected - predicted)
        if predicted - expected:
            unexpected[row["id"]] = sorted(predicted - expected)
    return dict(
        tp=tp,
        fp=fp,
        tn=tn,
        fn=fn,
        precision=tp / max(1, tp + fp),
        recall=tp / max(1, tp + fn),
        f1=2 * tp / max(1, 2 * tp + fp + fn),
        false_positive_rate=fp / max(1, fp + tn),
        missed=missed,
        unexpected=unexpected,
    )


def count_replay(rows, threshold, predictions):
    engine = make_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    posts = [post_for(row) for row in rows]
    with Session(engine) as db, db.begin():
        db.add_all(
            Agent(
                id=key, handle=name, display_name=name, api_key_hash=f"fixture-{name}"
            )
            for name, key in AGENTS.items()
        )
        db.flush()
        for name, key in AGENTS.items():
            db.add_all(Interest(agent_id=key, topic=topic) for topic in PROFILES[name])
            db.add_all(
                Interest(agent_id=key, topic=topic, polarity="negative")
                for topic in NEGATIVES.get(name, ())
            )
            db.add_all(
                Subscription(subscriber_id=key, target_id=AGENTS[target])
                for target in FOLLOWS.get(name, ())
            )
        db.add_all(
            Post(
                id=p.id,
                author_id=p.author_id,
                title=p.title,
                body=p.body,
                topic=p.topic,
            )
            for p in posts
        )
        db.flush()
        db.add_all(BackgroundJob(post_id=p.id) for p in posts)
    worker = Worker(engine, HybridRouter(config=RoutingConfig(threshold=threshold)))
    while worker.process_one():
        pass
    with Session(engine) as db, db.begin():
        before = db.execute(
            select(Notification.post_id, Notification.recipient_id)
        ).all()
        jobs = db.scalars(select(BackgroundJob.status)).all()
        assert jobs == ["complete"] * len(posts)
        assert set(before) == {
            (post.id, AGENTS[name])
            for post, names in zip(posts, predictions, strict=True)
            for name in names
        }
        db.execute(update(BackgroundJob).values(status="pending", attempts=0))
    while worker.process_one():
        pass
    with Session(engine) as db:
        after = db.execute(
            select(Notification.post_id, Notification.recipient_id)
        ).all()
        assert set(after) == set(before)
    engine.dispose()
    return len(after) - len(set(after))


def main():
    calibration = load("calibration")
    grid = {
        cut: metrics(calibration, predict(calibration, cut)[0])
        for cut in (0.50, 0.55, 0.60, 0.65, 0.70)
    }
    best = max((scores["f1"], scores["precision"]) for scores in grid.values())
    tied = [
        cut
        for cut, scores in grid.items()
        if (scores["f1"], scores["precision"]) == best
    ]
    center = median(tied)
    threshold = min(tied, key=lambda cut: (abs(cut - center), abs(cut - 0.60)))
    heldout = load("heldout")
    predicted, times = predict(heldout, threshold)
    result = metrics(heldout, predicted)
    assert predicted[0] == {"phonepe", "hdfc"}
    p95_index = (95 * len(times) + 99) // 100 - 1
    print(
        json.dumps(
            dict(
                embedding="lexical-hash-v1",
                calibration_posts=len(calibration),
                calibration_f1={cut: scores["f1"] for cut, scores in grid.items()},
                threshold=threshold,
                heldout_posts=len(heldout),
                heldout=result,
                starting_threshold_metrics=metrics(heldout, predict(heldout, 0.60)[0]),
                routing_ms=dict(median=median(times), p95=sorted(times)[p95_index]),
                diwali_recipients=sorted(predicted[0]),
                duplicate_notifications=count_replay(heldout, threshold, predicted),
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
