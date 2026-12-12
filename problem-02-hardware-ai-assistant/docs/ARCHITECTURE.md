# Architecture

## System Overview

The system will separate user interaction, conversation state, agent decisions,
provider access, tool definitions, secure execution and hardware parsing.
The LLM may request application-defined tools but will never receive a shell or
arbitrary command interface.

## M002 Implementation Boundary

M002 implements typed evidence schemas, pure parsers and immutable source
definitions. Parsers accept caller-supplied output and do not read files, invoke
commands or collect live hardware information. The executor, registry, argument
validation, LLM and interactive application shown below remain future work.

## Component Responsibilities

| Component | Responsibility |
|---|---|
| CLI | Collect input and present answers and limitations. |
| Conversation | Preserve bounded session context and follow-up state. |
| Agent | Select required tools and produce evidence-based answers. |
| LLM | Generate tool calls and prose through a provider abstraction. |
| Tool registry | Define supported tools and expected arguments. |
| Argument validation | Validate tool names and arguments before execution. |
| Secure executor | Resolve trusted executables and run fixed arguments safely. |
| Hardware inspection | Translate normalized tool calls into OS evidence. |
| Parsers | Convert command output into Pydantic schemas. |
| Error handling | Report missing tools, permission limits and malformed output. |

## Architecture Diagram

```mermaid
flowchart LR
    U[User] --> CLI
    CLI --> Conversation
    Conversation --> Agent
    Agent --> LLM[LLM Provider Abstraction]
    LLM --> Agent
    Agent --> Registry[Tool Registry]
    Registry --> Validator[Argument Validator]
    Validator --> Executor[Secure Subprocess Executor]
    Executor --> Hardware[Linux Hardware Sources]
    Hardware --> Executor
    Executor --> Parsers
    Parsers --> Agent
    Agent --> CLI
```

## Natural-Language Processing Workflow

1. Receive a hardware question and recent conversation context.
2. Determine which evidence is relevant and available.
3. Select only registered tools with validated arguments.
4. Execute approved read-only commands.
5. Parse and normalize the output.
6. Use that evidence, plus explicit uncertainties, to generate an answer.
7. Return the answer and any limitations to the user.

## LLM Tool-Calling Sequence

```mermaid
sequenceDiagram
    participant User
    participant Agent
    participant Provider
    participant Registry
    participant Executor
    participant OS

    User->>Agent: Hardware question
    Agent->>Provider: Question and tool definitions
    Provider-->>Agent: Requested tool and arguments
    Agent->>Registry: Resolve registered tool
    Registry->>Registry: Validate arguments
    Registry->>Executor: Execute fixed tool definition
    Executor->>OS: Fixed executable, no shell
    OS-->>Executor: Read-only output
    Executor-->>Registry: Bounded result or error
    Registry-->>Agent: Parsed evidence
    Agent->>Provider: Evidence and answer constraints
    Provider-->>Agent: Grounded response text
    Agent-->>User: Answer and evidence status
```

## Hardware Inspection Workflow

Each future inspection tool will have a fixed executable and fixed permitted
argument forms. M002 source definitions document those choices without
executing them. Output parsers normalize supplied values and retain evidence
source metadata.
The application will distinguish unavailable data from a value that is zero or
false, and will not infer physical upgrade limits solely from virtualized data.

## Trust Boundaries

- User prompts are untrusted.
- Tool names and arguments are untrusted until validated.
- Command output is untrusted until parsed and schema-validated.
- LLM output is untrusted until presented as prose with source evidence.
- OS binaries and environment configuration are considered security-sensitive.

## Error-Handling Strategy

Failures will produce structured, user-readable categories: missing utility,
permission denied, timeout, malformed output, unsupported distribution,
unavailable evidence and provider failure. The assistant must not silently invent
hardware values.

## LLM Provider Abstraction

Providers will implement a common interface that accepts conversation messages
and tool definitions, and returns either a tool request or final text. Provider
implementations will not execute commands directly.

## Native Linux and WSL Limitations

Native Linux is the target runtime. WSL 2 may expose virtual CPU, memory and GPU
data rather than exact physical laptop details. WSL information must be labeled
as virtualized, and BIOS, motherboard and RAM-slot claims must not be presented
as verified physical facts.

## Why Arbitrary Commands Are Forbidden

Allowing the LLM to execute arbitrary shell text would introduce prompt-injection
risk and expose the machine to unintended actions. A tool registry with fixed
executables, strict arguments and shell=False keeps the LLM within a constrained
read-only inspection surface.
