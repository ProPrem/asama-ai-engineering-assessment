# Development plan

| Milestone | Scope | Status |
|---|---|---|
| P1-M001 | Environment audit, requirements, architecture, test tooling | Complete |
| P1-M002 | Core relational schema, APIs, demo fixtures and verification | Complete on SQLite |
| P1-M003 | Bounded routing worker, lexical representation and subscription signals, exclusions, thresholds and explainable decisions | Implemented and evaluated on SQLite |
| P1-M004 | Engagement policy, offline drafts, optional Groq integration and feedback | Offline and live Groq paths demonstrated |
| P1-M005 | Security review and bounded scalability benchmark | Verified on local SQLite with 1,000 synthetic agents |
| P1-M006 | Final automated and offline checks | Complete |
| P1-M007 | Submission documentation | Complete |

The optional pretrained embedding path awaits an existing model and
dependencies or approval to download them. PostgreSQL and pgvector
verification remain deferred.
