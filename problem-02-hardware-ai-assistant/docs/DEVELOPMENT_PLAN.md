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

- Objectives: Implement the secure executor, trusted executable resolution,
  argument validation and tool registry.
- Deliverables: Registry, argument validator, trusted executable resolver and
  bounded subprocess executor.
- Dependencies: M002.
- Acceptance criteria: No shell is used; allow-list and argument checks reject
  unapproved calls; timeout, output bounds and executable resolution are tested.
- Verification: `python -m pytest tests/security`.

Live hardware inspection through the application is permitted only after the
M003 security boundary has been implemented and verified. M002 tests must use
fixtures and pure parser inputs, not application-executed hardware commands.

## M004: LLM Provider Abstraction and Native Tool Calling

- Objectives: Implement a replaceable provider interface and tool-call contract.
- Deliverables: Local and optional provider adapters plus provider tests.
- Dependencies: M003.
- Acceptance criteria: Providers implement the same interface and cannot execute
  tools themselves; tool-call JSON is schema-validated.
- Verification: Provider contract tests and a local no-network smoke test.

## M005: Agent Orchestration and Evidence-Based Answers

- Objectives: Translate questions into tool requests and answer from evidence.
- Deliverables: Agent loop, evidence selection and uncertainty handling.
- Dependencies: M003-M004.
- Acceptance criteria: Answers cite structured evidence and no answer is generated
  for unavailable required hardware facts.
- Verification: End-to-end fixtures and hallucination/evidence tests.

## M006: CLI and Conversation Management

- Objectives: Deliver an interactive CLI with bounded conversation history.
- Deliverables: Typer/Rich interface and conversation state.
- Dependencies: M005.
- Acceptance criteria: Users can ask follow-up questions and receive clear
  unavailable-data responses.
- Verification: CLI smoke tests and follow-up integration tests.

## M007: Security Hardening, Permissions and Portability

- Objectives: Test the security boundary across distributions and permission
  conditions, and perform native Linux physical-hardware validation where
  available.
- Deliverables: Permission handling, portability matrix and hardening fixes.
- Dependencies: M002-M006.
- Acceptance criteria: No elevated execution, unsafe environment inheritance or
  malformed output reaches final answers. Native Linux physical-hardware
  verification is required before claiming physical laptop data; if unavailable,
  disclose it as a remaining limitation.
- Verification: Security tests, WSL checks labeled as virtualized/incomplete,
  and native Linux physical-hardware checks or a documented limitation.

## M008: Functional Testing, Security Testing and AI Evaluation

- Objectives: Add broad tests and evaluate accuracy and refusal behavior.
- Deliverables: Test suite, representative fixtures and evaluation report.
- Dependencies: M002-M007.
- Acceptance criteria: Functional, security and provider-independent scenarios pass
  or have documented exceptions.
- Verification: `pytest`, `ruff check`, and evaluation commands.

## M009: Documentation, Demonstration and Submission Readiness

- Objectives: Complete final documentation and prepare a reproducible demo.
- Deliverables: Usage guide, demo evidence, limitations and submission checklist.
- Dependencies: M008.
- Acceptance criteria: Setup, demo and verification steps reproduce on supported
  environments.
- Verification: Clean checkout smoke test, final documentation review and
  recorded native Linux verification status.
