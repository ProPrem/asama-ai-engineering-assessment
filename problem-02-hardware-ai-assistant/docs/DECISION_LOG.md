# Decision Log

## D-001: Current Workspace Is the Master Project

The workspace `C:\AssamaAssesment` is not inside an existing Git repository and
does not contain an existing `AI-Engineering-Assignment` directory. It will be
used as the master project, avoiding an unnecessary nested directory.

## D-002: Python 3.11

Python 3.11.9 is installed and is within the proposed supported range of 3.11 and
3.12.

## D-003: WSL Is Not Available

WSL is not installed, so no Linux hardware inspection or native smoke execution
can be performed during M001. No Windows features or system-level dependencies
were changed.

## D-004: Development Dependencies Deferred During M001

The M001 host audit found Pytest, Ruff, Rich and Typer absent. Dependencies were
declared in `pyproject.toml` but not installed during M001.

## D-005: Package Entry Point Is a Placeholder

`__main__.py` prints an M001 status message instead of presenting a fake chat
interface or executing hardware commands.

## D-006: Secret Handling

`.env` remains ignored and `.env.example` remains tracked. No credentials are
stored in source or documentation.

## D-007: Separate Required and Derived Functional Requirements

The four explicit functional requirements remain FR-01 through FR-04.
Hardware-information categories from the assignment examples are retained as
derived FR-05, with category-level test traceability, to avoid presenting
proposed scope as an official assessment requirement.

## D-008: Defer Live Inspection Until the Security Boundary Exists

M002 is limited to schemas, pure parsers, declarative source definitions and
fixture-driven tests. It must not add unrestricted process execution. Live
inspection is gated on implementation and verification of M003's secure
executor, trusted executable resolution, argument validation and allow-listed
tool registry.

## D-009: Separate Windows, WSL and Native Linux Evidence

Windows observations are host-development facts only. WSL 2 is suitable for
Linux-oriented development and testing but may expose virtual or incomplete
hardware. Native Linux physical-hardware validation remains required for claims
about the actual laptop, or must be disclosed as unavailable.

## D-010: WSL Distribution Identifier and Installation Boundary

Microsoft's WSL distribution manifest lists `Ubuntu-24.04`. Local WSL status
reported WSL absent. First-time WSL installation is left to the user in an
administrator PowerShell, with a restart if Windows requests one. Optional
feature and firmware virtualization states were not verified.

## D-011: M001.1 Environment Setup Required User-Enabled Access

The first local PowerShell attempts were blocked while sandbox local network
access was disabled. After the user enabled access, M001.1 created `.venv`,
installed only declared dependencies and ran the requested checks. No system
features, drivers or models were changed.

## D-012: Do Not Treat the Selected System Interpreter as the Project Environment

The VS Code Python environment inspector reported system packages even though a
previous host audit found several missing. Their system-level provenance is
unknown in this shared environment. M001.1 therefore created and selected the
project-local `.venv` explicitly; dependency installation and test evidence
below refer to that venv, not the system interpreter.

## D-013: Test Discovery Did Not Execute the Smoke Test

The VS Code test runner initially found no test items matching
`tests/unit/test_package_smoke.py` and reported that the request was not
validated. The configured project-local Pytest command was subsequently run
directly and passed the existing smoke test.

## D-014: Keep M002 Pure and Fixture-Driven

M002 parsers accept caller-supplied text or validated models only. They do not
read hardware paths, execute commands or collect live system information.
Synthetic Linux-output fixtures keep Windows development useful without
misrepresenting it as Linux or physical-hardware validation.

## D-015: Keep Hardware Classifications Evidence-Based

Storage classification requires positive device-type/transport evidence; a
non-rotational flag alone never implies NVMe. Runtime classification reports
unknown unless positive WSL/VM markers or explicit native-Linux confirmation are
provided. No parser claims that physical hardware has been verified.

## D-016: Keep Source Definitions Declarative

M002 records fixed executable arguments and approved file paths in immutable
source definitions. They are metadata, not an execution registry; M003 owns the
secure executor, trusted executable resolution, argument validation and tool
registry.

## D-017: Centralize M003 Hardware Inspection

M003 adds ten immutable registered tools that reuse the nine M002 source
definitions. Every request has an empty strict argument object; callers cannot
choose executables, arguments or paths. The only process-creation module is the
secure executor. Fixed procfs/sysfs access is handled by a separate restricted
reader. This keeps future LLM tool selection inside a small read-only boundary.

## D-018: Bound and Sanitize OS Evidence

Command output and fixed-file reads are bounded during collection, not only
truncated afterward. Child processes receive a minimal controlled environment,
fixed working directory and no interactive input. Permission, timeout,
unavailable and malformed results remain structured; raw stderr and unique
hardware identifiers are not returned as evidence. No automatic sudo,
elevation, retry or alternative command is permitted.

## D-019: Treat WSL as Incomplete Runtime Evidence

M003 rejects live Linux inspection on Windows. WSL and VM results remain
explicitly virtualized/incomplete and cannot verify physical RAM slots,
motherboard details or upgrade limits. The Windows test suite uses synthetic
fixtures and controlled doubles. M003.1 also exercised all registered tools in
Ubuntu 24.04 WSL 2; this remains virtualized evidence. Native Linux
physical-hardware verification remains outstanding and must be completed or
disclosed before final physical hardware claims.

## D-020: Verify the Secure Tool Service in WSL

M003.1 used the existing `~/hardware-assistant-venv` (Python 3.12.3) and ran
all ten registered tool requests through `HardwareToolService`. CPU and
OS-visible memory parsed; storage was classified as virtual; GPU evidence
identified Microsoft Basic Render Driver; RAM and firmware information remained
unavailable or failed with sanitized errors. Every result was classified as
WSL and data-bearing results carried a physical-hardware warning. No sudo,
system package installation or direct hardware command was used for the
registered-tool verification.

## D-021: Preserve Cross-Platform Git Line Endings

The WSL Git environment had no `core.autocrlf` value and treated CRLF checkout
bytes as trailing whitespace/modified files. M003.1 used the per-command
`git -c core.autocrlf=true` option for status and `diff --check`; it did not
change repository or global Git configuration and did not normalize files.

## D-022: Keep M004 Providers Behind the M003 Boundary

M004 defines typed provider contracts and adapters only. Provider responses are
untrusted until central validation maps them to the immutable ten-tool registry
and revalidates the empty M003 argument schema. Adapters cannot invoke
`HardwareToolService`, create subprocesses or read hardware sources. M005 owns
validated dispatch and the agent loop.

## D-023: Default Offline, Explicit Cloud Opt-In, Loopback-Only Ollama

The default provider is deterministic `fake` and clearly labels simulated
output. Gemini inference requires an explicit model, `GEMINI_API_KEY`, and
`ALLOW_CLOUD_INFERENCE=true`; automatic function execution and fallback are
disabled. The optional official `google-genai` dependency is constrained to
major version 3 (`>=3,<4`); version 3.9.0's function declaration, tool-result,
timeout and disabled automatic execution models were checked offline.

Ollama uses its documented local `/api/chat` interface, no SDK dependency,
loopback-only endpoint validation, no inherited proxies and no redirects. The
adapter never installs Ollama or pulls a model. These limits prevent a
configurable endpoint from silently becoming a remote/cloud data-transfer path.

## D-024: No Live Provider Inference in M004

The Windows environment had no `GEMINI_API_KEY`, `GOOGLE_API_KEY`,
`LLM_PROVIDER`, `LLM_MODEL` or `OLLAMA_BASE_URL` variables, and no `.env` file.
Ollama's local API responded but reported zero installed models. Gemini tests
used injected fake clients; Ollama tests used local HTTP doubles. No paid
requests, live Gemini requests or model downloads were made. Live inference is
not verified.

## D-025: Do Not Normalize Line Endings as Part of M004

WSL Git previously treated Windows CRLF checkout bytes as changes when
`core.autocrlf` was unset; the per-command `core.autocrlf=true` check avoided
false positives. No `.gitattributes` file or line-ending normalization was
added. Recommended follow-up: agree on a repository-wide LF policy, then add a
repository-root `.gitattributes` for source, TOML and Markdown text files and
review the resulting diff before any normalization commit.

## D-026: Record User-Executed M004 WSL Verification

On 2026-12-13 the user reported running the M004 verification commands in the
existing Ubuntu WSL 2 environment and supplied these results: Python 3.12.3;
100 tests passed in 4.92 seconds; 29 security tests passed in 3.11 seconds;
Ruff lint reported `All checks passed!`; Ruff format reported `61 files already
formatted`. These results are recorded as user-provided execution evidence,
not as commands independently run in this Windows assistant session. The
earlier `Wsl/E_ACCESSDENIED` denial is retained as historical context, but no
longer blocks M004 Linux verification. No WSL reinstall or venv recreation was
performed.

## D-027: Keep Real-Provider Readiness Separate from Test Verification

The current Windows host has no Gemini API-key variables, provider/model
configuration, cloud opt-in or `.env` file. Its installed `google-genai` SDK is
version 3.9.0. Its local Ollama API responds but lists zero models. These
presence-only checks disclose no secrets and apply only to Windows; the WSL
provider configuration was not inspected. No model was downloaded and no live
LLM inference was performed. Live provider inference and native Linux
physical-hardware verification remain pending.

## D-028: Preserve Gemini Function-Call Thought Signatures

The installed `google-genai` 3.9.0 `types.Part` model exposes an optional
opaque `thought_signature` byte field. Gemini `generateContent` documentation
allows signatures on function-call parts; reconstructing the conversation
without that metadata risks breaking subsequent model turns. M004.2 therefore
retains a bounded signature with each normalized call and replays it on the
corresponding part together with its original function-call ID. It is not
passed to the hardware service. Regression tests cover bytes, base64-encoded
SDK-style mappings, matching function results and malformed/oversized values.
The API reference documents `MISSING_THOUGHT_SIGNATURE` as a possible
candidate finish reason, confirming that dropping the field can break a later
turn.

## D-029: Gate Real Gemini Smoke Tests

The opt-in smoke utility uses the published free-tier `gemini-4-hydrogen`
model, synthetic WSL CPU evidence and structured unavailable memory evidence.
It requires explicit live-request and free-tier confirmation flags plus
existing cloud opt-in configuration; it never automatically dispatches tools.
Official public documentation currently lists function calling and free-tier
input/output for this model, but account-specific availability, quota and
billing configuration cannot be established offline. The user later approved
the smoke run and confirmed free-tier/no-paid-billing status and private WSL
key handling. The assistant-side WSL launch was denied by the sandbox; the user
then ran it in Ubuntu. Client initialization passed, but the first provider
generation was rejected with HTTP 400. The normalized message is
`Gemini rejected the request (HTTP 400).`; the underlying provider detail is
intentionally not exposed, so the specific cause is undetermined. No successful
response or tool dispatch occurred. After separate approval, a no-tools text
control request returned no visible `response.text`; no finish/block metadata
was captured. A subsequent metadata-only text request was rejected with HTTP
503 before response metadata was available. These results establish no
successful inference and do not determine the earlier rejection's cause.
Credentials must be entered locally, never in chat. Any further live request
requires renewed explicit approval.

## D-030: Reclassify ENG-07 as a Proposed Requirement

Treating provider output as untrusted and denying the provider direct OS access
is a sound project security requirement, but it is not stated as a separate
company-provided assignment requirement. It is now PR-13 under proposed
engineering requirements, with its M004/M005 test trace retained.

## D-031: Keep M005 Answers Deterministically Evidence-Grounded

The M005 response formatter builds user-facing hardware statements directly
from normalized evidence and attaches evidence references and limitations.
Provider prose is not displayed as verified hardware facts because the current
contracts do not provide application-side semantic proof that every model
claim is supported. Provider responses still control the bounded tool loop;
they are not trusted as the final factual answer. Missing evidence is reported,
not inferred. This deliberately favors correctness over model-generated
wording until a separate claim-verification design is approved.

## D-032: Scope Provider Tools to the Question

The orchestrator sends only the registry-generated declarations required for
the current question. Gemini and Ollama adapters validate each declaration
against the immutable registry and use only that request's set. The central
tool-call validator remains mandatory, and the orchestrator rejects even
registered tools outside the question's evidence scope before dispatch. All
approved calls continue through the existing `HardwareToolService`; no second
execution path is introduced.

## D-033: Bound M005 Requests Without Weakening Provider Controls

M005 uses proposed defaults of five provider rounds, ten total tool calls,
4,096 question characters, the existing 16 KiB per-result serializer limit
and a 120-second monotonic overall deadline. Identical tool/argument requests
are rejected. Because the provider interface is synchronous, deadline checks
stop new work between provider/service calls but cannot forcibly cancel an
operation already in progress; provider adapters retain their own configured
timeouts. No automatic provider fallback is permitted.

## D-034: Keep M004.2 and M005 Verification Separate

The user-reported Gemini smoke attempts ended in HTTP 400, an empty text
response and HTTP 503; no successful inference occurred. M004.2 remains FAIL.
M005 development is provider-independent and must not be blocked by that
external failure, but offline fake-provider tests do not establish live AI
inference. No further cloud request or Ollama model download is authorized
without separate user approval. Older WSL/Linux results apply only to the
revision actually tested and are not retroactively attributed to M005; the
user later supplied a separate successful WSL verification for M005.

## D-035: Record M005 WSL Results as User-Executed Evidence

The user reports that the existing Ubuntu WSL 2 environment ran M005 with
Python 3.12.3, 133 passing tests, 29 passing security tests, clean Ruff lint,
68 formatted files and staged/unstaged diff checks without whitespace errors.
Record M005 WSL verification as PASS, label the evidence user-executed, and
preserve the earlier assistant-side `Wsl/E_ACCESSDENIED` history. Do not
reinstall WSL or recreate the Linux venv. The existing `.env.example`
LF-to-CRLF warning is non-blocking. These results do not establish live Gemini
inference or native Linux physical hardware.

## D-036: Keep M006 Context Reference-Only and In Memory

M006 stores no conversation data on disk. A bounded set of complete
user/assistant exchanges is passed to the existing `AgentOrchestrator` only as
untrusted reference context. It may resolve a follow-up, but it is never
reused as current hardware evidence; every supported hardware follow-up
collects fresh normalized evidence. Ambiguous references prompt for
clarification. Context size is capped independently and remains inside the
existing provider-message budget. Slash commands are application-only and
never reach an operating-system command path. Cloud transfer remains guarded
by the existing explicit Gemini opt-in.

## D-037: Make the Default Fake Provider Exercise the Registered Tool Flow

The user-reported production CLI failure was reproduced before the fix:
`create_provider()` returned `FakeProvider()` with no configured responses,
whose default output was text-only. `AgentOrchestrator` therefore received no
tool call, repeatedly asked for missing evidence, and ended at the provider
round limit without dispatching a tool. Existing CLI integration tests replaced
the provider factory with scripted fake responses, so they did not exercise
this factory-created default path.

Keep the fake provider offline and deterministic, but generate empty-argument
calls from the exact scoped declarations in `ProviderRequest`. Use unique call
IDs, recognize completed tool-result messages and return a generic simulation
completion message. The fake provider must not contain hardware facts or
execute tools. The orchestrator still validates all calls and dispatches only
through `HardwareToolService`. A text response with missing required evidence
now terminates immediately; the response distinguishes an un-dispatched tool
from an attempted inspection whose normalized evidence is unavailable.

The existing service remains Linux-only. On Windows, it returns an actionable
Linux/WSL 2 runtime error before command or file access, and physical hardware
verification stays `not_assessed` when the runtime is unknown.

The user reports that the pre-correction Ubuntu M006 run passed 159 tests,
29 security tests and Ruff checks, but the real CLI CPU question failed with
`provider_round_limit` and no evidence. The corrective regression now passes
on Windows with the production CLI and provider factory plus a controlled
hardware-service fixture. The assistant-side post-correction WSL attempt
returned `Wsl/E_ACCESSDENIED`; the user later ran the corrected production
application in the existing Ubuntu WSL 2 environment and reported successful
hardware evidence and interactive behavior. That user-executed result is
recorded in D-038 and `ENVIRONMENT.md`. No new Gemini calls, model downloads,
staging, commits or pushes were part of the correction.

## D-038: Record Final M006 WSL Results as User-Executed Evidence

The user reports final corrected M006 checks in the existing Ubuntu WSL 2
environment: Python 3.12.3, 170 full-suite tests passed in 2.66 seconds, 29
security tests passed in 0.85 seconds, Ruff lint passed, 73 files were already
formatted, and no Git whitespace errors were displayed. The existing
`.env.example` LF-to-CRLF warning remains.

The user also reports WSL-visible CPU evidence (AMD Ryzen 5 5500H with Radeon
Graphics, x86_64, 4 WSL-reported cores and 8 logical processors), OS-visible
memory (2.77 GiB total and 2.28 GiB available at inspection time), four virtual
storage devices, two Microsoft Basic Render Driver controllers, and runtime
`wsl2`. Physical RAM, motherboard, BIOS and SMBIOS results remained structured
unavailable; physical hardware remains unverified. CPU/RAM contextual
follow-ups worked; `/status` showed 8/10 exchanges and 6419/32768 context bytes;
`/clear` cleared context and the next ambiguous CPU follow-up requested
clarification.

Treat M006 post-correction WSL verification as PASS based on the user's actual
run. These results predate M007 code changes and do not establish M007 WSL
verification, native Linux physical hardware, or real-provider inference.

## D-039: Focus M007 on Confirmed Reliability, Privacy and Presentation Issues

M007 makes a narrow set of corrections: check subprocess output-limit/read
failures after reader threads finish and clean the process group even if its
leader has exited; remove storage device paths and GPU PCI addresses from
provider-facing normalized evidence and reject reintroduced values; and lead
with concise evidence-based answers while retaining `ask --verbose` for
diagnostics. The provider remains unable to execute hardware directly, all
calls still pass the central validator and `HardwareToolService`, and no
Windows collector, fallback provider, dependency or elevation path was added.

Concise default presentation and diagnostic verbosity are proposed engineering
decisions, not new company-provided requirements. The overall request deadline
remains cooperative across synchronous operations. Synthetic Linux fixtures
and controlled Windows regressions do not establish distribution-wide
compatibility or native Linux behavior. The assistant-side M007 WSL launch
initially returned `Wsl/E_ACCESSDENIED`; the user later completed the checks in
the existing Ubuntu environment and supplied the results in D-040. Native
Linux validation is BLOCKED. M004.2 real-provider verification remains FAIL,
and no new provider request or model download was made.

## D-040: Close M007 with User-Executed WSL Evidence

The subsequent [M008 evaluation record](EVALUATION_REPORT.md) preserves this
user-executed result as the baseline. M008 uses declarative question cases
and existing controlled regressions. Real-model readiness requires native
provider responses and remains independently gated.

The user reports post-M007 Ubuntu WSL 2 verification using Python 3.12.3:
176 full-suite tests passed in 5.90 seconds, 30 security tests passed in 1.71
seconds, the output-limit/process-group cleanup regression passed, Ruff lint
and format passed with `--no-cache` (73 files formatted), and staged/unstaged
Git diff checks showed no whitespace errors.

The production CLI returned WSL-visible CPU (AMD Ryzen 5 5500H with Radeon
Graphics), OS-visible memory (2.77 GiB), and two Microsoft Basic Render Driver
controllers. It correctly limited the RAM-upgrade answer because physical
slots and maximum capacity cannot be verified from WSL. Verbose mode displayed
evidence references, warnings, runtime and physical-verification status; the
offline simulation label remained visible. Attribute these results to the
user, not assistant execution. M007 WSL and production CLI checks are PASS.

The user authorized removal of a token-like comment previously noticed in the
modified `.env.example`. By the final recheck it was no longer present in the
working copy; the assistant did not make that edit, so its removal provenance
is unknown. Its value is not recorded. No credential-like pattern was found
in `HEAD` or the staged index; the remaining worktree pattern matches were
configuration lookup code and test fixtures, and no `.env` or active provider
credential was identified.

M007 acceptance is PASS for its authorized implementation and verification
scope. Native Linux physical-hardware verification remains BLOCKED, and
M004.2 real-provider verification remains FAIL. Neither is represented as
passed by the WSL or offline results.

## D-041: Close the M008.1 Offline Correction Scope

Keep the original 54/57 baseline and rerun the existing expectations after
correcting production routing and answers. Windows and Ubuntu WSL 2 both
passed all 57 scenarios with zero out-of-scope dispatches. Actual model tool
calling and native Linux physical-hardware verification retain their existing
status. M009 awaits separate approval.

## D-042: Preserve Ollama's Optional Tool-Call Field

Allow a text response to omit `message.tool_calls`. If Ollama supplies the
field, existing list and item validation still applies. A separate
[M004.3 evaluation](EVALUATION_REPORT.md#m0043-real-local-ollama) records
actual native calls, dispatch and continuation only when observed.

## D-043: Close live WSL verification and prepare Problem 2 submission

Close M004.8 after the user-reported available-memory retest completed
through Groq. Preserve the original HTTP 400 without assigning a root
cause. Treat FR-02 as live verified on WSL and keep native Linux physical
verification deferred. M009 completes documentation and submission
preparation. Publication is a separate Git action requiring approval.
