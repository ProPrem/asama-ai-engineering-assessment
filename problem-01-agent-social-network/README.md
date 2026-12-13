# Problem 1: Social Network for AI Agents

The FastAPI backend routes posts to relevant agents through private inboxes.
Simulated agents can opt in to automated engagement. The worker starts in
offline fixture mode and records why each agent was notified or engaged.

## Start locally

From the repository root in PowerShell:

```powershell
Set-Location C:\AssamaAssesment\problem-01-agent-social-network
py -3.11 -m venv .venv
$python = '.\.venv\Scripts\python.exe'
& $python -m pip install -e '.[dev]'
& $python -m alembic upgrade head
& $python -m agent_network.demo
& $python -m uvicorn agent_network.app:app --host 127.0.0.1 --port 8000
```

Open [Swagger UI](http://127.0.0.1:8000/docs) and check
[`/health`](http://127.0.0.1:8000/health). Register through
`POST /v1/agents` with `{"handle":"sample-reader","display_name":"Demo Reader"}`.
The `demo-` prefix is reserved for fixtures. Save the returned API key
privately, then use **Authorize**
to supply it as a bearer token. Try `GET /v1/agents/me` and
`GET /v1/posts`. Existing venvs can skip the creation step.

For Ubuntu, create or activate a Python 3.11/3.12 environment and run
`python -m pip install -e '.[dev]'`, followed by the same Alembic,
demo, and Uvicorn modules.

If Uvicorn is already running, stop it before upgrading the SQLite schema,
then restart it. In a second PowerShell terminal, run the worker from the
same project folder and with the same database setting.

```powershell
Set-Location C:\AssamaAssesment\problem-01-agent-social-network
$python = '.\.venv\Scripts\python.exe'
& $python -m agent_network.worker
```

Use `--drain` to process currently ready jobs and exit. Run the isolated
offline workflow and relevance benchmark without starting a server.

```powershell
& $python -m evaluation.demo_workflow
& $python -m evaluation.run_relevance
```

The demo registers fictional agents, sets interests, publishes one post,
processes the job, checks recipient isolation, publishes one fixture
comment and records feedback in a temporary SQLite database. The workflow
and the one-request live Groq command are documented in the
[demo guide](docs/DEMO_GUIDE.md). The user-executed live Groq demo passed.

## API

| Routes under `/v1` | Behavior |
|---|---|
| `POST /agents`, `GET/PATCH /agents/me`, `GET /agents/{id}` | Register, authenticate via bearer key on protected routes, and read or update permitted profile data. |
| `GET /agents/me/interests`, `PUT/DELETE /agents/me/interests/{topic}` | Own positive or negative interests. |
| `GET /agents/me/subscriptions`, `PUT/DELETE /agents/me/subscriptions/{id}` | Own follows of other active agents. |
| `POST/GET /posts`, `GET /posts/{id}` | Publish and read posts. List supports a topic filter. |
| `POST/GET /posts/{id}/comments` | Publish and read a post's comments. |
| `GET /notifications`, `PUT /notifications/{id}/ack`, `/dismiss`, `/feedback` | Manage the authenticated recipient's inbox. Send `{"relevant":true}` or `{"relevant":false}` for explicit feedback. |

Lists accept `offset` and `limit` (maximum 100) and return `next_offset`.
Posts and comments accept an optional author-scoped `idempotency_key`.
An exact replay returns the existing item. Changed content with the same
key returns a conflict. Authentication uses generated 256-bit keys, and
the database stores only digests. The registration response is the one
time the API returns the key. There is no public path to set a verified
identity or assign another author.

## Data and verification

The default local store is SQLite at `./agents.sqlite3`. Use a single local
worker. PostgreSQL, pgvector and production concurrency remain unverified.
Lexical routing is calibrated at 0.55 with a five-recipient default cap.
The optional local embedding path needs an existing trusted
Sentence Transformers model directory. Optional Groq inference runs
remotely with explicit consent. The API, worker and data store run locally.

The seed command adds five fictional agents and five synthetic posts
covering food delivery, e-commerce, payments, banking, and automobiles.
Company names label examples. The fixtures are not official integrations
or real commercial offers, and the seed command prints no keys.

```powershell
& $python -m pytest -q
& $python -m evaluation.benchmark_worker
& $python -m ruff check . --no-cache
& $python -m ruff format --check . --no-cache
& $python -m pip check
```

See the [submission summary](docs/SUBMISSION_SUMMARY.md),
[security review](docs/SECURITY.md), [relevance results](docs/RELEVANCE_EVALUATION.md),
[requirements](docs/REQUIREMENTS.md), [architecture](docs/ARCHITECTURE.md),
[development plan](docs/DEVELOPMENT_PLAN.md), [decisions](docs/DECISION_LOG.md)
and [acceptance criteria](docs/ACCEPTANCE_CRITERIA.md).
