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
| M002-A06 | Native Linux physical-hardware validation. | BLOCKED — WSL/native Linux unavailable; synthetic Windows tests do not establish physical hardware facts. |
| M002-A07 | Ruff lint and format checks pass. | PASS — `All checks passed!`; `39 files already formatted` (exit code 0 each). |
