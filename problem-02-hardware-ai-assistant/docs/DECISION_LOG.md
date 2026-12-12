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
