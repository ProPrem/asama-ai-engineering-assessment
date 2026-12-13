# Hardware AI Assistant Requirements

## Objective

Build a chatbot that runs locally on a Linux laptop and answers natural-language
questions about that machine's hardware. The planned application will gather
evidence through read-only, allow-listed system tools and convert normalized
outputs into plain-language answers. M002 provides schemas and pure parsers.
M003 implements the registered, bounded inspection boundary. M004 implements
provider contracts and native tool-call validation. M005 implements bounded
tool orchestration and deterministic evidence-grounded answers. M006 provides
the chat interface and follow-up conversation state.

## Company-Provided Requirements

### Functional

| ID | Requirement | Trace |
|---|---|---|
| FR-01 | Provide a chat interface; a CLI is acceptable. | Demonstrated in single-question and interactive Ubuntu WSL 2 sessions. |
| FR-02 | The LLM must be able to call system-inspection tools rather than guess. | Live WSL verified with Groq native calls, validated hardware dispatch and tool-result continuation. |
| FR-03 | Command outputs must be parsed and normalized into structured data. | Demonstrated by typed parser outputs and production CPU, memory, storage and GPU evidence. |
| FR-04 | Support conversational follow-up questions. | Demonstrated with a contextual logical processor question and fresh CPU evidence. |

### Derived Functional Requirements

These are derived from the assignment's example questions and proposed scope;
they are not additional company-provided requirements.

| ID | Requirement | Trace |
|---|---|---|
| FR-05 | Gather CPU, installed memory, RAM-slot, GPU, storage/NVMe and upgrade-related evidence through OS inspection where available. | M002-M005 |

### Engineering

| ID | Requirement | Trace |
|---|---|---|
| ENG-01 | Execute only read-only allow-listed commands. | M003 registry, resolver and security tests; M007 native validation |
| ENG-02 | No arbitrary shell execution or shell=True. | M003 fixed arguments, centralized `shell=False` executor and security tests |
| ENG-03 | Handle missing utilities and permission-limited information safely. | M002 parser fixtures and M003 structured failure/integration tests |
| ENG-04 | Prevent unsupported hardware claims and hallucination. | M005/M008 |
| ENG-05 | Keep the implementation portable across Linux distributions and configurations. | M002/M007 |
| ENG-06 | Consider privacy and support local inference where feasible. | M004/M007 |

## Proposed Engineering Requirements

These are implementation recommendations, not company-provided evaluation rules:

| ID | Requirement | Rationale |
|---|---|---|
| PR-01 | Use Python 3.11 or 3.12. | Explicitly proposed compatible runtime. |
| PR-02 | Use Pydantic for normalized schemas. | Typed validation and serialization. |
| PR-03 | In M003, use subprocess without a shell, fixed arguments and strict validation. | Reduces command-injection risk. |
| PR-04 | Use Rich and Typer for the CLI. | Practical local CLI foundation. |
| PR-05 | Abstract LLM providers behind an interface. | Enables local and optional cloud providers. |
| PR-06 | Keep LLM access separate from direct OS access. | Tool calls remain controlled by application code. |
| PR-07 | Use bounded output, timeouts and structured errors. | Reliability and resource protection. |
| PR-08 | Use Pytest and Ruff. | Repeatable tests and linting. |
| PR-09 | Default to a deterministic offline provider and require explicit cloud opt-in. | Avoid unintended network/data transfer. |
| PR-10 | Generate provider declarations only from the M003 immutable registry. | Keep model-selected functions inside the verified boundary. |
| PR-11 | Validate untrusted tool calls centrally and serialize only normalized allow-listed evidence. | Prevent arbitrary arguments and raw OS output from crossing provider/tool boundaries. |
| PR-12 | Do not automatically execute provider tool calls or fall back between providers. | Keep execution under application control and provider choice explicit. |
| PR-13 (formerly ENG-07) | Treat provider responses as untrusted; never grant a provider direct OS access. | This is an application security design requirement, not an assignment-provided requirement. |
| PR-14 | Bound in-memory conversation context, clarify ambiguous references and recollect current evidence for every supported hardware follow-up. | Avoid stale facts and uncontrolled provider request growth. |
| PR-15 | Default mode shows the concise evidence summary, essential inspection issues and physical-verification limitations. Verbose mode adds evidence references, structured warnings and errors, runtime, simulation and physical verification status details. | Preserve actionable limitations while keeping the default answer concise. |

## Out of Scope

- Problem 1 implementation
- Hardware writes or configuration changes
- Arbitrary command execution
- Automatic privilege escalation or sudo
- Web frontend
- LangChain, LangGraph, vector databases, Redis, PostgreSQL or Docker
- Live or paid cloud inference during M004
- Treating WSL-exposed hardware as verified physical hardware

## Assumptions

- Native Linux exposes more complete hardware information than WSL 2.
- A laptop running Linux may not expose BIOS/slot data depending on firmware and
  kernel interfaces.
- Local inference is preferred when available, but the architecture must support
  replaceable providers.
- M001 creates the project foundation. M002 implements only schemas and pure
  parsing; command execution may begin only in M003 after its security boundary
  is implemented and verified.

## Known Limitations

- WSL may report virtualized or incomplete hardware.
- Utility availability varies by distribution.
- Root-only interfaces can be inaccessible to an unprivileged process.
- RAM upgradeability may require manufacturer or BIOS evidence not available
  through the local OS.
- Cloud LLM use may transfer data and should remain optional and explicit.

## Requirement-to-Test Traceability

| Requirement | Verification |
|---|---|
| FR-01 | M006 CLI regressions and user-executed M004.8 interactive and single-question CLI runs. |
| FR-02 | [M004.8 production Groq verification](EVALUATION_REPORT.md#user-run-m0048-production-evidence) demonstrated native calls, scope validation, WSL hardware dispatch and tool-result continuation. |
| FR-03 | M002 parser tests, M003 registry integration tests and typed evidence returned in M004.8. |
| FR-04 | M006 conversation regressions and the M004.8 contextual processor-count question with fresh CPU evidence. |
| FR-05 | Parser and service fixtures, M008.1 production-flow regressions and M004.8 WSL observations. Physical device identity, slots and upgrade limits require sufficient evidence. Native Linux physical verification is deferred. |
| ENG-01/ENG-02 | M003 security tests and M007 executor regressions; native Linux security validation remains blocked |
| ENG-03 | M002 parser cases and M003 missing-utility/permission tests |
| ENG-04 | M005/M007 evidence-grounded answer tests and M008 evaluation |
| ENG-05 | M002/M007 portable fixture tests |
| ENG-06 | M004/M007 privacy audit and provider-boundary tests |
| PR-13 | M004 adapter boundary and call-rejection tests; M005 dispatch-gate tests |
| PR-15 | M007 concise-answer formatter, default CLI rendering and verbose-diagnostics tests |
