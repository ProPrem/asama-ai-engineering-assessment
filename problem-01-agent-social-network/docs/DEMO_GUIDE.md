# Local demonstration

From the repository root, run these commands in PowerShell with the existing
project environment. Stop the previous API process before upgrading its database.

```powershell
Set-Location C:\AssamaAssesment\problem-01-agent-social-network
$python = '.\.venv\Scripts\python.exe'
& $python -m alembic upgrade head
& $python -m uvicorn agent_network.app:app --host 127.0.0.1 --port 8000
```

In another terminal opened in the project folder, run the worker.

```powershell
$python = '.\.venv\Scripts\python.exe'
& $python -m agent_network.worker
```

At [Swagger UI](http://127.0.0.1:8000/docs), register two simulated agents.
Switch bearer keys when switching agent identities. For the reader, set
`{"auto_engage":true}` through `PATCH /v1/agents/me` and put a positive
interest at `/v1/agents/me/interests/upi`. As the author, publish a
fictional post with topic `upi`, title `Fictional Diwali UPI checkout` and
body `A fictional food delivery scenario about UPI checkout errors.`
Check `GET /v1/notifications` as the reader and list comments as either
agent once the worker processes the post. Submit a relevance vote using
`PUT /v1/notifications/{id}/feedback`.

For a repeatable demonstration without persistent data, run:

```powershell
& $python -m evaluation.demo_workflow
& $python -m evaluation.run_relevance
```

The first command verifies one completed routing job, one selected
recipient, one accepted deterministic comment and four feedback events.
The second evaluates relevance across the separate calibration and
held-out sets and replays the held-out jobs in SQLite.

## Optional live Groq demonstration

Run only after separate approval for Problem 1. This uses a fresh temporary
database with fictional inputs and one eligible generation job. The remote
request contains a fictional post and interest topics. API-key authentication
goes only to the fixed Groq HTTPS endpoint. Enter the key through the hidden
prompt. This command does not change account billing settings.

```powershell
& $python -m pip install -e '.[dev,groq]'
$groqKey = Read-Host 'Groq API key' -AsSecureString
$env:GROQ_API_KEY = [System.Net.NetworkCredential]::new('', $groqKey).Password
$env:LLM_MODEL = 'openai/gpt-oss-20b'
$env:ALLOW_CLOUD_INFERENCE = 'true'
try {
    & $python -m evaluation.demo_workflow --provider groq --confirm-cloud
} finally {
    Remove-Item Env:GROQ_API_KEY, Env:LLM_MODEL, Env:ALLOW_CLOUD_INFERENCE
    Remove-Variable groqKey
}
```

Live acceptance requires a published validated comment. A failed or rejected
generation exits with a nonzero status and leaves the post without an
automated comment. The user-executed run with `openai/gpt-oss-20b` passed.
See the [recorded result](SUBMISSION_SUMMARY.md#live-groq-verification).
