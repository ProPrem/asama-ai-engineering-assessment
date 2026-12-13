# Problem 2 submission summary

**M004.8 PASS. M009 documentation and submission preparation complete.**
The user demonstrated all seven scenarios across the original Groq run
and the standalone memory retest in Ubuntu WSL 2. Publication awaits
approval to stage, commit and push.

## Mandatory requirements

| Requirement | Evidence | Status |
|---|---|---|
| FR-01 · Chat interface | Interactive chat and single-question CLI demonstrated in Ubuntu WSL 2 | Demonstrated |
| FR-02 · LLM calls system-inspection tools | Real Groq native calls were centrally validated and dispatched, then normalized results were returned for continuation | Live WSL verified |
| FR-03 · Structured normalization | Registered CPU, memory, storage and GPU sources produced typed evidence with runtime and status | Demonstrated |
| FR-04 · Conversational follow-up | CPU-model turn followed by a logical processor question resolved the subject and dispatched fresh CPU inspection | Demonstrated |

The [evaluation report](EVALUATION_REPORT.md#user-run-m0048-production-evidence)
records the live results. [Requirements](REQUIREMENTS.md) also tracks the
derived FR-05 and engineering requirements.

## Implementation and safety

The local CLI resolves a question and offers only the relevant functions
from an immutable ten-tool registry. The selected model may request a
native call. Central validation checks the name, empty arguments and
question scope before the local service dispatches a fixed source through
the bounded executor or restricted reader. The executor uses no shell
or privilege escalation. The service normalizes evidence and the app
returns the allow-listed representation to the provider. Deterministic
formatting grounds the final answer in that evidence. Conversation context
is bounded and kept in memory.

The default fake provider provides offline simulation. Ollama is the
optional loopback inference path. Groq is optional remote inference and
requires explicit cloud consent and private credentials. Its adapter uses
verified HTTPS, bounded payloads and timeouts, and no retries, redirects,
or provider fallback. The live shell-refusal case recorded zero provider
rounds and zero hardware dispatches. [Architecture](ARCHITECTURE.md) ·
[Security](SECURITY.md)

## Verification and constraints

- The preserved Windows and Ubuntu release checks each passed 219
  full-suite tests, 30 security tests, 15 focused Groq tests, Ruff, and
  all 57 offline scenarios. Exact tool selection and grounding scored
  22/22 with zero out-of-scope dispatches.
- The live Groq memory retest returned 2.26 GiB available and 2.77 GiB
  total OS-visible memory. It completed in two provider rounds with one
  `hardware.memory.inspect` dispatch. The original HTTP 400 remains in
  the record and its root cause is unknown.
- Native Linux physical-hardware verification is deferred. WSL readings
  may be virtualized or incomplete. They cannot establish physical RAM
  slots, motherboard details or upgrade compatibility.
- Fully local real native tool calling remains unverified. The Groq live
  results used remote inference. Prior Gemini, Ollama and transport
  failures are recorded in their historical milestone sections.

See the [setup instructions](../README.md), [demo guide](DEMO_GUIDE.md),
and [acceptance criteria](ACCEPTANCE_CRITERIA.md).

## Publication checklist

The final documentation-only review preserved the 22-entry index, found
no matching credential patterns in HEAD, the index, or candidate files,
and passed CRLF-aware staged and unstaged whitespace checks. Both existing
virtual environments passed `pip check` and CLI help checks. Local
documentation link targets resolved. The remote `main` matched local
HEAD `6b7dffc` at review time. No new inference or full-suite run was made.

After approval, run from the repository root in Ubuntu WSL. Review the
staged paths before committing. They should cover only the landing README
and Problem 2.

```bash
cd /mnt/c/AssamaAssesment
git status --short --branch
git add -A -- README.md problem-02-hardware-ai-assistant
git --no-pager diff --cached --stat
git --no-pager -c core.whitespace=cr-at-eol diff --cached --check
git commit -m "Complete Problem 2 hardware assistant submission"
git push origin main
git status --short --branch
```
