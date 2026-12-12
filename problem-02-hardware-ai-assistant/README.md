# Hardware AI Assistant

A local, evidence-based assistant for answering hardware questions about a Linux
machine. M001/M001.1 established the project foundation; M002 adds typed
hardware evidence schemas, pure parsers, fixed source definitions and synthetic
fixture tests.

M002 is parser-only: it does not read host hardware, execute commands or
integrate an LLM. Hardware command execution and LLM integration remain future
work. Do not begin live hardware inspection before M003's secure execution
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

Parser tests use synthetic Linux-output fixtures in
`tests/fixtures/synthetic/`. Passing these tests does not validate native Linux
hardware access or physical laptop hardware.

## Planned Setup

For the current parser-only development environment, install the declared
project dependencies from `pyproject.toml`. End-user application setup
instructions will be completed in a later milestone.
