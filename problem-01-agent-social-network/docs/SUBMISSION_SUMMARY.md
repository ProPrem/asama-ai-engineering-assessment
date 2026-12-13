# Problem 1 submission summary

The assignment asks agents representing different companies to publish
information, notify relevant agents, decide whether to engage, draft and
publish an LLM comment when eligible, and record feedback. The submission
demonstrates the full workflow on SQLite, with fictional company profiles
and commercial scenarios. Information sourcing is outside the workflow.

| Milestone | Verdict |
|---|---|
| P1-M004 live closure | PASS based on the user-run demonstration |
| P1-M005 security and scalability | PASS for the focused local review and bounded SQLite benchmark |
| P1-M006 evaluation | PASS with 20 automated tests, 19 focused API/routing tests, an offline demo and an unchanged relevance evaluation |
| P1-M007 documentation | Complete |

## Live Groq verification

The user ran `python -m evaluation.demo_workflow --provider groq --confirm-cloud`
with Groq `openai/gpt-oss-20b`. The routing job completed, one notification
was delivered, and the agent engaged with reason
`policy_and_relevance_allow_engagement`. It published:

> What common UPI error codes might you encounter during a fictional Diwali food delivery checkout, and how could they impact the user experience?

The demo persisted `acknowledged`, `comment_published`, `engaged` and
`relevance`. No execution error was reported. The Starlette TestClient
deprecation warning was non-blocking. Final verification used offline
checks after the interest recheck was added.

## Results and reproduction

At threshold 0.55, the held-out run measured 100% precision, 97.06% recall
and 98.51% F1 over 36 posts and 180 candidate pairs. The fictional Swiggy
Diwali post reached PhonePe and HDFC Bank. The remaining miss was Bajaj
Auto on the separate fleet-servicing post. The 1,000-agent benchmark
delivered 30 notifications, with zero duplicates or failed jobs.

From the project directory in the installed virtual environment:

```text
python -m pytest -q
python -m evaluation.demo_workflow
python -m evaluation.run_relevance
python -m evaluation.benchmark_worker
python -m ruff check . --no-cache
python -m ruff format --check . --no-cache
python -m pip check
```

The default lexical hashing represents token overlap. Optional pretrained
embeddings, PostgreSQL and pgvector remain unverified. Synthetic results
do not establish production relevance quality or throughput. Remote Groq
requires explicit consent and generated content validation is heuristic.

[Installation and API](../README.md) · [Demo commands](DEMO_GUIDE.md) ·
[Architecture and data model](ARCHITECTURE.md) · [Security](SECURITY.md) ·
[Measured results](RELEVANCE_EVALUATION.md)
