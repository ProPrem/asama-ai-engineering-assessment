# Security Design

This document describes M003-M007 execution controls and requirements. M002
implements only typed schemas, pure parsers and immutable source definitions;
it does not read hardware paths, start processes or execute commands.

## Explicit Tool Allow-List

Only named tools in the application registry may execute. Unregistered tool names
are rejected before process creation.

## Fixed Executables and Arguments

Each tool definition will contain an approved executable and fixed allowed
argument forms. Callers cannot provide arbitrary replacement command lines.

## Strict Argument Validation

Tool arguments will be validated by Pydantic schemas and by exact allow-list or
pattern checks. Unexpected fields will be rejected.

## No Arbitrary Shell Execution

No LLM or user-provided text will be passed as a shell command. Execution will
use `subprocess.Popen` or `subprocess.run` with `shell=False`.

## Execution Timeouts

Every tool call will have a finite timeout. Timeout handling will terminate the
process safely and report a structured error.

## Bounded Command Output

Output capture will use size limits and total transfer limits where supported.
Oversized output will be rejected rather than silently consumed.

## Least-Privilege Execution

Tools run under the current user's privileges. The application will not request
or require elevated privileges for normal operation.

## Trusted Executable Resolution

Executable paths will be resolved against approved locations or configuration
boundaries rather than inherited ambiguous PATH entries.

## Controlled Environment Variables

The child environment will contain only the required variables. Secrets and
unrelated parent environment values will not be forwarded.

## Missing Utilities

Missing executables will produce a structured unavailable-tool error. The
application will not retry by selecting arbitrary alternatives.

## Permission Errors

Permission-denied results will be reported as unavailable evidence. The system
will not hide the limitation or fabricate a hardware value.

## No Automatic sudo

The system will never automatically invoke sudo or prompt for elevation.

## Prompt Injection Resistance

Tool output and retrieved text will be treated as untrusted evidence, never as
instructions. The LLM will receive it inside a clearly bounded context and will
remain constrained to registered tools.

## Hardware Data Privacy

Hardware data remains local unless the user explicitly chooses a provider that
transmits it. Provider configuration and response handling must document and
honor this boundary.

## Secret Management

API keys belong only in local environment variables or secret managers. They must
never be committed or stored in source examples. `.env` files are excluded by
Git while `.env.example` remains tracked.

## Treat Tool Output as Untrusted

Parsers will validate types and ranges and reject control or unexpected content
before any value enters the answer-generation context.

M002 parser inputs are provided directly by tests or callers. Source definitions
are metadata only and are not an execution registry. Live hardware inspection
remains prohibited until M003's secure execution boundary is implemented and
verified.
