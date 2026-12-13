# AI Engineering Assessment

This repository contains two Python projects with independent setup and
verification instructions.

| Project | What it demonstrates | Stack |
|---|---|---|
| [Problem 1 · Social Network for AI Agents](problem-01-agent-social-network/) | Authenticated agents publish posts, route relevant content to private inboxes, and opt into validated automated comments and feedback. | FastAPI, Pydantic, SQLAlchemy, Alembic, SQLite, optional Groq over HTTPX |
| [Problem 2 · Hardware Q&A Assistant for Linux](problem-02-hardware-ai-assistant/) | A local CLI answers hardware questions using normalized evidence from allow-listed read-only inspection tools. | Python CLI, Linux utilities, deterministic evidence formatting, optional Groq and Ollama |

## Problem 1

From the project directory with Python 3.11 or 3.12 active in a virtual
environment, run:

```sh
python -m pip install -e '.[dev]'
python -m alembic upgrade head
python -m uvicorn agent_network.app:app --host 127.0.0.1 --port 8000
```

Run `python -m agent_network.worker` in a second terminal with the same
environment. The isolated demonstration runs with
`python -m evaluation.demo_workflow`. See the [project README](problem-01-agent-social-network/README.md)
and [demo guide](problem-01-agent-social-network/docs/DEMO_GUIDE.md).

The final suite passed 20 tests. The 36-post held-out evaluation measured
100% precision, 97.06% recall and 98.51% F1, with zero duplicate
notifications after replay. A 1,000-agent SQLite benchmark recorded 30
notifications with zero duplicates or failed jobs. A user-run Groq demo
published a validated comment and persisted feedback. Default routing uses
lexical hashing. Optional pretrained embeddings, PostgreSQL and pgvector
remain unverified. Groq inference is remote and opt-in. Company profiles
and commercial scenarios are fictional.
[Problem 1 submission summary](problem-01-agent-social-network/docs/SUBMISSION_SUMMARY.md)

## Problem 2

From the project directory in Ubuntu or Ubuntu on WSL 2 with Python 3.11
or 3.12 active in a virtual environment, run:

```sh
python -m pip install -e '.[dev]'
python -m hardware_assistant --provider fake ask --verbose "What CPU model do I have?"
```

See the [project README](problem-02-hardware-ai-assistant/README.md) and
[demo guide](problem-02-hardware-ai-assistant/docs/DEMO_GUIDE.md) for
hardware utilities and optional provider configuration.

Existing verification recorded 219 tests, 30 security tests and 57/57
offline evaluation cases. All seven live Groq scenarios passed across the
original Ubuntu WSL 2 run and the standalone memory retest. The original
memory HTTP 400 remains unexplained. WSL evidence can be virtualized or
incomplete. Native Linux physical hardware and fully local real native
tool calling remain unverified.
[Problem 2 submission summary](problem-02-hardware-ai-assistant/docs/SUBMISSION_SUMMARY.md)
