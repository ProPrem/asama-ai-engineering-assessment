from __future__ import annotations

import os
import unicodedata
from dataclasses import dataclass
from typing import Annotated

import typer
from rich.console import Console
from rich.text import Text

from hardware_assistant import __version__
from hardware_assistant.agent.contracts import (
    AgentLimits,
    AgentResponse,
    AgentResponseStatus,
)
from hardware_assistant.agent.orchestrator import AgentOrchestrator
from hardware_assistant.config import LLMConfiguration, ProviderKind
from hardware_assistant.conversation import (
    ConversationLimits,
    ConversationManager,
)
from hardware_assistant.llm.contracts import ProviderFailure
from hardware_assistant.llm.factory import create_provider
from hardware_assistant.tools.service import HardwareToolService

_APP_NAME = "Hardware AI Assistant"
_COMMAND_HELP = (
    "/help   Show chat commands\n"
    "/clear  Forget all in-memory conversation context\n"
    "/status Show sanitized provider and session status\n"
    "/exit   Exit the application"
)


@dataclass(slots=True)
class _AppState:
    configuration: LLMConfiguration
    orchestrator: AgentOrchestrator
    console: Console
    conversation: ConversationManager
    last_runtime: str | None = None


app = typer.Typer(
    add_completion=False,
    name="hardware-assistant",
    help=(
        "Inspect hardware using registered evidence tools.\n\n"
        "Run `python -m hardware_assistant` for interactive chat or "
        '`python -m hardware_assistant ask "What CPU do I have?"` for one '
        "question."
    ),
    invoke_without_command=True,
    no_args_is_help=False,
)


@app.callback()
def app_callback(
    context: typer.Context,
    provider: Annotated[
        ProviderKind | None,
        typer.Option(
            "--provider",
            case_sensitive=False,
            help="Select fake, gemini, ollama, or groq; otherwise use LLM_PROVIDER.",
        ),
    ] = None,
    model: Annotated[
        str | None,
        typer.Option("--model", help="Explicit provider model; otherwise LLM_MODEL."),
    ] = None,
    verbose: Annotated[
        bool, typer.Option("--verbose", help="Show diagnostics in interactive chat.")
    ] = False,
) -> None:
    console = Console()
    try:
        environment = os.environ.copy()
        if provider is not None:
            environment["LLM_PROVIDER"] = provider.value
        if model is not None:
            environment["LLM_MODEL"] = model
        configuration = LLMConfiguration.from_env(environment)
        llm_provider = create_provider(configuration)
    except ValueError as error:
        _print_error(console, f"Configuration error: {error}")
        raise typer.Exit(code=2) from None
    except ProviderFailure as error:
        _print_error(
            console,
            f"Provider configuration error ({error.error.category.value}): "
            f"{error.error.message}",
        )
        raise typer.Exit(code=2) from None

    state = _AppState(
        configuration=configuration,
        orchestrator=AgentOrchestrator(
            llm_provider,
            HardwareToolService(),
            limits=AgentLimits(max_output_tokens=configuration.max_output_tokens),
            provider_kind=configuration.provider,
        ),
        console=console,
        conversation=ConversationManager(ConversationLimits()),
    )
    context.obj = state
    if context.invoked_subcommand is None:
        try:
            _print_banner(state)
            _interactive_chat(state, verbose=verbose)
        except typer.Exit:
            raise
        except Exception:
            _print_error(
                console,
                "Unexpected internal error. The session was stopped without "
                "displaying a traceback.",
            )
            raise typer.Exit(code=1) from None
        finally:
            state.orchestrator.close()


@app.command("ask")
def ask_question(
    context: typer.Context,
    question: Annotated[
        str,
        typer.Argument(help="A single hardware question."),
    ],
    verbose: Annotated[
        bool,
        typer.Option(
            "--verbose",
            help="Show evidence references, warnings, structured errors and status.",
        ),
    ] = False,
) -> None:
    state = _get_state(context)
    try:
        _print_banner(state)
        if not question.strip():
            _print_error(state.console, "A non-empty question is required.")
            raise typer.Exit(code=2)
        if len(question) > state.conversation.limits.max_question_length:
            _print_error(
                state.console,
                "Question exceeds the 4,096-character limit; it was not sent.",
            )
            raise typer.Exit(code=2)
        result = _answer(state, question, verbose=verbose)
        if result is not None and result.status == AgentResponseStatus.ERROR:
            raise typer.Exit(code=1)
    except typer.Exit:
        raise
    except (EOFError, KeyboardInterrupt):
        _print_status(state.console, "Interrupted; exiting.")
        raise typer.Exit(code=130) from None
    except Exception:
        _print_error(
            state.console,
            "Unexpected internal error. The request ended without displaying "
            "a traceback.",
        )
        raise typer.Exit(code=1) from None
    finally:
        state.orchestrator.close()


def main() -> None:
    app()


def _get_state(context: typer.Context) -> _AppState:
    if not isinstance(context.obj, _AppState):
        raise typer.Exit(code=2)
    return context.obj


def _print_banner(state: _AppState) -> None:
    console = state.console
    console.print(Text(f"{_APP_NAME} v{__version__}", style="bold cyan"))
    console.print(
        Text(
            "Provider: "
            f"{state.configuration.provider.value} | Model: "
            f"{state.configuration.model or _default_model_label(state)}"
        )
    )
    if state.configuration.provider == ProviderKind.FAKE:
        console.print(
            Text(
                "OFFLINE SIMULATION - the fake provider performs no AI inference.",
                style="bold yellow",
            )
        )
    elif state.configuration.provider == ProviderKind.GEMINI:
        console.print(
            Text(
                "Privacy: prompts, retained conversation context and normalized "
                "evidence may be sent to Google's cloud service.",
                style="yellow",
            )
        )
    elif state.configuration.provider == ProviderKind.GROQ:
        console.print(
            Text(
                "Privacy: prompts, retained conversation context and normalized "
                "evidence may be sent to GroqCloud.",
                style="yellow",
            )
        )
    else:
        console.print(
            Text(
                "Privacy: Ollama is configured for a loopback-only local endpoint; "
                "this application will not download models.",
                style="yellow",
            )
        )
    console.print(Text("Runtime: not established until inspection evidence returns."))


def _default_model_label(state: _AppState) -> str:
    if state.configuration.provider == ProviderKind.FAKE:
        return "simulated"
    return "not configured"


def _interactive_chat(state: _AppState, *, verbose: bool = False) -> None:
    console = state.console
    console.print(Text("Ask a hardware question, or enter /help.", style="dim"))
    while True:
        try:
            console.print(Text("You> ", style="bold green"), end="")
            question = input()
        except (EOFError, KeyboardInterrupt):
            _print_status(
                console,
                "Exiting. Conversation history remains in memory only.",
            )
            return

        if not question.strip():
            _print_status(console, "Please enter a hardware question.")
            continue
        if question.lstrip().startswith("/"):
            command = question.strip()
            if command == "/help":
                console.print(Text(_COMMAND_HELP))
            elif command == "/clear":
                state.conversation.clear()
                state.last_runtime = None
                _print_status(console, "Conversation context cleared.")
            elif command == "/status":
                _print_session_status(state)
            elif command == "/exit":
                _print_status(
                    console,
                    "Exiting. Conversation history remains in memory only.",
                )
                return
            else:
                _print_status(
                    console,
                    "Unknown chat command. Use /help to see commands.",
                )
            continue

        if len(question) > state.conversation.limits.max_question_length:
            _print_error(
                console,
                "Question exceeds the 4,096-character limit; it was not sent.",
            )
            continue
        _answer(state, question, verbose=verbose)


def _answer(
    state: _AppState,
    question: str,
    *,
    verbose: bool = False,
) -> AgentResponse | None:
    if not question.strip():
        _print_status(state.console, "Please enter a non-empty hardware question.")
        return None
    if len(question) > state.conversation.limits.max_question_length:
        _print_error(
            state.console,
            "Question exceeds the 4,096-character limit; it was not sent.",
        )
        return None
    resolution = state.conversation.resolve(question)
    if resolution.clarification is not None:
        state.conversation.record(question, resolution.clarification, ())
        state.console.print(Text(_safe_display_text(resolution.clarification)))
        return None

    context = state.conversation.provider_context()
    response = state.orchestrator.answer(
        resolution.effective_question,
        conversation_context=context if state.conversation.exchanges else None,
    )
    state.conversation.record(
        question,
        response.answer,
        resolution.topics,
    )
    state.last_runtime = response.runtime.value
    _render_response(state.console, response, verbose=verbose)
    return response


def _render_response(
    console: Console,
    response: AgentResponse,
    *,
    verbose: bool = False,
) -> None:
    console.print(Text(_safe_display_text(response.answer)))
    if not verbose:
        return
    if response.provider == ProviderKind.GROQ:
        completion = "complete" if response.provider_completed else "incomplete"
        console.print(
            Text(
                f"Provider rounds: {response.provider_round_count}. "
                f"Hardware dispatches: {response.tool_call_count}. "
                f"Provider completion: {completion}."
            )
        )
    for reference in response.evidence_references:
        console.print(
            Text(
                _safe_display_text(
                    f"Evidence {reference.reference_id}: {reference.tool_id} "
                    f"({reference.status.value}; runtime {reference.runtime.value})"
                ),
                style="dim",
            )
        )
    for warning in response.warnings:
        console.print(Text(_safe_display_text(f"Warning: {warning}"), style="yellow"))
    for error in response.errors:
        category = (
            error.provider_category.value
            if error.provider_category is not None
            else error.hardware_category.value
            if error.hardware_category is not None
            else error.code.value
        )
        console.print(
            Text(
                _safe_display_text(
                    f"Error ({error.code.value}/{category}): {error.message}"
                ),
                style="red",
            )
        )
    if response.runtime.value != "unknown":
        console.print(Text(f"Runtime: {response.runtime.value}"))
    if response.simulation_indicator:
        console.print(
            Text(
                "OFFLINE SIMULATION - no real AI inference was performed.",
                style="bold yellow",
            )
        )
    if response.physical_hardware_verification_status.value != "verified":
        console.print(
            Text(
                "Physical hardware verification: "
                f"{response.physical_hardware_verification_status.value}.",
                style="yellow",
            )
        )


def _print_session_status(state: _AppState) -> None:
    _print_status(
        state.console,
        "Provider: "
        f"{state.configuration.provider.value}; model: "
        f"{state.configuration.model or _default_model_label(state)}; "
        f"exchanges: {len(state.conversation.exchanges)}/"
        f"{state.conversation.limits.max_exchanges}; "
        f"context: {state.conversation.context_bytes}/"
        f"{state.conversation.limits.max_context_bytes} bytes; "
        f"runtime: {state.last_runtime or 'not established'}.",
    )


def _print_status(console: Console, message: str) -> None:
    console.print(Text(_safe_display_text(message), style="cyan"))


def _print_error(console: Console, message: str) -> None:
    console.print(Text(_safe_display_text(message), style="red"))


def _safe_display_text(value: str) -> str:
    return "".join(
        character
        if character == "\n" or not unicodedata.category(character).startswith("C")
        else " "
        for character in value
    )
