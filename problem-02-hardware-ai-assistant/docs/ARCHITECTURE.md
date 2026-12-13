# Architecture

## Current Implementation

M001/M001.1 established the project foundation. M002 added strict evidence
schemas, pure parsers and nine immutable source definitions. M003 adds a
centralized immutable registry of ten tools, Pydantic request validation,
trusted executable resolution, a bounded subprocess executor, restricted fixed
file reads and a registry-to-evidence service. M003.1 exercised all ten tools
through that service in Ubuntu 24.04 WSL 2. M004 adds provider-independent LLM
contracts, a fake provider, an optional Gemini adapter, an Ollama adapter,
strict function-call validation and normalized evidence serialization. M005
adds bounded, provider-independent orchestration through the existing
`HardwareToolService` and a deterministic evidence-only answer formatter.

The M005 agent loop and answer formatter passed offline Windows validation
and user-executed WSL verification. M004.8 later demonstrated production
Groq native calls, validated WSL hardware dispatch and normalized
tool-result continuation. The formatter grounds hardware answers in
normalized evidence. M006 adds a Typer
CLI and bounded, in-memory conversation context without changing the existing
hardware execution path. The user reports that the corrected production CLI
was verified in the existing Ubuntu WSL 2 environment, including actual
WSL-visible hardware evidence; physical hardware remains unverified. M007
hardens executor cleanup, minimizes provider-facing evidence and makes the
default answer presentation concise without changing the hardware boundary.

## Component Responsibilities

| Component | Responsibility | Status |
|---|---|---|
| CLI / conversation | Collect questions, render safe responses and maintain bounded follow-up context in memory. | M006 implemented; Windows tests pass; user-reported WSL production verification PASS |
| Agent orchestration | Bound provider calls, validate and dispatch in-scope requests, collect evidence, and assemble a structured response. | M004.8 passed all seven WSL scenarios with Groq across the original run and memory retest. |
| Provider contract | Typed provider messages, native tool-call responses, capabilities and normalized errors. | M004 implemented |
| Fake provider | Deterministic offline contract fixtures; not AI inference. | M004 implemented |
| Gemini adapter | Official Google Gen AI SDK, manual tool execution only, explicit cloud opt-in. | M004 implemented; live inference blocked |
| Ollama adapter | Local `/api/chat`, native tool messages, bounded HTTP and no model pulls. | Real text inference verified in M004.3. M004.5 Qwen3 synthetic probe timed out. Live native dispatch and continuation remain unverified. |
| Groq adapter | Optional in-process HTTPX client. Sequential native calls, call-ID-linked normalized evidence, fixed HTTPS destination. | Live Ubuntu WSL production flow verified with `openai/gpt-oss-20b`. |
| Tool-call validator | Maps provider names to registered IDs and validates IDs, JSON and empty argument schemas. | M004 implemented |
| Evidence serializer | Allow-lists normalized Pydantic models, removes provider-irrelevant device identifiers, and preserves status/runtime/privacy warnings. | M004/M007 implemented. M007 Windows regressions and user-executed Ubuntu WSL 2 verification passed. |
| Tool registry | Define ten supported tool IDs, sources and fixed contracts. | M003 implemented |
| Argument validation | Reject unknown IDs and extra or malformed arguments. | M003 implemented |
| Runtime classification | Label Linux, WSL, VM or unknown evidence conservatively. | M003 implemented |
| Secure executor | Resolve trusted executables and run fixed arguments safely. | M003/M007 implemented; M003 exercised live in WSL; M007 cleanup regression passes on Windows |
| Restricted file reader | Read only registered fixed procfs/sysfs sources. | M003 implemented; exercised live in WSL |
| Parsers | Convert supplied command/file output into normalized Pydantic evidence. | M002 implemented |
| Error handling | Return structured errors without inventing evidence. | M003 implemented |

## Implemented Hardware Evidence Workflow

```mermaid
flowchart LR
    Request[Tool request] --> Lookup[Immutable registry lookup]
    Lookup --> Validate[Pydantic argument validation]
    Validate --> Runtime[Runtime validation]
    Runtime --> Source[Registered fixed source]
    Source --> Read{Input mode}
    Read -->|Fixed arguments| Resolver[Trusted executable resolver]
    Resolver --> Executor[Bounded secure executor]
    Read -->|Fixed approved paths| Reader[Restricted file reader]
    Executor --> Parser[Existing parser]
    Reader --> Parser
    Parser --> Evidence[Normalized evidence or structured error]
```

The current service rejects Windows before runtime probing or inspection. Linux
runtime evidence is classified as native only with positive evidence; unknown
remains an allowed but explicitly unverified classification. WSL and VM results
are marked partial with physical-hardware limitations.

M003.1's WSL observations were: CPU and OS-visible memory parsed; storage
reported virtual disks; GPU output identified Microsoft Basic Render Driver;
RAM and DMI firmware information were unavailable or returned sanitized
failures. All ten calls returned normalized Pydantic evidence/errors and
`wsl2` classification. The WSL environment did not verify physical laptop
hardware.

The user reports that the M004 full suite, security suite, Ruff lint and
formatting checks passed in the existing Ubuntu WSL 2 environment. These
results are recorded as user-executed evidence in `ENVIRONMENT.md`; no native
Linux physical-hardware verification is implied.

The user separately reports M005 passing in the existing WSL environment:
Python 3.12.3, 133 tests, 29 security tests, Ruff lint, 68 formatted files and
staged/unstaged diff checks. The prior assistant-side WSL access denial remains
in the environment history; M005 results are attributed to the later
user-executed run, not to that denied attempt.

## Tool Registry

The ten IDs are:

`hardware.cpu.inspect`, `hardware.memory.inspect`,
`hardware.memory.proc_inspect`, `hardware.ram.inspect`,
`hardware.storage.inspect`, `hardware.gpu.inspect`,
`hardware.motherboard.inspect`, `hardware.bios.inspect`,
`hardware.firmware.smbios_inspect`, and `hardware.runtime.inspect`.

They reuse the nine definitions in
`src/hardware_assistant/parsers/sources.py`. Every current request has an empty
strict argument object. Executables, arguments and file paths are fixed in the
registered definition; there is no generic command runner or arbitrary
filesystem read.

## Execution and Trust Boundaries

- The service validates the tool ID and request before any source operation.
- The executor is the only module that creates subprocesses.
- Linux executables are resolved only beneath configured system directories;
  inherited `PATH` entries are ignored.
- The executor uses `shell=False`, fixed arguments, a minimal controlled
  environment, a fixed working directory, no stdin, finite timeouts and bounded
  combined stdout/stderr.
- The file reader allows only fixed registered `/proc` and `/sys` paths, checks
  resolved paths and metadata before reading, and enforces size limits.
- Parsers discard sensitive identifiers and return typed normalized evidence.
- Errors contain sanitized categories and messages rather than raw diagnostics.

These controls assume a trusted kernel and administrator. Linux executor and
file-reader behavior was exercised in WSL 2, not native Linux. Native Linux
physical-hardware validation remains outstanding.

## M005 Agent Orchestration and Answer Generation

The Ollama adapter normalizes a text reply without a `message.tool_calls`
field as a reply with zero calls. The orchestrator still requires validated
tool evidence for hardware claims. The [M004.3 evaluation](EVALUATION_REPORT.md#m0043-real-local-ollama)
records live observations at the existing adapter, validator and service.

M008.1 recognizes singular and plural CPU terms at word boundaries and
formats logical processor counts from normalized CPU evidence. Installed-RAM
answers use reported module data when complete and retain the separate
OS-visible measurement when the module inventory is inconclusive. Storage
upgrade routing uses storage evidence and explains physical compatibility
limits. An explicitly combined RAM and storage upgrade question collects
both evidence sets through the same validated, deduplicated dispatch path.

`AgentOrchestrator` accepts a hardware question and explicit provider, maps
question intent to required registered tools, and sends only those declarations
to the configured provider. The provider adapters verify that declarations
match the immutable registry. Every returned call is centrally validated,
restricted to the question's evidence scope, duplicate-checked, and dispatched
only as a `ToolRequest` through `HardwareToolService`. The existing normalized
evidence serializer produces bounded tool-result messages, preserving provider
call identifiers and Gemini thought-signature metadata in assistant history.
No automatic function execution or provider fallback is used.

```mermaid
sequenceDiagram
    participant User
    participant Agent as M005 AgentOrchestrator
    participant Provider as Configured provider
    participant Validator as Central tool-call validator
    participant Service as Existing HardwareToolService
    participant Serializer as Allow-listed evidence serializer
    participant Formatter as Deterministic evidence formatter

    User->>Agent: Hardware question
    Agent->>Provider: Bounded messages and required registered declarations
    Provider-->>Agent: Text and/or untrusted native tool calls
    Agent->>Validator: Validate IDs, mapped name and strict arguments
    Validator-->>Agent: Validated call objects
    Agent->>Agent: Reject out-of-scope or repeated requests
    Agent->>Service: Validated ToolRequest only
    Service-->>Agent: Normalized Pydantic evidence or error
    Agent->>Serializer: Serialize allow-listed normalized response
    Serializer-->>Agent: Bounded provider tool-result message
    Agent->>Provider: Continue with matching call IDs and protocol metadata
    Provider-->>Agent: Untrusted final response
    Agent->>Formatter: Required evidence and source references
    Formatter-->>Agent: Evidence-grounded deterministic answer
    Agent-->>User: Typed answer, status, references, warnings and errors
```

The orchestrator enforces defaults of at most five provider rounds, ten total
tool calls, 4,096 question characters, 16 KiB per serialized result and a
120-second overall request deadline. It detects repeated identical
tool-and-argument requests and terminates with structured errors when a bound
is reached. Deadline checks occur between synchronous provider/service
operations; they do not forcibly cancel an operation already in progress.

M004 adapters cannot import or call `HardwareToolService`, create subprocesses
or read hardware files. Provider-facing declarations are generated from the
immutable registry; their schemas contain no executable, command or path data.
The orchestrator sends only declarations needed for the question, and adapters
reject declarations that differ from the registry. Calls remain untrusted until
`validate_tool_calls` maps the provider name to an existing tool ID and
validates its call ID, bounded JSON, duplicate keys, duplicate call IDs,
maximum call count and empty strict argument object. The orchestrator further
rejects valid registered calls outside the question's required evidence scope.
M003 independently remains the final argument and source authority.

The evidence serializer revalidates data against category-specific Pydantic
models, emits an explicit allow-list, limits each serialized result to 16 KiB
and preserves timestamp, runtime, status, warnings, structured errors and the
physical-hardware verification flag. It never includes raw stdout/stderr.
Both provider adapters also reject tool-result messages that are not valid
serialized registry evidence, preventing raw output from bypassing the
serializer.

Provider messages omit storage paths and GPU PCI addresses while local
normalized evidence retains them for deterministic formatting. The same
category-specific validator rejects these fields if a caller reintroduces them
in a serialized tool-result message. The executor checks output/read failures
after joining its reader threads and cleans the process group on relevant
failures even if the group leader has exited.

The final user-facing answer is formatted deterministically from normalized
evidence and references; provider prose is not displayed as verified hardware
facts. Required-evidence checks are application-side, and unavailable fields
remain explicit rather than inferred. Upgradeability output distinguishes
OS-visible memory from SMBIOS-reported modules and capacity. It never infers
physical upgradeability from WSL, VM or unknown-runtime evidence, and it
withholds compatibility recommendations because the current schemas do not
establish per-slot limits or module compatibility.

The fake provider is deterministic and offline, not an AI model. Gemini uses
the optional Google Gen AI SDK and explicitly disables automatic function
execution; cloud inference requires `ALLOW_CLOUD_INFERENCE=true`, an API key
and an explicitly configured model. Ollama uses `/api/chat` on a loopback-only
endpoint by default and refuses redirects; it does not install Ollama or pull
models. There is no automatic cloud fallback. Cloud questions and normalized
evidence may be transmitted to Google's configured service after opt-in.

## M006 CLI and Conversation Boundary

The package entry point (`python -m hardware_assistant`) starts interactive
chat; `python -m hardware_assistant ask "..."` handles one question. Typer owns
command parsing and Rich renders plain `Text` objects after stripping terminal
control characters, so user/provider strings are not interpreted as terminal
control sequences or Rich markup. Slash commands are handled locally and never
invoke the operating system.

`ConversationManager` stores typed user/assistant exchanges only in memory,
with proposed defaults of 10 exchanges, 32 KiB of serialized context and 4,096
characters per question. It evicts complete older exchanges first. If one
exchange alone exceeds the context budget, its prior answer is replaced by a
small omission marker and the prior question may be shortened; structured
provider function-call/result pairs are never truncated. `/clear` removes all
retained turns.

Follow-up resolution uses explicit hardware categories and a small set of
safe, recognized references. Ambiguous upgrades, slots or capacity questions
receive a clarification instead of being assigned to an unrelated component.
The resolved current question is sent to the existing `AgentOrchestrator`;
each hardware answer performs a fresh evidence collection. Prior conversation
is passed only as bounded, untrusted, reference-only context. The orchestrator
checks the 32 KiB context limit and includes context and provider tool-result
history in its existing 256 KiB message budget. Existing provider-level
timeouts, M005 round/call limits and the `HardwareToolService` boundary remain
in force.

The fake provider remains the default and is explicitly labeled simulation,
not AI inference. Gemini selection still requires the existing cloud opt-in,
API key and explicit model; the CLI warns that questions, conversation context
and normalized evidence may be transmitted. Ollama remains loopback-only and
does not download models. Conversation state is not written to disk or sent to
any provider unless a question is processed; cloud transmission is possible
only after the existing explicit opt-in succeeds.

Default CLI rendering starts with a concise, question-specific summary derived
from current normalized evidence. `ask --verbose` opts into evidence
references, warnings, structured errors and status details. The fake simulation
label, physical-verification limitations, evidence references in the typed
response and existing CLI exit-code behavior are preserved.

M007 reviewed missing utilities and approved files, permission failures,
malformed/partial parser inputs, runtime classification, and common CPU,
memory, storage and GPU layouts using existing synthetic fixtures and focused
regressions. A fixture pass is not proof of compatibility across distributions
or hardware. The documented request deadline remains cooperative and cannot
forcibly cancel a synchronous provider/service operation already in progress.
The assistant-side M007 WSL attempt returned `Wsl/E_ACCESSDENIED`. The user
subsequently ran M007 successfully in Ubuntu WSL 2. Native Linux hardware and
security validation remain blocked. M007 performed no real provider inference.

### Corrective Default Fake-Provider Flow

The production provider factory constructs `FakeProvider()` without scripted
responses. Its default behavior now derives simulated calls only from the
question-scoped declarations already supplied by `AgentOrchestrator`. It uses
unique call IDs and empty argument objects, and checks tool-result messages so
completed declarations are not requested again. After all declared results
arrive, it returns a generic simulation completion message; it never creates
hardware facts or executes a command. The unchanged central validator and
`HardwareToolService` remain the only hardware-dispatch path.

Previously, the factory-created fake returned text immediately. When required
evidence was absent, the orchestrator appended another request and retried
until its provider-round limit. A text response with missing evidence now
terminates immediately with a structured missing-evidence error. The response
distinguishes evidence that was attempted but unavailable from tools that were
never dispatched. Provider-round limits still apply to actual multi-round
tool-call exchanges.

On non-Linux hosts, the secure service rejects inspection before invoking any
executable or file reader and returns an actionable Linux/WSL 2 message.
Because no hardware evidence was collected and runtime is unknown, physical
hardware verification is reported as `not_assessed`.

## Evidence and Runtime Limitations

OS-visible memory and devices do not necessarily describe installed physical
parts. `dmidecode` may be unavailable or permission-restricted. Storage
classification requires positive evidence; a non-rotational flag alone is not
proof of NVMe. WSL may expose virtualized or incomplete CPU, memory, GPU,
firmware, motherboard and slot information. No runtime classification by itself verifies physical laptop hardware or
upgrade limits.

Native Linux physical-hardware validation is required before making claims about
the target laptop. If it remains unavailable, it must be reported as a
limitation.
