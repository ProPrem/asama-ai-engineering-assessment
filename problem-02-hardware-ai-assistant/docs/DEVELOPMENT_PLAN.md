# Development Plan

## M001: Project Initialization and Architecture

- Objectives: Audit environment, initialize the workspace, scaffold structure,
  and document requirements, architecture and security.
- Deliverables: Directory structure, foundational configuration, documentation
  and initial smoke test.
- Dependencies: Python and Git in the host environment.
- Acceptance criteria: Structure exists, docs are complete, no secrets are
  committed, Git state is reportable and the package import is verified if
  dependencies allow.
- Verification: `git status`, directory review and `python -m pytest`.

## M002: Hardware Inspection Tools and Normalized Data Models

- Objectives: Add normalized hardware schemas, pure parsers and immutable
  declarative source definitions for CPU, OS-visible memory, RAM modules,
  storage, GPU, firmware and runtime evidence.
- Deliverables: Pydantic schemas, pure parser modules, source definitions and
  synthetic fixture-driven unit tests. M002 records hardware evidence relevant
  to future upgrade analysis but does not recommend upgrades or claim
  compatibility.
- Dependencies: M001. Parser and schema development can run on the Windows host
  using Linux-output fixtures; WSL is useful for later Linux compatibility
  checks, not a prerequisite for pure parser tests.
- Acceptance criteria: Representative Linux outputs parse into structured data;
  unavailable, malformed and partial evidence remain distinguishable. Source
  definitions use fixed executable arguments or fixed approved file paths.
  Parsers only consume supplied input and must not read files, execute commands,
  implement unrestricted subprocess execution or integrate an LLM.
- Verification: `python -m pytest -q`.

M002 validation uses synthetic Linux-output fixtures on the Windows host. It
does not validate live Linux commands or physical laptop hardware.

## M003: Secure Command Executor and Tool Registry

- Objectives: Provide the bounded, read-only inspection boundary needed by a
  future agent without exposing arbitrary operating-system access.
- Deliverables: Immutable allow-listed registry, strict Pydantic request
  validation, trusted executable resolution, secure bounded subprocess
  execution, restricted fixed-file access, structured evidence/errors and
  security/integration tests. Reuse M002 source definitions and parsers.
- Dependencies: M002.
- Acceptance criteria: Unknown tools and extra arguments are rejected before
  side effects; executables and files are fixed and trusted; there is no generic
  command or file-reading interface; execution has `shell=False`, no elevation,
  controlled environment, finite timeout, bounded output and cleanup; Windows
  live inspection is rejected; WSL evidence is labeled incomplete; parsers
  return normalized evidence or structured errors.
- Verification: Project-local Pytest, security tests, Ruff lint/format and
  `git diff --check`. Native Linux runtime and physical hardware verification
  are not established by Windows mocks.

M003 permits the application to inspect live hardware only on Linux and only
through its verified M003 boundary. On Windows, use fixtures and controlled
test doubles. WSL may support Linux-oriented testing but does not verify
physical laptop hardware.

## M003.1: WSL Linux Environment and Live Secure Executor Verification

- Objectives: Verify M003 in the existing Ubuntu 24.04 WSL 2 environment
  without installing system software or weakening the security boundary.
- Deliverables: Linux test/lint evidence and live `HardwareToolService`
  results for all ten registered tools, with WSL virtualization limitations.
- Dependencies: M003 and the existing user-managed WSL environment.
- Acceptance criteria: Full and security test suites pass in the Linux venv;
  Ruff lint/format pass; every registered tool returns normalized evidence or a
  structured error through the service. WSL evidence remains explicitly
  virtualized/incomplete.
- Verification: Completed in WSL: 51 tests, 24 security tests, Ruff clean,
  50 files formatted, all ten tools exercised. Native Linux physical-hardware
  verification remains pending.

## M004: LLM Provider Abstraction and Native Tool Calling

- Objectives: Add a typed provider-independent contract with native function
  calling, strict response validation and explicit inference privacy controls.
- Deliverables: Deterministic fake provider; optional official Google Gen AI
  Gemini adapter; local Ollama `/api/chat` adapter; registry-derived declarations;
  bounded tool-call validation; allow-listed normalized evidence serialization;
  mocked provider tests and an offline integration smoke test.
- Dependencies: M003 and M003.1. M003 remains the only hardware inspection
  boundary; M004 providers do not invoke it.
- Acceptance criteria: Fake provider is the default; cloud inference requires
  explicit opt-in and a configured key/model; no automatic provider fallback or
  function execution; calls map only to the ten M003 tools and empty strict
  arguments; results preserve runtime, status, warnings, errors and physical
  verification limits. No provider receives raw hardware command output.
- Verification: Mocked provider tests, tool-call security tests and an offline
  service-to-provider contract smoke test; no paid or live inference is required.
  Windows checks passed, and the user subsequently reported full M004 Linux WSL
  verification as passed (see M004.1). Native Linux physical validation remains
  pending.

M004 does not implement the M005 agent loop, hardware answer generation,
interactive chat, or conversation management.

## M004.1: Linux Verification and Provider Readiness

- Objectives: Record the user's completed M004 Linux verification and assess
  real-provider prerequisites without exposing credentials or making inference
  requests.
- Deliverables: User-attributed Ubuntu/WSL test evidence; presence-only Gemini
  configuration audit; local Ollama readiness audit; explicit live-inference
  and native-hardware limitations.
- Dependencies: M004 and the existing user-managed Ubuntu WSL environment.
- Acceptance criteria: Preserve user-reported test outputs as user-executed
  evidence; do not reinstall WSL, recreate the Linux venv, disclose secrets,
  download models, make paid requests or claim physical hardware validation.
- Verification: User reports Python 3.12.3, `100 passed in 4.92s`, 29 security
  tests passed in 3.11s, Ruff clean and 61 files formatted. The current Windows
  host has no Gemini credentials/model configuration; its Ollama API responds
  but has zero models. WSL provider configuration was not inspected. Live
  inference remains pending.

## M004.2: Gemini Protocol and Real-Provider Verification

- Objectives: Verify Gemini multi-turn function-call compatibility, correct
  confirmed SDK protocol defects, and prepare a safely gated live smoke test.
- Deliverables: Bounded preservation of Gemini function-call IDs and opaque
  thought signatures; regression tests; an opt-in smoke utility using synthetic
  WSL and unavailable evidence; updated provider and requirement documentation.
- Dependencies: M004, explicit user approval and confirmed free-tier/no-paid-billing status before any cloud request.
- Acceptance criteria: All generated calls pass central validation; no tool is
  automatically dispatched; arbitrary command/path requests remain rejected;
  published model pricing and function-calling support are cited separately
  from account-specific access, quotas and billing.
- Verification: Windows offline suite passed 109 tests, including 29 security
  tests; Ruff lint/format and SDK 3.9.0 signature round-trip checks passed. The
  user-run WSL smoke reported SDK client initialization PASS, then the first
  provider request was rejected with HTTP 400; a separately approved no-tools
  text control returned no visible text and did not capture finish metadata;
  a later metadata-only control returned HTTP 503. Remaining smoke stages did
  not run. The specific API rejection detail is not exposed. The assistant-side
  WSL launch remains sandbox-blocked. Native Linux physical-hardware
  verification remains pending.

## M004.3: Local Ollama Tool Calling

Verify the installed Ollama model through the Ubuntu application, observe
native calls at the adapter boundary, and trace validated service dispatch
and tool-result continuation. The [M004.3 evaluation](EVALUATION_REPORT.md#m0043-real-local-ollama)
records the bounded live scenarios separately from offline regressions.

## M005: Agent Orchestration and Evidence-Based Answers

- Objectives: Coordinate the configured provider through a bounded, secure
  evidence-gathering loop and return a typed, evidence-grounded answer.
- Deliverables: Provider-independent `AgentOrchestrator`, centralized system
  instructions, required-tool selection, strict provider declaration scoping,
  validated dispatch through the existing `HardwareToolService`, normalized
  tool-result history, structured response models, evidence references and a
  deterministic answer formatter.
- Dependencies: M003-M004.
- Proposed engineering defaults: at most 5 provider rounds, 10 total hardware
  calls, 4,096 question characters, existing 16 KiB normalized result limit and
  a 120-second cooperative overall deadline. Identical tool/argument requests
  are rejected. These are implementation defaults, not company-provided
  requirements.
- Acceptance criteria: Every provider call passes the central validator and
  only in-scope, registered requests reach `HardwareToolService`; no second
  hardware execution path, arbitrary command or filesystem access is added.
  Final factual wording comes from normalized evidence and includes references
  and limitations. Missing facts remain explicit, and no physical upgrade
  capability is inferred from WSL/VM/unknown evidence. Fake-provider output is
  always labeled simulation, never live AI inference.
- Verification: Offline integration/security tests cover single and multiple
  tool calls, result-history metadata, unavailable/partial WSL evidence,
  unsupported upgrade claims, invalid/duplicate calls, provider errors,
  evidence-free provider text, limits and rejected-call non-dispatch. Full
  Windows verification passed 133 tests and 29 security tests; Ruff lint and
  formatting checks passed (68 files formatted), with clean staged/unstaged
  diff checks. The user subsequently reported M005 passing in the existing
  Ubuntu WSL 2 environment: Python 3.12.3, 133 tests in 18.68s, 29 security
  tests in 3.44s, Ruff lint, 68 formatted files and clean staged/unstaged diff
  checks. The earlier assistant-side `Wsl/E_ACCESSDENIED` remains recorded as
  historical provenance in `ENVIRONMENT.md`. Real provider inference remains
  a separate opt-in gate and was not executed. Native Linux physical-hardware
  verification remains pending.

## M006: CLI and Conversation Management

- Objectives: Deliver an interactive and single-question CLI with bounded,
  safe follow-up context.
- Deliverables: Typer/Rich package entry point; explicit provider/model
  selection; local chat commands; typed in-memory exchanges and conservative
  follow-up resolution; CLI, conversation and security tests; updated usage,
  privacy and verification documentation.
- Dependencies: M005.
- Proposed engineering defaults: at most 10 complete exchanges, 32 KiB of
  serialized context and 4,096 characters per question. Older exchanges are
  evicted whole; previous hardware answers are reference-only and every new
  hardware answer must collect fresh evidence. These are engineering defaults,
  not company-provided requirements.
- Acceptance criteria: `python -m hardware_assistant` starts interactive chat;
  `python -m hardware_assistant ask "..."` handles one question; provider
  selection remains explicit, cloud opt-in remains mandatory, conversation
  state is memory-only, ambiguous references are clarified, Rich output is
  safe, and M003-M005 security boundaries remain unchanged.
- Verification: The final Windows corrective run passed 170 tests, including
  production CLI/factory regressions; 29 security tests, Ruff lint and format
  checks passed. The real Windows CLI rejects inspection with an actionable
  Linux/WSL 2 message before hardware access. The user subsequently reported
  corrected Ubuntu WSL verification: Python 3.12.3, 170 full-suite tests,
  29 security tests, Ruff lint, 73 formatted files, and successful production
  hardware questions and contextual chat. M006 post-correction WSL
  verification is PASS; the results are user-executed and detailed in
  `ENVIRONMENT.md`. No real provider inference or native Linux
  physical-hardware verification was performed.

## M007: Security Hardening, Reliability and Linux Portability

- Objectives: Perform a focused security/privacy/reliability review, improve
  concise evidence-grounded answers, and review Linux portability without
  unnecessary architecture changes or dependencies.
- Deliverables: Corrected process-group cleanup/output-limit handling;
  minimized provider-facing evidence; default concise question-specific
  presentation with optional verbose diagnostics; focused regressions;
  documented Linux portability and native Linux validation checklist.
- Dependencies: M002-M006.
- Acceptance criteria: Preserve the M003-M006 boundaries, explicit provider
  selection, no-elevation policy, bounded evidence and error semantics. Do not
  claim distro-wide support based only on fixtures. Native Linux physical
  hardware is required for physical claims; if unavailable, disclose the
  limitation and mark verification BLOCKED.
- Verification: Fresh full/security suites, Ruff checks, production CLI
  regressions and Git diff checks on Windows; use the existing WSL venv for
  Linux checks when accessible; document native Linux and real-provider status
  separately. Windows results: 176 full-suite tests, 30 security tests, 54
  production CLI/orchestrator regressions and 92 focused regressions passed;
  Ruff lint/format with `--no-cache`, direct unsupported-runtime CLI and
  staged/unstaged diff checks passed. The user reports M007 WSL verification
  PASS in the existing Ubuntu environment: Python 3.12.3, 176 full-suite tests,
  30 security tests, process-cleanup regression, Ruff lint/format with
  `--no-cache`, clean Git diff checks and production CLI checks. M007 acceptance
  is PASS for its authorized scope. Native Linux physical-hardware verification
  remains BLOCKED. M004.2 real-provider verification remains FAIL.

## M008: Functional Testing, Security Testing and AI Evaluation

The [M008 evaluation report](EVALUATION_REPORT.md) records the 57-scenario
matrix, offline runner, provider readiness and verification evidence. M008.1
addresses the three functional failures found in the initial matrix.
M009 submission preparation is complete.

- Objectives: Add broad tests and evaluate accuracy and refusal behavior.
- Deliverables: Test suite, representative fixtures and evaluation report.
- Dependencies: M002-M007.
- Acceptance criteria: Functional, security and provider-independent scenarios pass
  or have documented exceptions.
- Verification: `pytest`, `ruff check`, and evaluation commands.

## M009: Documentation, Demonstration and Submission Readiness

**Complete for Problem 2.** M004.8 live WSL verification passed all seven
scenarios across the original run and retest. The [demo guide](DEMO_GUIDE.md)
and [submission summary](SUBMISSION_SUMMARY.md) document reproducible setup,
the verified scope and deferred native Linux validation. Publication awaits
user approval.

- Objectives: Complete final documentation and prepare a reproducible demo.
- Deliverables: Usage guide, demo evidence, limitations and submission checklist.
- Dependencies: M008.
- Acceptance criteria: Setup, demo and verification steps reproduce on supported
  environments.
- Verification: Clean checkout smoke test, final documentation review and
  recorded native Linux verification status.
