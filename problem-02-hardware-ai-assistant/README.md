# Hardware AI Assistant

A future local, evidence-based assistant for answering hardware questions about a
Linux machine. M001 and M001.1 establish the project foundation, architecture,
corrective requirements traceability and environment readiness documentation.

Hardware command execution and LLM integration are not implemented in this
milestone. Do not begin live hardware inspection before M003's secure execution
boundary is implemented and verified.

## Development Environment

The current host is Windows 11. WSL is not installed. A project-local `.venv`
with declared dependencies is available; see
[`docs/ENVIRONMENT.md`](docs/ENVIRONMENT.md) for the audit and user-run WSL
installation steps.

Windows host checks do not validate physical Linux hardware. WSL 2 may expose
virtualized or incomplete hardware information; native Linux verification is
required for physical-hardware claims.

## Package

The Python package is located at `src/hardware_assistant`.

## Planned Setup

After M002 and later milestones are implemented, use the project documentation
and the package configuration in `pyproject.toml` for setup instructions.
