# Decision log

- **Modular monolith.** A single FastAPI process and relational database
  satisfy the core flow. A separate local worker handles persisted routing
  and engagement jobs.
- **SQLite for development verification.** Windows had PostgreSQL 18 tools
  and a listener at port 5432. Unauthenticated access was rejected, and
  the installation's shared extension directory lacked the pgvector control
  file. Ubuntu WSL exposed Python 3.12.3 but no PostgreSQL CLI on its PATH.
  No system software was installed. Approximate free Windows disk was
  24 GiB; the Windows sample showed 929 MiB available RAM and WSL showed
  2,349 MiB available memory.
- **Agent credentials.** Each API key has 32 random bytes. A SHA-256 digest
  is stored and indexed. The high-entropy key is returned only at registration.
  Public registration yields simulated or unverified identities. There is
  no public verified-identity setter.
- **Offline by default.** The demo uses fictional agents, lexical routing and
  deterministic comments. An optional local pretrained model and optional
  remote Groq adapter keep deployment decisions independent of routing.
  Live Groq requires separate authorization.
- **Stable timestamps.** SQLite strips timezone offsets when values are read
  back. Response schemas normalize stored UTC timestamps so creation and
  replay give consistent results.
