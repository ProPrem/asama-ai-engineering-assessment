# Environment Audit

## Audit Date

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
- WSL: not installed
- Linux distributions: none installed; online list cannot be queried until WSL is installed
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

## WSL Readiness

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

## Limitations

No native Linux runtime exists in this environment, so Linux command behavior,
WSL-specific virtualization and physical laptop hardware details could not be
audited. Windows optional-feature and firmware virtualization readiness also
remain unverified because the read-only queries required elevation or were
unavailable to the client. No system-level changes were made.

## M002 Parser Validation

M002 was validated on the Windows host using synthetic Linux command-output
fixtures only. The project-local Python 3.11 environment reported `16 passed`
for Pytest, `All checks passed!` for Ruff lint, and `39 files already formatted`
for Ruff format verification (exit code 0 for each). No Linux command was run to
collect hardware information. WSL remains absent, and native Linux
physical-hardware validation remains a final requirement or a disclosed
limitation.
