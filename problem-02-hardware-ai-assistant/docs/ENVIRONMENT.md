# Environment Audit

## Audit Date

The user reported M004.8 PASS in the existing Ubuntu 24.04 WSL 2 environment.
The live Groq memory retest completed with two provider rounds and one
dispatch, reporting 2.26 GiB available and 2.77 GiB total OS-visible memory.
See the [live results](EVALUATION_REPORT.md#user-run-m0048-production-evidence).
Native Linux physical verification is deferred.

M004.7 used the HTTPX HTTP/2 extra in the existing Windows and Ubuntu venvs.
The separate Ubuntu process did not inherit the user's interactive Groq key.
Live hardware questions require consent for Groq data transfer and free-plan
access.

See the [M004.3 audit](EVALUATION_REPORT.md#m0043-real-local-ollama) for the current
Ubuntu mirrored loopback connection to Windows Ollama 0.40.21 and the
installed `qwen2.5:1.5b` model. At the earlier M008 baseline the model
inventory was empty, the Windows venv base Python was unavailable, and assistant
WSL access returned `Wsl/E_ACCESSDENIED`. The user subsequently reported
176 Ubuntu tests, 30 security tests, 54 CLI/orchestrator tests, Ruff lint and
format, and a production fake-provider CPU CLI check all passed. The evaluation
matrix later completed with 54 passes and three failures. M008.1 corrected
those failures. Approved execution accessed the existing Windows Python 3.11.9
and Ubuntu Python 3.12.3 environments. No repair was needed. See the
[corrected evaluation](EVALUATION_REPORT.md#m0081-corrected-evaluation) for
post-correction tests and historical loopback Ollama readiness.

2026-12-12

## Host

- OS: Microsoft Windows 11 Home Single Language
- OS build: 26200
- Architecture: 64-bit
- Visible RAM: approximately 6,139,972 KB (about 6 GiB)

## Toolchain

- Python: 3.11.9
- pip: 26.1.2
- Git: 2.51.2.windows.1
- WSL at M001.1: not installed
- WSL at M003.1: Ubuntu 24.04.5 LTS, WSL 2, Running
- Linux development Python: 3.12.3 in `~/hardware-assistant-venv`
- Project `.venv`: created with Python 3.11.9; declared runtime and dev dependencies installed

## Hardware Visible to the Host

- CPU: AMD Ryzen 5 5500H with Radeon Graphics
- Logical processors: 8
- Physical cores reported: 4
- NVIDIA GPU: NVIDIA GeForce RTX 2050
- AMD GPU: AMD Radeon(TM) Graphics
- Disk C: 50.5 GB free, approximately 427.9 GB used

These values are host-Windows observations, not evidence from a native Linux
runtime. They must not be presented as final target-application hardware data.

### NVIDIA Driver Query

`nvidia-smi` is available. The host query reported:

- GPU: NVIDIA GeForce RTX 2050
- Driver: 555.99
- Total VRAM: 4096 MiB
- Available VRAM at query time: 3965 MiB
- Driver-reported CUDA compatibility: 12.5

This is a Windows-driver compatibility report. It does not mean that the CUDA
toolkit is installed, nor does it validate Linux or WSL GPU behavior.

## WSL Readiness (M001.1 Historical Record)

- Windows 11 build 26200 meets Microsoft's documented Windows version requirement
  for WSL 2.
- `wsl --status` reports that WSL is not installed.
- `wsl --list --online` cannot show local results until WSL is installed.
- Microsoft's WSL distribution manifest lists `Ubuntu-24.04` as a valid
  distribution identifier.
- `Get-WindowsOptionalFeature -Online` returned “The requested operation requires
  elevation” for both `Microsoft-Windows-Subsystem-Linux` and
  `VirtualMachinePlatform`.
- The processor virtualization CIM query returned “Access to a CIM resource was
  not available to the client.” Firmware virtualization readiness is therefore
  unknown; do not assume it is enabled.
- Microsoft's installation instructions require an administrator PowerShell
  window for first-time WSL installation and a Windows restart when prompted.

The user may run the following in an administrator PowerShell:

```powershell
wsl --install -d Ubuntu-24.04
```

Restart Windows if the installer requests it. After installation, verify with:

```powershell
wsl --status
wsl --list --verbose
```

If installation reports that virtualization is unavailable, check Windows
Task Manager's CPU page for virtualization status and enable hardware
virtualization in firmware settings only with the user's approval. WSL's virtual
hardware must never be treated as complete physical laptop information.

## Runtime Boundaries

- **Windows host development:** Suitable for Python packaging, documentation,
  unit tests and static checks. Windows observations do not validate Linux
  hardware inspection.
- **WSL Linux development/testing:** Useful for Linux parsers and command behavior
  in a Linux environment. WSL 2 runs in a VM and may expose virtualized or
  incomplete CPU, memory, GPU, firmware, motherboard and slot information.
- **Native Linux physical-hardware validation:** Required before claiming that
  hardware results represent the physical laptop. If unavailable, record it as a
  final verification limitation.

## Existing Project State

Before initialization, the workspace contained `.vscode/settings.json` and was
not inside a Git repository.

## Project-Local Dependencies

The project-local `.venv` uses Python 3.11.9. `pip install -e ".[dev]"` installed
the declared dependencies:

- Pydantic 2.14.4
- Rich 13.9.4
- Typer 0.29.3
- Pytest 8.4.2
- Ruff 0.17.7
- venv pip bootstrap version: 24.0

The project is installed editable as `hardware-assistant 0.1.0`. These packages
are confined to `.venv`; no system Python packages, GPU drivers or AI model
weights were installed by M001.1.

An earlier VS Code environment inspection reported these packages in the
selected system interpreter despite a prior host audit reporting them missing.
Their prior system-environment provenance remains unknown; the M001.1 install
and subsequent checks explicitly used `.venv`.

The existing VS Code test discovery runner did not find matching test items, so
the configured project-local Pytest command was run directly instead and passed.

## M001.1 Limitations (Historical)

At M001.1, WSL was not available, so no Linux command behavior or WSL
virtualization could be audited. Windows optional-feature and firmware
virtualization readiness also remained unverified because read-only queries
required elevation or were unavailable to the client. No system-level changes
were made.

## M002 Parser Validation

M002 was validated on the Windows host using synthetic Linux command-output
fixtures only. At that time WSL was absent. The project-local Python 3.11 environment reported `16 passed`
for Pytest, `All checks passed!` for Ruff lint, and `39 files already formatted`
for Ruff format verification (exit code 0 for each). No Linux command was run to
collect hardware information. Native Linux physical-hardware validation
remains a final requirement or a disclosed limitation.

## M003 Secure Boundary Verification

The initial M003 verification used Windows, synthetic output and controlled
doubles. WSL access was initially blocked by terminal sandboxing. After the user
disabled terminal sandboxing, WSL became accessible and M003.1 verified live
registered-tool execution. No WSL installation, Windows feature change, driver
change, system package installation, or model download was performed.

### M003 Verification Record

Project-local verification on Windows during M003:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m pytest tests\security -v
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
git diff --check
```

| Command | Actual result | Exit |
|---|---|---:|
| `.\.venv\Scripts\python.exe -m pytest -q` | `50 passed in 1.16s` | 0 |
| `.\.venv\Scripts\python.exe -m pytest tests\security -v` | `23 passed in 0.97s` | 0 |
| `.\.venv\Scripts\python.exe -m ruff check .` | `All checks passed!` | 0 |
| `.\.venv\Scripts\python.exe -m ruff format --check .` | `50 files already formatted` | 0 |
| `git diff --check` | No whitespace errors | 0 |

These are fixture- and mock-based Windows results. M003.1 subsequently verified
live Linux behavior in WSL as recorded below.

## M003.1 WSL Live Verification

### Environment

- Distribution: `Ubuntu 24.04.5 LTS` (`VERSION_ID=24.04`)
- WSL state/version: `Ubuntu-24.04 Running 2`
- Kernel: `6.18.58.1-microsoft-standard-WSL2`
- Linux project path: `/mnt/c/AssamaAssesment/problem-02-hardware-ai-assistant`
- Requested virtual environment: `~/hardware-assistant-venv`
- Python: `3.12.3`; its resolved interpreter is `/usr/bin/python3.12`
- `WSL_INTEROP` was present.

The existing Linux environment was used; it was not recreated and no system
packages were installed.

### Test and Static-Check Results

| Linux command | Actual result | Exit |
|---|---|---:|
| `~/hardware-assistant-venv/bin/python -m pytest -q` | `51 passed in 2.17s` | 0 |
| `~/hardware-assistant-venv/bin/python -m pytest tests/security -v` | `24 passed in 1.05s` | 0 |
| `~/hardware-assistant-venv/bin/python -m ruff check .` | `All checks passed!` | 0 |
| `~/hardware-assistant-venv/bin/python -m ruff format --check .` | `50 files already formatted` | 0 |
| `git -c core.autocrlf=true diff --check` | No whitespace errors | 0 |

The WSL Git configuration had `core.autocrlf` unset while the checkout contains
CRLF files. Plain WSL `git diff --check` therefore reported CR characters as
trailing whitespace, and plain WSL `git status` showed line-ending-only changes
across the checkout. Using the per-command `core.autocrlf=true` setting produced
the expected M003 worktree status and a clean diff check; no Git configuration
or file line endings were changed.

### Live Registered Tool Results

All ten requests were made through `HardwareToolService` and its secure
executor/restricted reader. Every response was a normalized Pydantic evidence
object with runtime `wsl2`; no raw command output was returned. Data-bearing
responses were partial and carried the WSL warning that physical hardware is
unverified.

| Registered tool | Result |
|---|---|
| `hardware.cpu.inspect` | Partial; AMD Ryzen 5 5500H, 4 physical cores and 8 logical processors reported by WSL. WSL warning present. |
| `hardware.memory.inspect` | Partial; OS-visible total `2,973,409,280` bytes and available `2,468,913,152` bytes. Not physical-DIMM verification. |
| `hardware.memory.proc_inspect` | Partial; `/proc/meminfo` parsed successfully; OS-visible total `2,973,409,280` bytes. |
| `hardware.ram.inspect` | Unavailable; sanitized `non_zero_exit`, exit code 1. No sudo used. |
| `hardware.storage.inspect` | Partial; four devices reported as `Virtual Disk`, classified as virtual devices. No physical-disk/NVMe claim. |
| `hardware.gpu.inspect` | Partial; two Microsoft Basic Render Driver 3D controllers reported. This does not verify the physical NVIDIA/AMD laptop GPUs. |
| `hardware.motherboard.inspect` | Unavailable; `missing_approved_file` for WSL DMI sysfs paths. |
| `hardware.bios.inspect` | Unavailable; `missing_approved_file` for WSL DMI sysfs paths. |
| `hardware.firmware.smbios_inspect` | Unavailable; sanitized `non_zero_exit`, exit code 1. No sudo used. |
| `hardware.runtime.inspect` | Partial; detected `wsl2`; `physical_hardware_verified=false`; supporting evidence included `WSL_INTEROP` and the Microsoft/WSL kernel marker. |

The two `dmidecode` tools returned exit code 1 and were classified as
`non_zero_exit`, not `permission_denied`; their underlying cause was not exposed
by the sanitized API and is not claimed to be a confirmed permission failure.
The security suite separately verified that permission-denied dmidecode output
maps to `permission_denied` and that the fixed invocation contains no `sudo`.
No automatic elevation was used.

### Boundaries

This verifies the executor and fixed-file reader in WSL, not native Linux
physical hardware. WSL memory, GPU, and storage data are virtualized or
OS-visible evidence only; RAM slots, physical motherboard/BIOS details, actual
physical GPU identity, and upgrade limits remain unverified. Native Linux
physical-hardware validation remains pending.

## M004 Provider Contract Verification

### Provider Configuration Audit

The Windows project environment was checked without printing values:

- `GEMINI_API_KEY`, `GOOGLE_API_KEY`, `LLM_PROVIDER`, `LLM_MODEL`, and
  `OLLAMA_BASE_URL` environment variables: absent.
- Project `.env` file: absent; `.env` and `.venv` are Git-ignored.
- `.env.example`: available for tracking and contains placeholders/defaults only.
- Local Ollama `/api/version`: responded.
- Local Ollama `/api/tags`: `OLLAMA_MODEL_COUNT=0`; no model is configured.
- The project venv contains optional `google-genai` version `3.9.0`.
- An Ollama executable and local API service were already available on the
  Windows host; neither was installed as part of M004.
- Offline SDK type checks accepted 10 generated function declarations,
  `automatic_function_calling.disable=true`, a 7500 ms timeout and one
  function-result part. No API request was sent.

The official SDK 3.x (`google-genai>=3,<4`) is an optional dependency group.
Ollama uses Python's standard-library HTTP client; no Ollama SDK was installed.
No system software, model weights, paid service or credential was installed or
used by M004.

### M004 Windows Verification

Commands were run from
`C:\AssamaAssesment\problem-02-hardware-ai-assistant` using the existing
Python 3.11.9 project venv:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m pytest tests\security -v
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
git -c core.autocrlf=true diff --check
```

| Command | Actual result | Exit |
|---|---|---:|
| `.\.venv\Scripts\python.exe -m pytest -q` | `100 passed in 3.15s` | 0 |
| `.\.venv\Scripts\python.exe -m pytest tests\security -v` | `29 passed in 2.06s` | 0 |
| M004 unit/integration/security selectors | `49 passed in 0.79s` | 0 |
| `.\.venv\Scripts\python.exe -m ruff check .` | `All checks passed!` | 0 |
| `.\.venv\Scripts\python.exe -m ruff format --check .` | `61 files already formatted` | 0 |
| `git -c core.autocrlf=true diff --check` | No whitespace errors | 0 |

The final full suite and the targeted M004 selector run were completed after
the evidence-boundary tests were added.

### M004 Provider and Security Results

- Fake provider: offline deterministic text, configured function calls,
  multiple calls, malformed response and structured simulated timeout/failure.
  The default fake output explicitly states that no AI inference was performed.
- Gemini: mocked native multiple-function-call responses and function-result
  requests passed. Automatic execution was observed disabled. Authentication,
  quota, rate limit, service and timeout errors map to sanitized structures.
  Installed SDK models accepted the adapter's tool declaration and timeout
  shapes offline. No live request was made.
- Ollama: mocked native calls, tool-result messages, missing model,
  unsupported tool calling, timeout, connection failure, oversized response,
  malformed JSON and redirect refusal passed. The local service had no models,
  so live inference was not run.
- Security: unknown tools, command/path injection, arbitrary file/command
  arguments, duplicate JSON keys/IDs, oversized arguments and excessive calls
  are rejected before a hardware service spy is called. Invalid prior Ollama
  tool history is rejected before HTTP.
- Evidence serialization: category-specific normalized Pydantic schemas are
  checked; data-bearing WSL evidence stays partial and retains its warning,
  timestamp and `physical_hardware_verified=false`; unavailable evidence
  retains its structured error. Raw command output and unknown data fields are
  rejected; serialized output is limited to 16 KiB.
- Both Gemini and Ollama adapters revalidate every tool-result message before
  sending it and reject raw text, duplicate-key JSON, mismatched registered
  tool IDs/source categories, unrecognized fields or oversized payloads.

### M004 Linux Verification — User-Provided Evidence

On 2026-12-13, the user reported running M004 verification directly in the
existing Ubuntu WSL 2 environment. The reported project and interpreter paths
were:

- Project: `/mnt/c/AssamaAssesment/problem-02-hardware-ai-assistant`
- Existing venv: `~/hardware-assistant-venv`
- Python: `3.12.3`

| User-reported check | Actual reported result |
|---|---|
| Full Pytest suite | `100 passed in 4.92s` |
| Security suite | `29 passed in 3.11s` |
| Ruff lint | `All checks passed!` |
| Ruff format | `61 files already formatted` |

These are actual results supplied by the user after running the checks. They
were not re-executed from this Windows session, and no exit codes or raw command
transcripts were supplied. The existing Linux venv was not recreated and WSL
was not reinstalled.

An earlier attempt from this assistant session was blocked by the sandbox with
`Wsl/E_ACCESSDENIED`; that is retained here as history. The user subsequently
completed the Linux checks in Ubuntu, resolving the M004 Linux test blocker.

### M004.1 Provider Readiness Audit

The following checks were performed on the current Windows host on 2026-12-13;
presence-only checks were used and no credential values were read or printed:

| Item | Result |
|---|---|
| `GEMINI_API_KEY`, `GOOGLE_API_KEY` environment variables | Absent |
| `LLM_PROVIDER`, `LLM_MODEL`, `ALLOW_CLOUD_INFERENCE`, `OLLAMA_BASE_URL` environment variables | Absent |
| Windows project `.env` | Absent |
| Project venv Google SDK | `google-genai 3.9.0` installed |
| Ollama local API at `127.0.0.1:11434` | Responded |
| Models reported by this Windows Ollama endpoint | `0` |

This audit describes the Windows host only. WSL credential/model state was not
inspected by this assistant, and no credentials should be pasted into chat.
Actual provider readiness on WSL may differ.

**Gemini live inference: NOT EXECUTED.** The checked Windows host has no API key
or model configuration; live inference requires a locally configured key,
explicit model name and `ALLOW_CLOUD_INFERENCE=true`. No model name or free-tier
availability is assumed. The user must opt in knowing the question and any
normalized evidence sent to Gemini may leave the machine.

**Ollama live inference: BLOCKED on the checked Windows endpoint.** The local
API responds but has no installed model. No model was downloaded. Select and
approve a local model before any download or inference attempt.

M004 provides adapters and contracts, not the M005 agent loop or an interactive
chat. A manual provider response would not yet constitute the complete
hardware-assistant workflow. Native Linux physical-hardware verification
remains pending; WSL cannot verify physical laptop hardware.

### M004.2 Gemini Protocol and Real-Provider Readiness

The Windows project environment was checked again without reading or printing
credentials:

| Check | Result |
|---|---|
| `GEMINI_API_KEY`, `GOOGLE_API_KEY`, provider/model/cloud-opt-in variables | Absent |
| Windows project `.env` | Absent |
| Installed Google Gen AI SDK | `google-genai 3.9.0` |
| WSL Google Gen AI SDK | User-reported `google-genai 3.9.0` in the existing Linux venv |
| WSL key handling | User reports entering a fresh key at a hidden shell prompt; no key value was read |
| Live Gemini smoke | User-reported `client_init=PASS`; first text request returned HTTP 400 and `gemini_smoke=FAIL: provider_failure: Gemini rejected the request (HTTP 400).`, exit 1 |
| Text-only control without tools | User-reported `text_only_without_tools=FAIL: empty_response`, exit 1; no HTTP error was reported |
| Text-only metadata probe | User-reported `metadata_probe=FAIL: HTTP 503`, exit 1; no response metadata was returned |

Offline SDK inspection confirmed `google.genai.types.Part` in SDK 3.9.0
contains `thought_signature: bytes | None`, with the SDK's `thoughtSignature`
wire alias and an opaque-signature description. The Gemini `generateContent`
documentation says signatures can attach to any part, including function-call
parts; the adapter now preserves bounded signatures alongside call IDs and
replays them on the matching function-call part. Regression tests exercise
signature extraction and function-result IDs without network requests. The
API reference also documents `MISSING_THOUGHT_SIGNATURE` as a possible
candidate finish reason.

Google's current public model documentation describes
[`gemini-4-hydrogen`](https://ai.google.dev/gemini-api/docs/models/gemini-4-hydrogen)
as supporting native function calling. Its published pricing table lists
standard-tier free input/output tokens. This establishes published free-tier
model eligibility, not account-specific access, available quota, rate limits
or billing state. No API `models.list` request was made. Free-tier requests may
be used to improve Google's products; the user must review the current terms.

The opt-in smoke utility is
`python -m hardware_assistant.llm.gemini_smoke`. It is restricted to
`gemini-4-hydrogen`, requires both `--run-live` and `--confirm-free-tier`,
and also requires the existing cloud opt-in, provider, model and key settings.
It exercises a text answer, CPU-only and memory-only calls, a multiple-call
response, and a follow-up with synthetic WSL CPU evidence plus unavailable
memory evidence. Each generated tool call is centrally validated; no call is
sent to `HardwareToolService`. It does not collect live machine data.

To enter a key privately in the existing Ubuntu WSL terminal (never paste it
into chat, a command line, `.env`, or source), first confirm in Google AI Studio
that this account is eligible for the free tier and has no paid billing enabled.
Then run the following in the project directory; the key prompt does not echo
the entered value:

```bash
read -rsp 'Gemini API key (hidden): ' GEMINI_API_KEY
printf '\n'
export GEMINI_API_KEY
export LLM_PROVIDER=gemini
export LLM_MODEL=gemini-4-hydrogen
export ALLOW_CLOUD_INFERENCE=true
~/hardware-assistant-venv/bin/python -c 'import importlib.metadata as m; print(m.version("google-genai"))'
```

Do not run the live smoke command until explicit approval has been given and
free-tier/no-paid-billing status has been confirmed:

```bash
~/hardware-assistant-venv/bin/python -m hardware_assistant.llm.gemini_smoke --run-live --confirm-free-tier
unset GEMINI_API_KEY
```

The `--confirm-free-tier` flag records the user's confirmation; it cannot
independently verify account billing or quota. Keep the same shell open for
both commands so the key is not written to persistent configuration. The local
adapter tests and official documentation are not substitutes for
account-specific live verification.

The assistant-side `wsl.exe --distribution Ubuntu-24.04 --exec bash -lc ...`
launch was denied by the sandbox with `Wsl/E_ACCESSDENIED`; that attempt ended
before Python and sent no API request. The user then ran the smoke utility
directly in Ubuntu after reporting the SDK and entering a fresh key privately.
The SDK client initialized, but the first plain-text provider generation
received HTTP 400 and returned the sanitized error
`Gemini rejected the request (HTTP 400).` The response detail is intentionally
not included, so the precise cause (request schema, model/API compatibility or
account configuration) is not established. Later CPU, memory, multiple-call
and synthetic-evidence turns did not run; no tool call was dispatched and no
hardware evidence was collected. Any further live request requires renewed
explicit approval. Do not use elevation or write the key to a persistent file.

After separate approval, the user also ran one text-only control request with
no tool declarations and a fixed prompt. The API call returned without a
reported HTTP exception, but the SDK exposed no text through `response.text`
and the probe exited 1. The probe did not capture candidate count, finish
reason, prompt-block metadata or usage, so this is not a successful inference
and does not identify why no text was returned. No tool was dispatched and no
hardware data was collected.

A subsequent separately approved metadata-only text probe, with no tool
declarations, was rejected with HTTP 503 before candidate, finish-reason,
prompt-block or token metadata could be reported. This confirms no successful
inference for that attempt; it does not explain the earlier HTTP 400 or empty
text result. No automatic retry was made.

Offline verification on the Windows project venv after the M004.2 changes:

| Command | Actual result | Exit |
|---|---|---:|
| `.\.venv\Scripts\python.exe -m pytest -q` | `109 passed in 2.65s` | 0 |
| `.\.venv\Scripts\python.exe -m pytest tests\security -v` | `29 passed in 6.25s` | 0 |
| `.\.venv\Scripts\python.exe -m ruff check .` | `All checks passed!` | 0 |
| `.\.venv\Scripts\python.exe -m ruff format --check .` | `63 files already formatted` | 0 |
| Offline `google-genai` 3.9.0 Part/signature round trip | `PASS` | 0 |

These are Windows offline checks; they do not establish a successful Gemini
response, account quota, WSL behavior for the new diagnostic or native Linux
physical hardware.

## M005 Agent Orchestration Verification

### Implementation and Test Scope

M005 adds the provider-independent `AgentOrchestrator`, typed limits and
responses, centralized instructions, question-to-tool scoping, and a
deterministic formatter over normalized evidence. Provider declarations are
restricted to the required registered tools; every call passes the existing
central validator and only validated `ToolRequest` objects are sent through
`HardwareToolService`. The final response does not present unverified model
prose as hardware fact. Gemini/Ollama request adapters use and validate the
declaration subset supplied by the orchestrator.

Offline integration tests cover CPU and OS-visible memory, multiple tools and
tool-result history, evidence references, Gemini call IDs and opaque thought
signatures, storage classification, unavailable RAM slots and maximum capacity,
WSL upgradeability limitations, arbitrary command/path and unknown-tool
rejection, out-of-scope/duplicate calls, provider errors/timeouts, missing
evidence, call/round/deadline limits, and no-dispatch for rejected calls. These
tests use fake providers and synthetic evidence; they do not establish real
LLM inference or physical hardware.

### Verification Status

| Check | Status/result |
|---|---|
| Windows full test suite | PASS — `133 passed in 11.73s`, exit code 0; existing project-local Python 3.11.9 venv. |
| Windows dedicated security suite | PASS — `29 passed in 1.54s`, exit code 0. |
| Windows Ruff lint | PASS — `All checks passed!`, exit code 0. |
| Windows Ruff format | PASS — `68 files already formatted`, exit code 0. |
| Staged and unstaged Git diff checks | PASS — both `git diff --check` and `git diff --cached --check` exit 0. Git emitted only the existing `.env.example` LF-to-CRLF warning; no whitespace error. Staging was not modified. |
| Synthetic orchestrator execution | PASS — fake provider returned one CPU call and one follow-up; normalized WSL evidence produced a partial, referenced answer; model prose was ignored; no physical hardware or live inference was used. |
| Existing Ubuntu WSL 2 M005 suite | PASS — user-executed in the existing Ubuntu WSL 2 environment; Python 3.12.3, full suite `133 passed in 18.68s`, security suite `29 passed in 3.44s`, Ruff lint passed, 68 files formatted, staged/unstaged diff checks reported no whitespace errors. |
| Real Gemini/Ollama inference | NOT EXECUTED — no new cloud calls or model downloads were made. M004.2 remains FAIL. |
| Native Linux physical-hardware verification | BLOCKED — not performed; WSL cannot verify physical hardware. |

The M005 WSL results above were supplied by the user; the assistant did not
repeat them. Earlier assistant-side access to WSL returned
`Wsl/E_ACCESSDENIED`. This historical sandbox access denial is retained for
provenance and does not override the later successful user-executed results.
The existing Linux venv was not recreated and WSL was not reinstalled.

The user reported one existing non-blocking `.env.example` LF-to-CRLF warning;
the Git whitespace checks themselves reported no errors. M005 real Gemini and
Ollama inference were not performed, and native Linux physical-hardware
verification remains pending.

```bash
cd /mnt/c/AssamaAssesment/problem-02-hardware-ai-assistant
~/hardware-assistant-venv/bin/python -m pytest -q
~/hardware-assistant-venv/bin/python -m pytest tests/security -v
~/hardware-assistant-venv/bin/python -m ruff check .
~/hardware-assistant-venv/bin/python -m ruff format --check .
git -c core.autocrlf=true diff --check
git -c core.autocrlf=true diff --cached --check
```

Keep the existing Linux venv and preserve the separate staged and unstaged Git
changes. No Gemini request is part of these offline commands.

## M006 CLI and Conversation Verification

### Windows Results

| Check | Result | Exit |
|---|---|---:|
| Full automated suite | `170 passed in 4.44s` | 0 |
| Dedicated security suite | `29 passed in 1.61s` | 0 |
| Ruff lint | `All checks passed!` | 0 |
| Ruff format check | `73 files already formatted` | 0 |
| `python -m hardware_assistant --help` | PASS — usage lists interactive mode and the `ask` command with provider/model options. | 0 |
| Interactive CLI smoke | PASS — fake-provider banner, `/help`, `/status` and `/exit` rendered; no inference or hardware claim. | 0 |
| Corrective CLI/provider regressions | `51 passed in 3.11s` — production factory, tool dispatch, multi-tool questions, follow-ups, unavailable evidence, unsupported Windows and no-progress handling. | 0 |
| Production Windows CPU question | Expected `unsupported_runtime`, actionable Linux/WSL 2 guidance and `not_assessed` physical verification; the CLI returns 1 for the inspection error. | 1 (expected) |
| Staged `git diff --cached --check` | No whitespace errors. | 0 |
| Unstaged `git diff --check` | No whitespace errors; existing `.env.example` LF-to-CRLF warning only. | 0 |

The full suite includes CPU and memory single-question CLI tests,
provider/configuration failures, WSL warning presentation, follow-up resolution,
context bounds/eviction/reset, slash commands, safe Rich rendering, prompt
injection across turns, rejected-call non-dispatch and Gemini call/result
metadata-history preservation. New corrective tests exercise the factory-created
default fake provider through the production CLI while controlling only the
hardware service; they verify registered tool dispatch, multiple declarations,
follow-ups, RAM/upgradeability, storage, GPU, partial/unavailable evidence and
the unsupported Windows path. No Gemini request or Ollama model download was
made.

### User-Executed Ubuntu Results and Original Failure

The user reports that before the correction, the existing Ubuntu WSL 2 venv
reported Python 3.12.3, `159 passed in 7.86 seconds`, `29 passed in 38.31
seconds` for security tests, clean Ruff lint, 72 formatted files, and successful
CLI help, interactive startup, context reset, clarification and exit. These
automated results are PASS for that pre-correction revision.

The user then ran the production command:

```bash
python -m hardware_assistant --provider fake ask "What CPU model do I have?"
```

That production end-to-end attempt FAILED: no normalized hardware evidence
was collected; the CPU tool remained required; the final errors included
`provider_round_limit` and `missing_required_evidence`; runtime was not
established and physical verification was `not_assessed`. The user reports the
same behavior for CPU cores, architecture, RAM, storage, GPU and RAM
upgradeability.

The confirmed root cause was in the actual production path. The provider
factory returned `FakeProvider()` with no configured responses. Its default
implementation returned text without tool calls. The orchestrator treated
missing evidence as a reason to append another prompt and request another
provider round until the limit. Existing CLI integration tests replaced
`create_provider` with a factory returning scripted fake responses, while the
default-provider unit test only checked its generic text label; neither
exercised the factory-created default fake through the production CLI. A new
production CLI regression reproduced the failure before the code fix.

### Corrective Implementation and Regression Results

The default fake now emits simulated calls using only the scoped declarations
in the provider request, with unique call IDs and empty argument objects. It
tracks tool-result messages and does not repeat completed tool names; after
the scoped results arrive, it returns generic simulation text rather than
hardware claims. The existing orchestrator still validates every call and
dispatches only through `HardwareToolService`. A text response without required
evidence now terminates in one round with a structured missing-evidence error.
Answers distinguish an inspection that was attempted but unavailable from
evidence that was never dispatched.

The final Windows suite passed 170 tests. In the 51 focused regression tests,
the original CLI assertion now passes, evidence reaches the deterministic
formatter, multi-tool and CPU follow-up requests dispatch fresh tools, and
RAM/upgradeability, storage, GPU, unavailable evidence and unsupported Windows
runtime are covered. Configured fake-provider response fixtures remain
supported. A direct Windows production CLI CPU query returns
`unsupported_runtime`, advises Linux or WSL 2, and reports physical
verification as `not_assessed`; the Linux-only service rejects it before any
hardware command or file read.

### M007 Answer Presentation

Before M007, the CLI repeated detailed evidence and diagnostics after the
answer. The default now starts with a concise, question-specific summary;
evidence references, warnings, structured errors and status remain available
with `ask --verbose`. Exit-code behavior is unchanged. The typed response
continues to retain evidence references and structured errors even when the
default renderer does not print every detail.

Illustrative wording using the user-reported WSL values above (not a separate
assistant-executed hardware run):

```text
Your WSL environment reports 4 CPU cores and 8 logical processors.
Physical hardware has not been independently verified.

Your WSL environment can access 2.77 GiB of OS-visible RAM.
Physically installed RAM cannot be verified from this reading.

I cannot verify your laptop's physical RAM slots or maximum supported
capacity from WSL. Native Linux or manufacturer specifications are needed.
```

The fake-provider banner remains visible and identifies offline simulation.
The output is generated from current normalized evidence; these illustrative
numbers are not constants or answers embedded in the code.

### Final M006 Ubuntu WSL 2 Verification — User-Executed

The user reports that the corrected production application was run in the
existing Ubuntu WSL 2 environment. These are user-executed results, not
commands run by the assistant:

| Check | User-reported result |
|---|---|
| Python | `3.12.3` |
| Full automated suite | `170 passed in 2.66 seconds` |
| Security suite | `29 passed in 0.85 seconds` |
| Ruff lint | `All checks passed!` |
| Ruff format | `73 files already formatted` |
| Git whitespace check | No errors displayed; existing `.env.example` LF-to-CRLF warning remains |
| CPU model / architecture | AMD Ryzen 5 5500H with Radeon Graphics; `x86_64` |
| CPU topology | WSL-reported 4 CPU cores and 8 logical processors |
| Memory | OS-visible total 2.77 GiB; available 2.28 GiB at inspection time |
| Storage | Four virtual disks |
| GPU | Two Microsoft Basic Render Driver controllers |
| Runtime / verification | `wsl2`; physical hardware unverified |
| Physical memory and firmware | Physical RAM, motherboard, BIOS and SMBIOS inspections returned structured unavailable evidence |
| Contextual chat | CPU and RAM follow-ups worked; `/status` showed 8/10 exchanges and 6419/32768 context bytes; `/clear` cleared context; ambiguous CPU follow-up then requested clarification |

M006 post-correction WSL verification is **PASS**. The reported CPU/memory/
storage/GPU observations describe what WSL exposed and are not physical laptop
verification. Native Linux physical-hardware verification remains pending.
M004.2 real-provider inference remains **FAIL**.

### M007 Ubuntu WSL 2 Verification — User-Executed

On 2026-12-13, the user reported completing M007 verification in the existing
Ubuntu WSL 2 environment. These results are user-executed; the assistant did
not rerun them:

| Check | User-reported result |
|---|---|
| Python | `3.12.3` |
| Full test suite | `176 passed in 5.90 seconds` |
| Security suite | `30 passed in 1.71 seconds` |
| Output-limit/process-group cleanup regression | PASS |
| Ruff lint | `All checks passed` with `--no-cache` |
| Ruff format | `73 files already formatted` with `--no-cache` |
| Staged and unstaged Git diff checks | No whitespace errors displayed |
| Production CLI hardware questions | CPU, OS-visible memory, RAM upgradeability and GPU responses verified |
| Verbose presentation | Evidence references, warnings, WSL runtime and physical-verification state displayed |
| Offline provider | Simulation label remained visible |

Observed CLI evidence: CPU AMD Ryzen 5 5500H with Radeon Graphics; 2.77 GiB
OS-visible RAM; two Microsoft Basic Render Driver controllers. The upgrade
answer correctly stated that WSL cannot verify physical RAM slots or maximum
capacity. This confirms WSL-visible evidence only, not physical hardware.
M007 WSL and production CLI verification are **PASS**.

### Native Linux Verification Checklist — BLOCKED

No native Linux machine was available in this session. Native hardware and
permission verification is **BLOCKED**; WSL is not a substitute. When a native
Linux machine is available:

1. Record distribution, kernel, architecture and Python version; confirm the
   application identifies the runtime as native Linux rather than WSL/VM.
2. Record whether the registered utilities (`lscpu`, `free`, `lsblk`, `lspci`
   and `dmidecode`) exist; do not install packages or use unregistered
   fallbacks as part of this verification.
3. Run the production CLI questions for CPU model/topology/architecture,
   OS-visible memory, installed RAM/slots, storage, GPU, motherboard and BIOS.
   Record structured unavailable or permission-denied results as-is.
4. Confirm storage/GPU classifications reflect reported evidence; do not infer
   NVMe, discrete GPU, physical module count or upgradeability from incomplete
   output.
5. Confirm no `sudo` or elevation is used and that a denied or missing
   inspection does not suppress other available evidence.
6. Ask whether RAM is upgradeable and confirm the answer remains limited when
   firmware/manufacturer evidence does not establish slots, per-slot limits and
   module compatibility.
7. Preserve sanitized CLI results and command exit codes; do not publish serial
   numbers, UUIDs, raw command output, credentials or other unique identifiers.

### M007 Windows Verification Record

Fresh Windows verification used the existing project `.venv` (Python 3.11.9):

| Check | Result | Exit |
|---|---|---:|
| Full suite, `python -m pytest -q` | `176 passed in 5.82s` | 0 |
| Security suite, `python -m pytest tests/security -v` | `30 passed in 1.93s` | 0 |
| Production CLI/orchestrator regressions | `54 passed in 5.71s` | 0 |
| Focused executor/privacy/orchestrator/CLI regressions | `92 passed in 1.87s` | 0 |
| Production Windows CPU question | Labeled offline simulation, then returned `unsupported_runtime`, actionable Linux/WSL 2 guidance and `Physical hardware was not assessed.` | 1 (expected) |
| Ruff lint, `ruff check --no-cache .` | `All checks passed!` | 0 |
| Ruff format, `ruff format --check --no-cache .` | `73 files already formatted` | 0 |
| Staged `git diff --cached --check` | No whitespace errors. | 0 |
| Unstaged `git diff --check` | No whitespace errors; existing `.env.example` LF-to-CRLF warning only. | 0 |
| Pylance syntax checks | No syntax errors in the changed Python source/tests. | PASS |

The Windows production CLI is intentionally unsupported for live inspection:
it rejected the request before hardware access and retained exit code 1. This
does not validate Linux process-group behavior or physical hardware.

#### Secret and Credential Scan

The current process environment did not contain `GEMINI_API_KEY`,
`GOOGLE_API_KEY`, `LLM_PROVIDER`, `LLM_MODEL`, `ALLOW_CLOUD_INFERENCE` or
`OLLAMA_BASE_URL`; no `.env` file was present. No credential-like pattern was
found in `HEAD` or the staged index. A token-like standalone comment previously
identified in the modified `.env.example` was no longer present in the
working copy when rechecked after the user authorized removal; the assistant
did not edit that file, so the removal's provenance is unknown. Its value is
not recorded here. The template's API-key setting is blank. Remaining
worktree pattern matches were a Python configuration lookup and two test
fixtures, not credential values. No active credential was identified in files
intended for submission. The existing staged set was not altered.
