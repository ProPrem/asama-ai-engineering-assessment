import io
import json
from urllib.error import HTTPError

import pytest
from evaluation import groq_diagnostic as groq


def test_case_a_matches_successful_curl_payload(monkeypatch, capsys):
    class ForbiddenOpener:
        def open(self, request, timeout):
            assert request.full_url == groq.ENDPOINT
            assert request.get_method() == "POST"
            assert request.get_header("Authorization") == "Bearer fixture-key"
            assert request.get_header("Content-type") == "application/json"
            assert timeout == 20
            assert json.loads(request.data) == {
                "model": "openai/gpt-oss-20b",
                "messages": [
                    {
                        "role": "user",
                        "content": (
                            "Use the get_test_value function to retrieve the value "
                            "for key alpha."
                        ),
                    }
                ],
                "tools": [
                    {
                        "type": "function",
                        "function": {
                            "name": "get_test_value",
                            "description": "Retrieve a synthetic test value.",
                            "parameters": {
                                "type": "object",
                                "properties": {"key": {"type": "string"}},
                                "required": ["key"],
                            },
                        },
                    }
                ],
                "tool_choice": "auto",
                "max_completion_tokens": 256,
            }
            raise HTTPError(
                groq.ENDPOINT,
                403,
                "private detail",
                {},
                io.BytesIO(
                    b'{"error":{"code":"model_permission_blocked_project",'
                    b'"message":"private detail"}}'
                ),
            )

    monkeypatch.setattr(groq, "build_opener", lambda *_: ForbiddenOpener())

    assert groq.run("fixture-key") == 1
    output = capsys.readouterr().out
    assert "private detail" not in output
    assert "fixture-key" not in output
    record = json.loads(output)
    assert record["case"] == "A"
    assert record["http_status"] == 403
    assert record["provider_error_code"] == "model_permission_blocked_project"


@pytest.mark.parametrize(
    ("arguments", "call_id"),
    [
        ('{"key":"alpha","key":"alpha"}', "fc_test"),
        ('{"key":"alpha","extra":1}', "fc_test"),
        ('{"key":"alpha"}', "invalid id"),
    ],
)
def test_case_a_rejects_malformed_calls(arguments, call_id):
    calls = [
        {
            "type": "function",
            "id": call_id,
            "function": {"name": "get_test_value", "arguments": arguments},
        }
    ]
    assert not groq.check_calls(calls, {"get_test_value": {"key": "alpha"}}, {})


def test_five_cases_preserve_the_actual_call_id_in_continuation(monkeypatch, capsys):
    bodies = []

    class Response(io.BytesIO):
        status = 200

    class Opener:
        def open(self, request, timeout):
            body = json.loads(request.data)
            bodies.append(body)
            index = len(bodies)
            if index == 2:
                message = {"content": "42"}
                reason = "stop"
            else:
                message = {
                    "tool_calls": [
                        {
                            "id": f"fc_{index}_{number}",
                            "type": "function",
                            "function": {
                                "name": tool["function"]["name"],
                                "arguments": '{"key":"alpha"}' if index == 1 else "{}",
                            },
                        }
                        for number, tool in enumerate(body["tools"])
                    ]
                }
                reason = "tool_calls"
            return Response(
                json.dumps(
                    {
                        "model": groq.MODEL,
                        "choices": [{"message": message, "finish_reason": reason}],
                    }
                ).encode()
            )

    monkeypatch.setattr(groq, "build_opener", lambda *_: Opener())

    assert groq.run("fixture-key") == 0
    assert len(bodies) == 5
    continuation = bodies[1]
    assert continuation["tool_choice"] == "none"
    assert continuation["messages"][1]["tool_calls"][0]["id"] == "fc_1_0"
    result = continuation["messages"][2]
    assert result["role"] == "tool"
    assert result["tool_call_id"] == "fc_1_0"
    assert json.loads(result["content"]) == {"value": 42}
    records = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert [record["native_calls"] for record in records] == [1, 0, 1, 1, 2]
    assert records[1]["continuation"] is True
