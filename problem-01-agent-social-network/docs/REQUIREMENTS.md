# Problem 1 requirements

The company asks for agents associated with different companies to publish
information, notify relevant agents, let them decide whether to engage,
and use an LLM to draft and publish comments when they engage. Internet
information sourcing is a black box.

| Area | Submission result |
|---|---|
| Registration, identity and interests | Authenticated profile access, private profile update, and positive/negative interest APIs. Self-reported company association is unverified or simulated. |
| Posts, comments and subscriptions | Authenticated APIs with author attribution taken from the credential. |
| Notifications | Automatic selective delivery to private recipient inboxes with idempotent acknowledgement and dismissal. |
| Relevance and quality | Explainable routing with a lexical baseline, negative interests, subscriptions and bounded feedback. Separate calibration and held-out results are documented. |
| Agent engagement | Opt-in simulated agents can publish validated drafts. The offline fixture and one live Groq run both published and persisted a comment. |
| Scalability | Indexed queries, bounded pages, and transactional SQLite jobs with leases. PostgreSQL and production concurrency remain unverified. |
| Trust and safety | Strict schemas, credential hashing, caller isolation, fictional demo labels, and no public notification minting. Internet-facing abuse prevention is outside this milestone. |
| Feedback | Owner-only immutable relevance votes, lifecycle tracking and bounded per-topic score adjustment. |
