"""Bounded synthetic GroqCloud tool-call probe. No tool execution."""

import argparse
import json
import os
import re
from time import monotonic
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from hardware_assistant.llm.tool_contracts import (
    ProviderToolNameMap,
    provider_tool_declarations,
)

MODEL = "openai/gpt-oss-20b"
ENDPOINT = "https://api.groq.com/openai/v1/chat/completions"
RESPONSE_LIMIT = 128 * 1024


class NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def function(name, description, properties):
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": list(properties),
                "additionalProperties": False,
            },
        },
    }


def registered_declaration(tool_id):
    mapping = ProviderToolNameMap()
    name = mapping.provider_name(tool_id)
    declaration = next(
        item
        for item in provider_tool_declarations(name_map=mapping)
        if item.name == name
    )
    return {"type": "function", "function": declaration.model_dump(mode="json")}


def unique_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate JSON members")
    return result


def check_calls(calls, expected, record):
    record["native_calls"] = len(calls)
    names = []
    ids = []
    arguments_valid = True
    for call in calls:
        details = call["function"]
        name = details["name"]
        names.append(name)
        ids.append(call.get("id"))
        try:
            arguments = json.loads(
                details["arguments"], object_pairs_hook=unique_object
            )
        except (ValueError, TypeError, RecursionError):
            arguments_valid = False
        else:
            arguments_valid &= name in expected and arguments == expected[name]
    id_valid = all(
        isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,128}", value)
        for value in ids
    ) and len(set(ids)) == len(ids)
    record["function_names_valid"] = set(names) == set(expected) and len(names) == len(
        expected
    )
    record["arguments_valid"] = (
        bool(calls) and arguments_valid if expected else not calls
    )
    record["tool_call_ids_valid"] = bool(calls) and id_valid if expected else None
    return (
        record["function_names_valid"]
        and record["arguments_valid"]
        and id_valid
        and all(call.get("type") == "function" for call in calls)
    )


def diagnose(opener, key, case, messages, tools, expected):
    payload = {
        "model": MODEL,
        "messages": messages,
        "tools": tools,
        "tool_choice": "auto" if expected else "none",
        "max_completion_tokens": 256,
    }
    record = {
        "case": case,
        "model": MODEL,
        "http_status": None,
        "native_calls": None,
        "function_names_valid": None,
        "arguments_valid": None,
        "tool_call_ids_valid": None,
        "continuation": None,
    }
    start = monotonic()
    message = None
    try:
        request = Request(
            ENDPOINT,
            json.dumps(payload).encode(),
            {"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            method="POST",
        )
        with opener.open(request, timeout=20) as response:
            record["http_status"] = response.status
            raw = response.read(RESPONSE_LIMIT + 1)
        if len(raw) > RESPONSE_LIMIT:
            raise ValueError("response limit")
        data = json.loads(raw)
        if data["model"] != MODEL:
            raise ValueError("unexpected model identifier")
        usage = data.get("usage") or {}
        record["tokens"] = {
            name: usage[name]
            for name in ("prompt_tokens", "completion_tokens", "total_tokens")
            if type(usage.get(name)) is int and usage[name] >= 0
        }
        choice = data["choices"][0]
        reply = choice["message"]
        calls = reply.get("tool_calls")
        if calls is None:
            calls = []
        if not isinstance(calls, list):
            raise ValueError("invalid tool call list")
        valid = check_calls(calls, expected, record)
        if case == "B":
            record["continuation"] = (
                valid
                and choice["finish_reason"] == "stop"
                and reply.get("content", "").strip() == "42"
            )
            valid = record["continuation"]
        else:
            valid = valid and choice["finish_reason"] == "tool_calls"
        if valid:
            message = reply
        else:
            record["error"] = "unexpected_tool_calls_or_completion"
    except HTTPError as error:
        record["http_status"] = error.code
        record["error"] = {
            401: "authentication",
            402: "billing_required",
            403: "access_denied",
            429: "rate_limit_or_quota",
        }.get(error.code, "http_error")
        with error:
            if error.code == 403:
                try:
                    body = error.read(4097)
                    if len(body) <= 4096:
                        code = json.loads(body)["error"]["code"]
                        if code in (
                            "model_permission_blocked_org",
                            "model_permission_blocked_project",
                        ):
                            record["provider_error_code"] = code
                except (KeyError, OSError, TypeError, ValueError, RecursionError):
                    pass
    except (URLError, OSError):
        record["error"] = "transport_or_timeout"
    except (
        AttributeError,
        IndexError,
        KeyError,
        TypeError,
        ValueError,
        RecursionError,
    ):
        record["error"] = "invalid_response"
    record["elapsed_ms"] = round((monotonic() - start) * 1000, 1)
    record["passed"] = message is not None
    print(json.dumps(record), flush=True)
    return message


def lookup_request():
    lookup = function(
        "get_test_value",
        "Retrieve a synthetic test value.",
        {"key": {"type": "string"}},
    )
    # Match the successful curl declaration. check_calls still rejects extra keys.
    del lookup["function"]["parameters"]["additionalProperties"]
    first = {
        "role": "user",
        "content": (
            "Use the get_test_value function to retrieve the value for key alpha."
        ),
    }
    return first, lookup


def run(key, opener=None):
    if opener is None:
        opener = build_opener(ProxyHandler({}), NoRedirects())
    first, lookup = lookup_request()
    empty = function("inspect_test_value", "Get the synthetic test value.", {})
    cpu = registered_declaration("hardware.cpu.inspect")
    memory = registered_declaration("hardware.memory.inspect")
    reply = diagnose(
        opener, key, "A", [first], [lookup], {"get_test_value": {"key": "alpha"}}
    )
    if reply is None:
        return 1
    call_id = reply["tool_calls"][0]["id"]
    replay = {
        "role": "assistant",
        "content": None,
        "tool_calls": [
            {
                "type": "function",
                "id": call_id,
                "function": {"name": "get_test_value", "arguments": '{"key":"alpha"}'},
            }
        ],
    }
    result = {
        "role": "tool",
        "tool_call_id": call_id,
        "name": "get_test_value",
        "content": '{"value":42}',
    }
    reply_instruction = {
        "role": "user",
        "content": "Reply with only the synthetic value.",
    }
    if (
        diagnose(
            opener, key, "B", [first, replay, result, reply_instruction], [lookup], {}
        )
        is None
    ):
        return 1
    cases = (
        ("C", "Call inspect_test_value with no arguments.", [empty]),
        ("D", "For a fictional computer, request inspection of the CPU model.", [cpu]),
        (
            "E",
            "For a fictional computer, request both CPU model and OS-visible memory "
            "inspections in this response.",
            [cpu, memory],
        ),
    )
    for case, content, tools in cases:
        expected = {tool["function"]["name"]: {} for tool in tools}
        if (
            diagnose(
                opener,
                key,
                case,
                [{"role": "user", "content": content}],
                tools,
                expected,
            )
            is None
        ):
            return 1
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--confirm-free-tier",
        action="store_true",
        help="Authorize up to five synthetic requests on your confirmed free plan.",
    )
    if not parser.parse_args().confirm_free_tier:
        parser.error("Explicit free-tier authorization is required.")
    key = os.environ.get("GROQ_API_KEY", "").strip()
    if not key:
        parser.error("GROQ_API_KEY is unavailable in this terminal.")
    return run(key)


if __name__ == "__main__":
    raise SystemExit(main())
