# Security Controls

## Status and Scope

M004.8 verified the Groq production tool boundary on Ubuntu WSL 2.
The shell request was rejected before provider inference and hardware
dispatch. The live successful tool turns returned normalized WSL
evidence under the user's explicit cloud consent. Native Linux physical
verification is deferred.

M003 implements a local, read-only hardware inspection boundary. M003.1
exercised all ten registered tools in Ubuntu 24.04 WSL 2; native Linux physical
hardware remains unverified. M004 implements provider contracts and adapters;
M005 adds bounded orchestration and deterministic evidence-only answer
formatting. M006 provides an interactive CLI and bounded in-memory
conversation context without adding another hardware execution path. Provider
responses remain untrusted until validated. M007 adds focused process-cleanup
hardening, provider-evidence minimization, concise default answer presentation,
and a portability/security review; native Linux verification remains blocked.

Security tests run on Windows and Ubuntu 24.04 WSL 2 with controlled doubles
and synthetic fixtures. M003.1 also exercised all ten registered tools through
the application service in WSL. This verifies WSL process/file behavior, not
native Linux physical hardware.

## Registered Tools

The immutable registry contains only these identifiers:

- `hardware.cpu.inspect`
- `hardware.memory.inspect`
- `hardware.memory.proc_inspect`
- `hardware.ram.inspect`
- `hardware.storage.inspect`
- `hardware.gpu.inspect`
- `hardware.motherboard.inspect`
- `hardware.bios.inspect`
- `hardware.firmware.smbios_inspect`
- `hardware.runtime.inspect`

The registry reuses the nine immutable source definitions in
`src/hardware_assistant/parsers/sources.py`. All registered tools currently
accept an empty argument object. Pydantic rejects extra fields; callers cannot
choose an executable, flags, command text or filesystem path. Unknown tool IDs
are rejected before runtime probing, process creation or file access. No generic
command or arbitrary file-reading tool exists.

## Executable Trust Model

The resolver searches only the explicitly configured Linux directories
`/usr/sbin`, `/usr/bin`, `/sbin` and `/bin`. It does not consult the inherited
`PATH`, the working directory or temporary directories. It validates configured
directory and executable ownership, file type, mode bits and execute access;
the executable itself may not be a symlink. Resolved paths must remain beneath
the trusted roots. The child receives only a controlled `PATH` built from those
locations.

This model assumes a trusted Linux kernel and system administrator and relies on
Unix ownership and mode metadata. It does not defend against a compromised
kernel, privileged replacement of system binaries, every ACL/filesystem
behavior, or races caused by malicious privileged actors. The model was
exercised under WSL 2; native Linux verification remains outstanding.

## Subprocess Boundary

`src/hardware_assistant/security/executor.py` is the sole process-creation
module. It uses `Popen` with `shell=False`, an executable resolved from the
allow-list, immutable fixed arguments, `stdin=DEVNULL`, a fixed `/` working
directory, closed inherited descriptors, a new process session and a controlled
environment containing only `LANG`, `LC_ALL` and trusted `PATH`.

Every tool has a finite timeout and output limit. Two reader threads drain
stdout and stderr concurrently under one shared byte budget; output beyond that
budget triggers process-group termination rather than unbounded capture followed
by truncation. The executor checks output/read failures again after joining the
readers, because the child may exit before a reader reports that the shared
budget was exceeded. Failure cleanup targets the process group even if its
leader has exited and escalates from TERM to KILL when required. Non-zero exit codes,
permission failures and missing utilities are returned as structured errors.
No retry, shell interpretation, interactive input, `sudo` or privilege
escalation is used.

Only the controlled child environment is passed. API keys and unrelated parent
environment variables are not forwarded.

## Restricted Hardware Files

The file reader accepts only registered immutable file sources and their fixed
approved paths. It rejects traversal, glob syntax, unapproved paths and paths
resolving outside the approved location. The expected `/sys/class/dmi/id/`
symlink aliases are accepted only when they resolve to the corresponding
`/sys/devices/virtual/dmi/id/` file. After opening, the reader checks file type,
owner and write permissions with `fstat` before collecting bytes; it uses
`O_NOFOLLOW` where available and enforces per-file and aggregate read limits.
Missing and permission-restricted files remain structured limitations.

No caller-controlled file path, directory listing or general-purpose read
interface is exposed. Serial numbers, UUIDs, asset tags and other unique
identifiers are excluded from registered sources or discarded by parsers.

## Validation and Errors

Request schemas are strict and frozen. All process and file operations are
behind the registered service workflow:

`tool ID -> registry lookup -> Pydantic validation -> runtime check -> trusted
source -> bounded read/execute -> parser -> normalized evidence`

Errors include unknown tool, invalid arguments, unsupported runtime, missing
utility, untrusted executable, permission denied, timeout, output limit,
execution failure, non-zero exit, malformed output, missing approved file,
untrusted file source and unavailable hardware information. Messages avoid raw
stderr, file contents and unnecessary system details. No failed collection is
converted into an invented hardware value.

## Runtime and Permission Boundaries

- Windows live Linux inspection returns a structured `unsupported_runtime`
  result before probing hardware or starting a process.
- WSL evidence is labeled partial and explicitly states that physical hardware
  is unverified. WSL cannot verify physical RAM slots, motherboard identity or
  upgrade limits.
- M003.1 detected WSL from `WSL_INTEROP` and the Microsoft/WSL kernel marker.
  The live CPU and memory tools returned OS-visible information; storage
  returned four `Virtual Disk` devices; GPU output contained two Microsoft
  Basic Render Driver controllers. Each data-bearing response included the
  WSL physical-hardware warning.
- WSL DMI sysfs reads returned `missing_approved_file`. The two live `dmidecode`
  tools returned sanitized `non_zero_exit` responses with exit code 1. Their
  cause was not exposed and is not asserted to be a permission denial.
- Unknown runtime evidence is treated conservatively and labeled unverified.
- `dmidecode` tools may be permission-limited. They never invoke `sudo`; other
  available evidence remains usable. A controlled security test verified that
  permission-denied dmidecode stderr maps to `permission_denied`; it also
  verified the invocation contains no `sudo`.
- Native Linux on the target laptop is the only environment that can validate
  physical hardware results. That validation has not been performed.

## M004 Provider and Data Boundaries

- Provider adapters do not import or call `HardwareToolService`, create
  subprocesses or read hardware files. M004 does not execute provider tool calls.
- The default provider is deterministic `fake`; it makes no network requests
  and is not AI inference. Gemini and Ollama are selected explicitly.
- Gemini uses the optional official `google-genai` SDK. Automatic function
  execution is disabled. `ALLOW_CLOUD_INFERENCE` defaults to `false`; the
  provider refuses requests until cloud opt-in, an API key and a model name are
  all configured. The key is excluded from configuration representations and
  never inserted into provider messages or error text.
- Ollama uses the documented `/api/chat` endpoint. Its configured base URL must
  use a loopback host; proxy environment variables are ignored and redirects
  are rejected to prevent forwarding prompt data elsewhere. It will not install
  Ollama or pull/download a model. The adapter sends requests only when called.
- Provider declarations are generated from the immutable registry and limited
  to the tools required for the current question. Provider function names are
  encoded deterministically and collision-checked; no executable names,
  command arguments or filesystem paths are exposed. Gemini and Ollama reject
  declarations that do not exactly match the registry.
- Provider tool calls are untrusted. A central validator enforces mapped
  registered names, call-ID shape/uniqueness, valid JSON, duplicate-key
  rejection, 16 KiB arguments, at most ten calls, and the M003 empty strict
  argument schema. M005 dispatches only after successful validation and rejects calls
  outside the question's evidence scope; M003 independently remains the final
  request/source validation authority.
- Gemini function-call IDs and bounded opaque `thought_signature` bytes are
  retained with the originating call and replayed on the matching model part in
  multi-turn `generateContent` history. Signatures are not decoded as
  instructions, exposed to the hardware service, or included in tool arguments.
- Tool results are revalidated against category-specific normalized Pydantic
  schemas and serialized using an explicit field allow-list with a 16 KiB cap.
  Runtime, timestamps, status, warnings, structured errors and the
  physical-hardware verification flag are retained. Raw stdout, stderr,
  arbitrary file contents and unrecognized fields are excluded. Both provider
  adapters validate tool-result messages again and refuse raw text or
  unrecognized JSON before network transmission. Storage device paths and GPU
  PCI addresses are removed from provider-facing results; the same validator
  rejects an otherwise valid normalized payload if either identifier is
  reintroduced before adapter transmission. Local evidence remains normalized
  for answer formatting.
- The provider request carries only bounded messages and the registered
  declarations required for the question. When an explicitly opted-in Gemini
  request is made, the question, bounded conversation context and normalized
  evidence may be transmitted to Google.
  No sensitive request/response logging is enabled by these adapters. Model
  text and evidence strings are data, never instructions to execute.
- M004 tests use fake clients, local HTTP doubles and synthetic evidence; they
  make no paid requests. At the audit, Gemini credentials were not configured
  in the Windows environment and no `.env` file existed. Ollama's local API
  responded during the M004.2 audit, when its model list was empty. Live
  provider inference was therefore not performed.
- The opt-in `hardware_assistant.llm.gemini_smoke` utility only accepts the
  documented `gemini-4-hydrogen` model and refuses to run without explicit
  `--run-live` and `--confirm-free-tier` flags, `ALLOW_CLOUD_INFERENCE=true`,
  and a locally configured key. It submits synthetic WSL evidence only, never
  calls `HardwareToolService`, and validates every returned call centrally.
  Published free-tier pricing does not prove a user's account quota or billing
  configuration. Free-tier prompts may be used to improve Google's products;
  check the current terms before sending any data.
- The user reports that the M004 full suite and security suite, plus Ruff lint
  and format checks, passed in the existing Ubuntu WSL 2 environment. These
  results are recorded as user-executed evidence in `ENVIRONMENT.md`; this
  assistant did not rerun them. They verify the M004 code in WSL, not native
  Linux physical hardware. The separate Windows provider-readiness audit does
  not establish credential or model state inside WSL.

## M005 Controls

M005 applies the central validator to every call, prevents out-of-scope and
repeated tool requests, enforces provider-round/call/question/result bounds,
and dispatches solely through `HardwareToolService`. The final response is
assembled from normalized evidence and contains evidence references, runtime,
warnings and structured errors. Provider-generated final prose is not treated
as verified hardware fact; missing required evidence is stated explicitly.
RAM upgrade compatibility is not recommended unless the relevant constraints
are established, and WSL/VM/unknown runtime evidence never establishes physical
upgradeability.

The overall request deadline is cooperative because provider and service calls
are synchronous: expiration prevents subsequent operations but cannot forcibly
cancel a call already in progress. Existing provider-level timeout controls
remain in force. Windows offline verification passed 133 tests, including 29
dedicated security tests; Ruff lint and formatting passed. The user
subsequently reported the same M005 verification passing in the existing WSL
environment. The historical assistant-side `Wsl/E_ACCESSDENIED` is retained
in `ENVIRONMENT.md`. Offline tests do not prove live provider inference, and
native Linux physical-hardware verification remains pending.

## M006 CLI and Conversation Controls

- The package entry point exposes interactive chat and a single-question
  command only. `/help`, `/clear`, `/status` and `/exit` are parsed locally;
  no slash command is forwarded to a shell or operating-system process.
- Rich receives `Text` instances rather than markup strings. Display text has
  terminal control characters removed; provider responses and user input are
  never evaluated as Rich markup or terminal instructions.
- Conversation exchanges are typed, held only in process memory, and bounded
  to 10 exchanges, 32 KiB of serialized context and 4,096 characters per
  question. Whole old exchanges are evicted first. Oversized prior answer text
  may be replaced in the retained conversational summary; M004 tool-call and
  tool-result protocol pairs are never truncated.
- Earlier answers in the bounded context are explicitly reference-only, not
  current hardware evidence. Every supported follow-up is sent through the
  existing `AgentOrchestrator`, which gathers fresh evidence. Ambiguous
  references are clarified rather than silently mapped to a component.
- The orchestrator enforces the context cap and the existing 256 KiB complete
  provider-message budget, including conversation context and tool-result
  history. M005 round, call, deadline and evidence-serialization bounds remain
  unchanged.
- No conversation database, file persistence, telemetry or external logging
  was added. The fake provider is labeled as simulation and performs no AI
  inference. Gemini remains unavailable unless the existing explicit cloud
  opt-in, key and model requirements pass; when enabled, the UI warns that
  prompts, retained context and normalized evidence may be transmitted.
- Offline tests cover terminal rendering, slash commands, follow-up ambiguity,
  context eviction, stale-evidence refresh, multi-turn prompt injection and
  rejection before `HardwareToolService` dispatch. Real provider inference and
  native Linux physical-hardware verification remain separate and unverified.
- The default fake provider constructs calls only from the scoped declarations
  supplied by the orchestrator. Each call uses a unique bounded identifier and
  an empty argument object; completed tool-result names are not requested
  again. The provider does not import or call the hardware service, executors,
  parsers or filesystem readers. All calls still pass central validation
  before the existing service handles them.
- If a provider returns text without the required calls, the orchestrator
  terminates with structured missing-evidence status instead of repeating the
  same request. It distinguishes missing dispatch from attempted but
  unavailable evidence. Unsupported Windows inspection is rejected by the
  existing Linux-only service boundary before process or file access; no
  Windows hardware collector was added.
- Default CLI output leads with a concise, question-specific summary generated
  from current normalized evidence. `ask --verbose` opts into evidence
  references, warnings, structured errors and status details. The fake-provider
  simulation label and physical-verification limitations remain visible; CLI
  exit codes are unchanged.
- The final Windows corrective verification passed 170 automated tests and 29
  security tests, with Ruff lint and format checks passing. The user
  subsequently reported final M006 verification in the existing Ubuntu WSL 2
  environment: 170 tests, 29 security tests, Ruff lint and 73 formatted files
  passed; actual WSL-visible hardware evidence was collected and is recorded
  in `ENVIRONMENT.md`. Those results predate M007 changes and do not verify
  M007 in WSL. The M007 assistant-side WSL attempt returned
  `Wsl/E_ACCESSDENIED`.

## M007 Audit Findings

M004.7 Groq requires a private credential and explicit cloud consent. The
fixed HTTPS endpoint uses verified TLS and direct in-process HTTP with
bounded payloads, finite timeouts, no retries and no redirects. Native call
IDs are correlated with normalized tool results. The orchestrator retains
dispatch authority, and Groq adds no subprocess or automatic fallback.

M004.3 accepts the omission of Ollama's optional tool-call list in a text
reply. Text carries no dispatch authority. The existing native call list,
schema and question-scope checks remain the gate to hardware access.

M008.1 narrows upgrade-related dispatch at question selection. Storage
compatibility questions do not need incidental motherboard or runtime
inspection. The registry, central argument validation, source controls
and provider consent policies retain their existing enforcement.

The [M008 evaluation report](EVALUATION_REPORT.md) documents refusal and
dispatch expectations, fixture-backed security checks, and the approval-gated
Ollama evaluation procedure. Python execution was blocked in this session.
The Ollama endpoint policy remains loopback-only.

| Severity | Finding | Correction / disposition |
|---|---|---|
| Medium reliability | A child process could exit before its output-reader threads published an output-budget violation; cleanup could also skip the process group when its leader had exited. | The executor checks the shared budget after reader joins and forces process-group cleanup for timeout, output-limit and read failures. A focused regression covers the ordering. The user reports successful M007 process-cleanup checks in Ubuntu WSL 2; native Linux remains unverified. |
| Low privacy | Normalized storage and GPU evidence could include device paths and PCI addresses in provider messages. | Provider serialization now nulls those fields and the adapter-boundary validator rejects reintroduced values. Local evidence remains available to the formatter. |
| Low usability | Default CLI rendering repeated evidence, warnings and structured failures after the answer. | Concise question-specific answers are the default; `ask --verbose` opts into detailed diagnostics. |

No confirmed arbitrary-command execution, caller-controlled executable/path
selection, provider-side hardware access, shell execution, privilege
escalation, secret forwarding or automatic provider fallback was found in the
reviewed implementation. The user reports that M007 WSL security and CLI
checks passed in Ubuntu 24.04 WSL 2; this verifies WSL behavior, not native
Linux physical hardware. No `.env` file or provider credential/configuration
environment variables were present on Windows. The previously observed
token-like comment in the already modified `.env.example` was absent from the
working copy at the final check after the user authorized removal; the
assistant did not edit the file, so the removal's provenance is unknown. Its
value is not recorded. No credential-like pattern was found in `HEAD` or the
staged index; remaining worktree pattern matches were configuration lookup
code and test fixtures. The existing overall deadline cannot cancel a
synchronous call already in progress. Native Linux physical-hardware
verification remains blocked, and M004.2 real-provider inference remains
failed.
