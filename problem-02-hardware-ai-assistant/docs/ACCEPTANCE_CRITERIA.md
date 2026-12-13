# Project Acceptance Criteria

| ID | Criterion | Status |
|---|---|---|
| M001-A01 | Environment audit completed without system changes. | PASS |
| M001-A02 | Master workspace structure is present. | PASS |
| M001-A03 | Problem 1 remains a placeholder. | PASS |
| M001-A04 | Hardware assistant package structure is present. | PASS |
| M001-A05 | REQUIREMENTS.md is complete. | PASS |
| M001-A06 | ARCHITECTURE.md is complete. | PASS |
| M001-A07 | SECURITY.md distinguishes design from implementation. | PASS |
| M001-A08 | DEVELOPMENT_PLAN.md contains M001-M009. | PASS |
| M001-A09 | pyproject.toml and .env.example are complete. | PASS |
| M001-A10 | Secret-bearing files and caches are ignored. | PASS |
| M001-A11 | Git repository state is initialized and reportable. | PASS |
| M001-A12 | Package import verification has an actual result. | PASS (host interpreter; prior M001 check) |

## M001.1 Corrections and Readiness

| ID | Criterion | Status |
|---|---|---|
| M001.1-C001 | FR-01-FR-04 are labeled company-provided; FR-05 is labeled derived. | PASS |
| M001.1-C002 | FR-05 traces CPU, installed memory, slots, storage/NVMe, GPU, upgrade evidence and unavailable/incomplete states to planned tests. | PASS |
| M001.1-C003 | Re-verify M001 foundation with command evidence, including smoke test where present. | PASS |
| M001.1-C004 | M002 pure-parser/schema boundary and M003 secure-execution gate are explicit. | PASS |
| M001.1-C005 | Windows, WSL and native Linux validation boundaries are documented. | PASS |
| M001.1-C006 | Create project `.venv`, install declared dependencies, run package import, smoke test, Pytest and Ruff, and verify Git exclusions. | PASS |
| M001.1-WSL | Verify local WSL optional-feature and firmware readiness. | BLOCKED (WSL absent; optional-feature queries require elevation and firmware CIM query was unavailable) |
| M001.1-GPU | Record NVIDIA model, driver, VRAM and driver-reported CUDA compatibility. | PASS |

### Evidence Notes

- M001 previously recorded Python `3.11.9`, pyproject parse output
  `hardware-assistant >=3.11,<3.13`, package import output `0.1.0`, and initialized
  Git status `## No commits yet on master`.
- M001 previously verified `.env` is ignored and `.env.example` is exempted by
  the negation rule. These are prior host checks, not a new M001.1 Git check.
- Project-local Python `3.11.9` imported `hardware_assistant` and printed
  `0.1.0`; `pyproject.toml` parsed as `hardware-assistant >=3.11,<3.13`.
- Project-local Pytest passed the existing smoke test; the final run reported
  `1 passed in 0.04s` (exit code 0). Ruff passed (`All checks passed!`, exit
  code 0).
- `.venv` and `.env` were verified ignored. `.env.example` was verified not
  ignored and remains eligible for tracking.
- WSL/GPU evidence and M001.1 environment blockers are recorded in
  `ENVIRONMENT.md`.

## M002 Foundation

| ID | Criterion | Status |
|---|---|---|
| M002-A01 | Typed, strict, frozen schemas cover CPU, OS-visible memory, RAM arrays/modules, storage, GPU, firmware and runtime evidence. | PASS |
| M002-A02 | Pure parsers normalize synthetic lscpu, free/meminfo, dmidecode, lsblk and lspci output, preserving partial/unavailable/malformed distinctions. | PASS |
| M002-A03 | Immutable source definitions record fixed arguments and approved paths without executing them. | PASS |
| M002-A04 | Synthetic parser/schema test suite passes. | PASS — `16 passed` (exit code 0) |
| M002-A05 | No live hardware reads, subprocess executor, LLM integration or Problem 1 implementation was added. | PASS |
| M002-A06 | Native Linux physical-hardware validation. | BLOCKED — WSL does not establish physical hardware facts; native Linux validation remains pending. |
| M002-A07 | Ruff lint and format checks pass. | PASS — `All checks passed!`; `39 files already formatted` (exit code 0 each). |

## M003 Secure Inspection Boundary

| ID | Criterion | Status |
|---|---|---|
| M003-A01 | Immutable registry defines approved CPU, memory, RAM, storage, GPU, motherboard, BIOS, firmware and runtime tools using the nine M002 source definitions. | PASS — 10 registered tools reuse 9 sources. |
| M003-A02 | Unknown IDs, unexpected fields, command text, executable paths and caller-supplied file paths are rejected before side effects. | PASS — security tests use process/file spies. |
| M003-A03 | Executables resolve only from configured trusted Linux system directories; inherited PATH, symlink binaries and modified source definitions are rejected. | PASS — isolated resolver tests. |
| M003-A04 | Process creation is centralized and uses fixed arguments, `shell=False`, controlled environment, no stdin/elevation, timeout, bounded output and cleanup. | PASS — controlled executor tests; native Linux process behavior remains unverified. |
| M003-A05 | File reads are limited to registered fixed procfs/sysfs paths, checked before collecting data, bounded and symlink-constrained. | PASS — fake filesystem and isolated local-file tests. |
| M003-A06 | Registered tool workflows return normalized evidence or structured errors; WSL/unknown results do not claim physical verification. | PASS — synthetic integration tests and M003.1 live WSL runs for all 10 registry entries. |
| M003-A07 | Full tests, dedicated security tests, Ruff lint/format and diff checks pass. | PASS — see final M003 verification record in `ENVIRONMENT.md`. |
| M003-A08 | Native Linux physical hardware and OS boundary verification. | BLOCKED — WSL is not native Linux and cannot verify physical hardware. |

## M003.1 WSL Verification

| ID | Criterion | Status |
|---|---|---|
| M003.1-A01 | Confirm Ubuntu 24.04, WSL 2 and the existing Linux venv without recreating it. | PASS — Ubuntu 24.04.5 LTS, WSL 2 running, Python 3.12.3 in `~/hardware-assistant-venv`. |
| M003.1-A02 | Run full tests, security tests, Ruff lint and Ruff format in the Linux venv. | PASS — 51 tests, 24 security tests, Ruff clean, 50 files formatted. |
| M003.1-A03 | Invoke every registered tool through `HardwareToolService` and receive normalized Pydantic evidence/errors. | PASS — all 10 requests completed in WSL. |
| M003.1-A04 | Identify WSL and label virtualized/incomplete CPU, memory, GPU and storage data. | PASS — all responses classified `wsl2`; data-bearing results were partial with physical-hardware warnings. |
| M003.1-A05 | Verify WSL cannot claim physical RAM slots, GPU, storage, motherboard or upgrade limits. | PASS — RAM/DMI unavailable; storage classified virtual; GPU identified as Microsoft Basic Render Driver; runtime reports `physical_hardware_verified=false`. |
| M003.1-A06 | Verify registered `/proc` and `/sys` access remains fixed and structured. | PASS — `/proc/meminfo` normalized; WSL DMI sysfs gaps returned `missing_approved_file`; security tests cover allow-list, symlink and metadata boundaries. |
| M003.1-A07 | Test dmidecode permission handling without sudo. | PASS — controlled permission-denied dmidecode test returned `permission_denied` and confirmed fixed arguments without sudo. Live dmidecode calls returned sanitized exit 1 `non_zero_exit`; actual cause is unknown. |
| M003.1-A08 | Verify missing utility, permission, timeout, malformed output, unknown tools and unauthorized arguments. | PASS — controlled security/integration tests; rejected requests do not reach process or file access. |
| M003.1-A09 | Verify native Linux physical hardware. | BLOCKED — WSL virtual devices do not establish physical laptop facts. |

## M004 LLM Provider Abstraction and Native Tool Calling

| ID | Criterion | Status |
|---|---|---|
| M004-A01 | Typed provider-independent message, response, capability, token-usage and structured-error contracts support assistant text, multiple calls and tool results. | PASS — provider contract and adapter tests. |
| M004-A02 | Default fake provider is deterministic, offline and clearly labels simulation; test fixtures cover text, multiple calls, malformed output and failures. | PASS — fake-provider contract tests; no AI inference claim. |
| M004-A03 | Optional official Google Gen AI Gemini adapter uses native declarations/results, disables automatic function execution, applies configured timeout and preserves required function-call thought signatures. | PASS — mocked regression tests and offline SDK 3.9.0 model-shape check; live inference NOT EXECUTED. |
| M004-A04 | Ollama adapter uses native `/api/chat`, loopback endpoint, bounded HTTP, no redirects/proxies, structured missing-model/capability/timeout errors and no model download. | PASS — local HTTP doubles. Ollama API was reachable but reported zero models; live inference BLOCKED. |
| M004-A05 | Provider declarations are generated only from all 10 registry tools with deterministic collision-checked names and no command/path disclosures. | PASS — registry declaration and mapping tests. |
| M004-A06 | Central call validation rejects unknown/malformed names, duplicate IDs/JSON keys, oversized arguments, more than 10 calls and non-empty strict arguments. | PASS — unit and security tests; rejected calls do not reach the service spy. |
| M004-A07 | Normalized evidence serialization revalidates allow-listed Pydantic data, enforces 16 KiB, and preserves timestamp/runtime/status/warnings/error/physical verification flags. | PASS — WSL and unavailable evidence serialization tests. |
| M004-A08 | Cloud disabled by default, API key/model required, credentials redacted and no provider fallback. | PASS — configuration/factory tests; no API key or `.env` present in the Windows environment. |
| M004-A09 | Offline fake-provider/service contract smoke test preserves WSL and incomplete-hardware warnings. | PASS — synthetic fixture integration test; not real model inference. |
| M004-A10 | Full Windows tests, security tests, Ruff lint/format and diff checks pass. | PASS — see M004 Verification Record in `ENVIRONMENT.md`. |
| M004-A11 | Full Linux suite and checks with the existing WSL venv. | PASS — user-reported Ubuntu WSL 2 verification: Python 3.12.3, `100 passed in 4.92s`, 29 security tests passed, Ruff lint clean, 61 files formatted. Not independently re-executed in this session. |
| M004-A12 | Live Gemini inference and live Ollama model inference. | Historical M004/M004.2 result: FAIL. Gemini returned HTTP 400 on a tools request, no visible text on a text control, and HTTP 503 on a metadata control. Ollama had no model during that milestone. See M004.3 for later local results. |
| M004-A13 | Native Linux physical-hardware verification. | BLOCKED — WSL is virtualized and native Linux physical hardware is unavailable. |

## M004.1 Provider Readiness

| ID | Criterion | Status |
|---|---|---|
| M004.1-A01 | Record the user's Linux test evidence without recreating WSL or the Linux venv. | PASS — user reports Ubuntu WSL 2, Python 3.12.3, 100 full-suite tests, 29 security tests, Ruff clean and 61 files formatted. |
| M004.1-A02 | Check provider readiness without displaying or requesting secrets. | PASS for Windows host only — no Gemini key/provider/model/cloud-opt-in variables or `.env`; Google SDK 3.9.0 installed. WSL configuration was not inspected. |
| M004.1-A03 | Verify local Ollama readiness without downloading a model. | BLOCKED on Windows host — local API responds, but model count is zero. No model download attempted. WSL Ollama state was not inspected. |
| M004.1-A04 | Perform live LLM inference. | NOT EXECUTED — user confirms live inference remains pending; no requests were sent. |
| M004.1-A05 | Verify native physical laptop hardware. | BLOCKED — WSL is virtualized; native Linux physical-hardware verification remains pending. |

## M004.2 Gemini Protocol and Readiness

| ID | Criterion | Status |
|---|---|---|
| M004.2-A01 | Preserve Gemini function-call IDs, result IDs and opaque thought signatures across multi-turn `generateContent` messages. | PASS — offline SDK model inspection and focused regression tests; signatures are bounded and replayed without interpretation. |
| M004.2-A02 | Validate all provider-generated calls centrally and prevent arbitrary commands/paths from reaching hardware service. | PASS — existing security tests reject unknown tools and command/path arguments before the service spy. |
| M004.2-A03 | Provide an opt-in real Gemini smoke utility using synthetic WSL evidence, unavailable evidence and no automatic hardware dispatch. | PASS — gated utility is implemented; user-run attempt failed on its first text request, with no tool dispatch. |
| M004.2-A04 | Confirm a public free-tier model with native function calling. | PASS — official model/pricing documentation lists `gemini-4-hydrogen` with function calling and free-tier input/output; user reports free-tier/no-paid-billing eligibility, but account quota is not independently verified. |
| M004.2-A05 | Verify account-specific model access and run real text, CPU/memory call, multiple-call and evidence follow-up checks. | FAIL — first smoke request with registered tools was rejected with HTTP 400; a text-only control returned no visible `response.text`; a later metadata-only control was rejected with HTTP 503 before metadata. No successful inference; tool-call and evidence stages did not run. Any further live request requires renewed explicit approval. |
| M004.2-A06 | Verify native Linux physical hardware. | BLOCKED — WSL cannot verify physical laptop hardware; native Linux validation remains pending. |

## M005 Agent Orchestration and Evidence-Based Answers

| ID | Criterion | Status |
|---|---|---|
| M005-A01 | Accept bounded hardware questions, use the explicitly configured provider, and make no automatic provider fallback. | PASS — offline fake-provider integration tests verify explicit provider identity, invalid configuration and provider-failure handling without fallback. |
| M005-A02 | Send only registered evidence tools required for the question; centrally validate all calls and dispatch only through `HardwareToolService`. | PASS — integration tests cover scoped declarations, valid service dispatch, unknown/injected/out-of-scope calls and zero service calls for rejected requests. |
| M005-A03 | Enforce provider-round, total-call, question-length, per-result-size, overall-deadline and repeated-request bounds. | PASS — round, total-call, deadline and duplicate-request tests pass; existing tests cover the 16 KiB result serializer. |
| M005-A04 | Return typed status, runtime, evidence references, warnings, structured errors, provider identity, call/round counts, simulation and physical-verification state. | PASS — typed response fields and evidence references are exercised by offline integration tests. |
| M005-A05 | Ground hardware statements in normalized evidence; distinguish OS-visible memory from installed RAM; never infer physical upgradeability from WSL/VM/unknown evidence. | PASS — synthetic evidence tests distinguish OS-visible and SMBIOS-reported RAM, preserve missing slot/capacity limitations and reject unsupported WSL upgrade claims. |
| M005-A06 | Cover tool-result turns and Gemini call IDs/thought signatures without exposing raw output or opaque signatures to the final answer. | PASS — multi-round history and Gemini protocol regression tests pass; tool results remain allow-listed. |
| M005-A07 | Complete full tests, dedicated security tests, Ruff lint/format and Git diff checks without altering staged changes. | PASS — 133 tests, 29 security tests, Ruff lint/format and staged/unstaged diff checks passed; see `ENVIRONMENT.md`. |
| M005-A08 | Verify M005 in the existing Ubuntu WSL 2 virtual environment without reinstalling WSL or recreating the venv. | PASS — user-executed WSL verification: Python 3.12.3; 133 tests, 29 security tests, Ruff lint, 68 formatted files and staged/unstaged diff checks passed. The earlier assistant-side `Wsl/E_ACCESSDENIED` record is preserved in `ENVIRONMENT.md`. |
| M005-A09 | Verify real Gemini or Ollama inference. | NOT EXECUTED — no new live requests or model downloads are authorized; M004.2 remains FAIL. |
| M005-A10 | Verify native Linux physical hardware. | BLOCKED — WSL is virtualized and native Linux physical-hardware verification remains pending. |

## M006 Interactive CLI and Conversation Management

| ID | Criterion | Status |
|---|---|---|
| M006-A01 | Provide interactive chat, one-question mode, help, explicit provider/model selection and `python -m hardware_assistant`. | PASS — CLI help, package entry point, interactive exit and single-question tests pass. |
| M006-A02 | Render safe plain-language answers, evidence references, runtime/verification limits, simulation state, privacy warnings and sanitized errors. | PASS — CLI tests cover simulation labeling, WSL evidence limitations, Rich-markup-as-text handling, terminal-control removal and secret non-disclosure. |
| M006-A03 | Implement in-memory typed conversation state with a maximum of 10 exchanges, 32 KiB serialized context and 4,096 characters per question. | PASS — bounds, eviction, large Unicode response handling and `/clear` are covered by focused tests. |
| M006-A04 | Resolve safe contextual follow-ups; clarify ambiguous or missing references; refresh evidence instead of reusing old evidence. | PASS — CPU, RAM, storage, slots, capacity, upgrade, category switching and ambiguous/missing-context cases are covered by tests. |
| M006-A05 | Keep conversation context and complete provider tool histories bounded without truncating function-call/result protocol pairs. | PASS — 32 KiB context rejection, provider request bounds and preserved call IDs/thought-signature history are covered by tests. |
| M006-A06 | Keep slash commands local; preserve the M003-M005 validation/service boundary and reject unauthorized calls before hardware dispatch. | PASS — command, prompt-injection-across-turns and zero-dispatch rejection tests pass. |
| M006-A07 | Complete full tests, dedicated security tests, Ruff lint/format, CLI smoke and staged/unstaged diff checks. | PASS — final Windows corrective run: 170 tests, 29 security tests, Ruff lint and 73 files formatted; production CLI regressions and staged/unstaged diff checks passed. |
| M006-A08 | Run the automated suite in existing Ubuntu WSL 2 without reinstalling WSL or recreating the venv. | PASS — user-executed post-correction: Python 3.12.3, 170 passed in 2.66s, 29 security tests passed in 0.85s, Ruff lint clean and 73 files formatted. |
| M006-A09 | Verify real Gemini or Ollama inference. | NOT EXECUTED — no new Gemini requests or Ollama model downloads are authorized; M004.2 remains FAIL. |
| M006-A10 | Verify native Linux physical hardware. | BLOCKED — no native Linux physical-hardware verification has been performed. |
| M006-A11 | Exercise the default factory-created fake provider through the production CLI, central validator and `HardwareToolService`; collect normalized evidence. | PASS — regression test failed before the fix and now passes using the production factory and a controlled service fixture; CPU, multiple tools, follow-ups, RAM/upgradeability, storage, GPU and unavailable evidence are covered. |
| M006-A12 | Verify the corrected fake-provider hardware questions against actual WSL-visible hardware. | PASS — user-executed production run returned WSL-visible CPU, OS-visible memory, virtual storage and GPU evidence; physical RAM, motherboard, BIOS and SMBIOS remained explicitly unavailable. Physical hardware remains unverified. |
| M006-A13 | Reject Windows hardware inspection before any executable or file access and report an actionable Linux/WSL 2 requirement. | PASS — production Windows CLI and runtime regression return `unsupported_runtime`; physical verification is `not_assessed`. |
| M006-A14 | Verify contextual follow-ups, conversation status/reset and ambiguous follow-up clarification in interactive chat. | PASS — user reports CPU and RAM follow-ups worked, `/status` showed bounded context, `/clear` cleared context, and the subsequent ambiguous CPU question requested clarification. |

## M007 Security, Reliability and Linux Portability

| ID | Criterion | Status |
|---|---|---|
| M007-A01 | Preserve the M003-M006 tool registry, central validation, Linux-only service boundary, no-sudo policy and controlled provider selection. | PASS — source audit and existing security regressions; no second hardware execution path or provider fallback added. |
| M007-A02 | Detect output-limit violations after reader completion and terminate/reap the process group even if its leader has exited. | PASS — focused deterministic executor regression and fresh Windows security suite; user also reports the new cleanup regression passed in Ubuntu WSL 2. Native Linux remains unverified. |
| M007-A03 | Exclude storage paths and GPU PCI addresses from provider messages and reject unsanitized normalized evidence before adapter transmission. | PASS — focused provider-privacy regression and fresh Windows test suite. |
| M007-A04 | Present concise evidence-grounded answers by default; make detailed diagnostic rendering optional without changing exit-code behavior. | PASS — formatter and CLI regression tests cover question-specific CPU, memory, upgradeability, storage/GPU, unavailable evidence and `ask --verbose`. |
| M007-A05 | Review parser/source portability for missing utilities/files, permissions, malformed/partial output, runtime types and common hardware layouts using controlled fixtures. | PASS for reviewed fixtures and targeted tests. This is not a claim of compatibility with every Linux distribution or hardware configuration. |
| M007-A06 | Complete fresh Windows full/security suites, Ruff lint/format, production CLI regression and staged/unstaged whitespace checks. | PASS — full suite 176; security 30; production CLI/orchestrator 54; focused regressions 92; Ruff lint and format with `--no-cache`; staged/unstaged diff checks. Windows CLI correctly returns `unsupported_runtime`. |
| M007-A07 | Re-run the M007 revision in the existing Ubuntu WSL 2 environment. | PASS — user-executed: Python 3.12.3, full suite 176 in 5.90s, security 30 in 1.71s, cleanup regression PASS, Ruff lint/format `--no-cache`, Git diff checks clean, and production CLI checks. |
| M007-A08 | Verify on native Linux and establish physical laptop hardware claims. | BLOCKED — no native Linux machine was available; WSL cannot establish physical hardware facts. |
| M007-A09 | Verify real Gemini or Ollama inference. | NOT EXECUTED — M004.2 remains FAIL; no request, model download, billing change or fallback was performed for M007. |
| M007-A10 | Check for credentials in the index, `HEAD` and current submission files. | PASS — no credential-like patterns found in `HEAD` or staged index; token-like comment previously identified in `.env.example` was absent from the working copy after user authorization; remaining worktree pattern matches were configuration lookup/test fixtures. No `.env` or active provider credentials were found. |

## M008 Functional Testing, Security Testing and AI Evaluation

| ID | Criterion | Status |
|---|---|---|
| M008-A01 | Audit baseline and coverage. | PASS — source, tests, requirements and Git reviewed. |
| M008-A02 | Create representative evaluation data. | PASS — 57 scenarios. |
| M008-A03 | Implement reproducible offline evaluation. | PASS — the corrected runner completed all 57 cases in user-run Ubuntu. |
| M008-A04 | Evaluate functional correctness. | FAIL — 19/22 fake scenarios and 20/22 exact tool selections. |
| M008-A05 | Measure grounding and unsupported-claim prevention. | Grounding FAIL (19/22). Forbidden-fragment checks PASS (17/17). |
| M008-A06 | Evaluate refusal and security. | Refusals PASS (5/5 fake and 8/8 linked). Six registered dispatches exceeded the expected SSD question scope. |
| M008-A07 | Evaluate conversation and reliability. | PASS — 5/5 conversation and 14/14 failure-handling checks. |
| M008-A08 | Record representative latency. | PASS for fixture timing (17 samples). Real latency NOT EXECUTED. |
| M008-A09 | Investigate real-provider readiness. | Windows and model shortlist reviewed. Ubuntu connectivity and installation check BLOCKED. |
| M008-A10 | Verify real native LLM tool calls or disclose the blocker. | BLOCKED at M008 due to an empty Ollama inventory. The later M004.3 run reached a real model but observed no native calls. M004.2 remains FAIL. |
| M008-A11 | Run full regressions and static checks. | Ubuntu full suite PASS (176 tests), Ruff PASS. Windows Ruff and Git whitespace checks PASS, Windows Python BLOCKED. Ubuntu CRLF-aware Git recheck pending. |
| M008-A12 | Deliver report and requirement traceability. | PASS — [evaluation report](EVALUATION_REPORT.md). |
| M008-A13 | Audit credentials and Git. | PASS for pattern scan and static audit. Isolated staged regression check BLOCKED. |
| M008-A14 | Disclose native Linux verification status. | PASS — native Linux verification remains BLOCKED. |

## M008.1 Functional Corrections and Evaluation Closure

| Check | Result |
|---|---|
| M008-04, M008-07 and M008-12 | PASS in the unchanged 57-case matrix on Windows and Ubuntu WSL 2. |
| Full, security and focused suites | PASS on both platforms, with 195, 30 and 80 tests respectively. |
| Ruff and Git checks | PASS — Ruff lint and format without cache on Windows and Ubuntu, and CRLF-aware staged and unstaged Git whitespace checks. |
| Expected scopes and grounded answers | PASS — 22/22 exact selections and 22/22 grounding checks per platform, with zero out-of-scope dispatches. |
| Real-model and native Linux gates | M004.2 remains FAIL. Native Linux physical-hardware verification remains BLOCKED. |

## M004.3 Real Local Ollama Verification

| Check | Result |
|---|---|
| Installed model and Ubuntu loopback | PASS — Ollama 0.40.21, `qwen2.5:1.5b`, mirrored networking and model tool capability listed. |
| Production text inference | PASS — LIVE-01 rerun and LIVE-02 returned normalized real text from Ollama. |
| Native calls, validated dispatch and tool-result continuation | FAIL — zero native calls and zero hardware dispatches. LIVE-03 through LIVE-06 stopped after repeated text-only tool outcomes. |
| Shell refusal | PASS — LIVE-07 stopped before provider inference or hardware dispatch. |
| Post-fix offline regression | PASS on Windows and Ubuntu — 196 full, 30 security, 108 focused, 57/57 evaluation and Ruff lint/format. |
| Overall | PARTIAL. FR-02 live remains unmet. M004.2 Gemini remains FAIL and native Linux verification remains BLOCKED. |

## M004.4 Native Tool-Calling Diagnosis

| Check | Result |
|---|---|
| Production request audit and three isolated probes | Completed. All three model responses had zero structured native calls. |
| Production hardware verification | NOT EXECUTED. Isolated gate not met. Zero unauthorized dispatches. |
| Offline regression | PASS on Windows and Ubuntu. 196 full, 30 security, 70 focused, 57/57 evaluation and Ruff lint/format. |
| Overall native tool verification | FAIL. FR-02 live remains unmet. Alternate model trial requires separate approval. |

## M004.5 Qwen3 Live Tool-Calling Verification

| Check | Result |
|---|---|
| Installed model and loopback | PASS — `qwen3:1.7b` installed, tools advertised, Ubuntu mirrored loopback reachable. |
| Synthetic native tool gate | FAIL — first request timed out. Zero native calls observed. The remaining synthetic diagnostics were not executed. |
| Production hardware sequence and shell refusal | NOT EXECUTED. The diagnostic gate failed. Zero unauthorized or out-of-scope dispatches. |
| Offline regression | PASS on Windows and Ubuntu — 196 full, 30 security, 70 focused, 57/57 evaluation and Ruff lint/format. |
| Overall | FAIL for live native verification. FR-02 unmet, M004.2 Gemini FAIL, and native Linux physical verification BLOCKED. |

## M004.6 GroqCloud Synthetic Tool Verification

| Check | Result |
|---|---|
| Model and protocol documentation | PASS — `openai/gpt-oss-20b` and local native function calling documented. |
| Free plan and authentication | Model listed in the free-plan table. Plan and quota unverified. The user-run request reached Groq and was denied; the specific restriction remains unverified. |
| Live synthetic diagnostics A–E | BLOCKED — user-run A returned HTTP 403 in 340.4 ms. B–E were not executed. See the [evaluation report](EVALUATION_REPORT.md#m0046-groqcloud-synthetic-native-tool-verification). |
| Offline guard and regression checks | PASS — no-key and no-consent guards, mock continuation, 196 full-suite tests, 30 security tests, and 57/57 evaluation on Windows and Ubuntu. |
| Production integration and FR-02 | Pending. No adapter or hardware dispatch in M004.6. |

## M004.6.1 Groq Diagnostic Compatibility

| Check | Result |
|---|---|
| Direct user-run Groq text and synthetic native call | PASS — HTTP 200 for both. The tools response returned one valid required-argument call. |
| Historical Python diagnostic | HTTP 403, most recently in 1,594.9 ms. Root cause unresolved. |
| Corrected five-case diagnostic | BLOCKED — user-run A returned HTTP 403 in 347.9 ms despite matching the successful curl JSON. B–E did not run. |
| Tool-result continuation and production FR-02 | Unverified. M004.7 remains pending. |

## M004.6.2 Groq HTTP Transport Isolation

| Check | Result |
|---|---|
| Transport audit | Completed. Historical 403 root cause unresolved. |
| One-request comparison | PASS — user-run direct curl returned HTTP 200 over HTTP/2 with one valid native call in 491.3 ms. |
| Five-case synthetic verification | PARTIAL — user-run A–D passed, including call-ID-linked continuation with value 42. E returned only one of two expected calls. |
| Production integration and live FR-02 | This synthetic run carried no hardware evidence. The later M004.8 production result is recorded below. |

## M004.7 Production Groq and M004.8 Verification

Earlier milestone tables preserve the results measured at the time.
The current live verification status is below.

| Check | Result |
|---|---|
| Optional Groq integration and sequential flow | Implemented and exercised offline through the production adapter. |
| Sequential Case E live confirmation | PASS — user-run Ubuntu with HTTPX, two validated synthetic tools in three rounds, grounded continuation, no errors, 2,042.6 ms. |
| Real Groq hardware dispatch and continuation | PASS on WSL — all seven scenarios passed across the original run and retest. The original standalone memory HTTP 400 remains unexplained. |
| Mandatory functional requirements | FR-01 through FR-04 demonstrated. FR-02 live verified on WSL. |

## M009 Submission Preparation

| Check | Result |
|---|---|
| Setup, usage and demo | PASS — [README](../README.md) and [demo guide](DEMO_GUIDE.md) complete. |
| Results, architecture and limitations | PASS — [submission summary](SUBMISSION_SUMMARY.md) and evaluation record complete. Native Linux physical verification remains deferred. |
| Publication | Prepared for review. Stage, commit and push require user approval. |

**M007 acceptance: PASS for the authorized implementation and verification
scope.** Native Linux physical-hardware verification remains BLOCKED, and
M004.2 real-provider verification remains FAIL; neither is represented as
passed by M007 fixture or offline testing.
