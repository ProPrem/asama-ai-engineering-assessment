# Hardware AI Assistant Requirements

## Objective

Build a chatbot that runs locally on a Linux laptop and answers natural-language
questions about that machine's hardware. The planned application will gather
evidence through read-only, allow-listed system tools and convert normalized
outputs into plain-language answers. M002 implements only data schemas, pure
parsers and declarative source definitions; it does not collect live system data.

## Company-Provided Requirements

### Functional

| ID | Requirement | Trace |
|---|---|---|
| FR-01 | Provide a chat interface; a CLI is acceptable. | M006 |
| FR-02 | The LLM must be able to call system-inspection tools rather than guess. | M004-M005 |
| FR-03 | Command outputs must be parsed and normalized into structured data. | M002 |
| FR-04 | Support conversational follow-up questions. | M006 |

### Derived Functional Requirements

These are derived from the assignment's example questions and proposed scope;
they are not additional company-provided requirements.

| ID | Requirement | Trace |
|---|---|---|
| FR-05 | Gather CPU, installed memory, RAM-slot, GPU, storage/NVMe and upgrade-related evidence through OS inspection where available. | M002-M005 |

### Engineering

| ID | Requirement | Trace |
|---|---|---|
| ENG-01 | Execute only read-only allow-listed commands. | M003/M007 |
| ENG-02 | No arbitrary shell execution or shell=True. | M003/M007 |
| ENG-03 | Handle missing utilities and permission-limited information safely. | M002/M003/M007 |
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

## Out of Scope

- Problem 1 implementation
- Hardware writes or configuration changes
- Arbitrary command execution
- Automatic privilege escalation or sudo
- Web frontend
- LangChain, LangGraph, vector databases, Redis, PostgreSQL or Docker
- Paid cloud services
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
| FR-01 | M006 CLI tests |
| FR-02 | M004-M005 provider and orchestration tests |
| FR-03 | M002 parser unit tests |
| FR-04 | M006 conversation follow-up tests |
| FR-05 | M002 synthetic parser tests cover CPU model/topology, OS-visible memory, RAM array/module slot evidence, storage hierarchy/classification, GPU controllers, firmware and unavailable/partial data. M003-M005 must test collected evidence and upgrade-related analysis. M002 does not make upgradeability recommendations; WSL data must not be treated as physical-hardware evidence. |
| ENG-01/ENG-02 | M003/M007 security tests |
| ENG-03 | M002/M007 missing-tool and permission tests |
| ENG-04 | M005/M008 evidence and hallucination evaluation |
| ENG-05 | M002/M007 portable fixture tests |
| ENG-06 | M004/M007 privacy review |
