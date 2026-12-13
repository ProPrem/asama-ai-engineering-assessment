import json
import sys
from types import SimpleNamespace
from urllib.request import Request

import pytest
from evaluation import groq_transport_probe as probe


def test_curl_uses_a_fixed_direct_route_and_stdin_credentials(monkeypatch):
    data = b'{"model":"fixture"}'
    request = Request(
        probe.ENDPOINT,
        data,
        {"Authorization": "Bearer fixture-key", "Content-Type": "application/json"},
    )
    monkeypatch.setenv("GROQ_API_KEY", "fixture-key")

    def fake_run(args, **kwargs):
        assert args[:4] == ["/usr/bin/curl", "-q", "--config", "-"]
        assert args[args.index("--noproxy") + 1] == "*"
        assert args[args.index("--proto") + 1] == "=https"
        assert args[-1] == probe.ENDPOINT
        assert "--insecure" not in args and "--location" not in args
        assert not any("fixture-key" in arg for arg in args)
        assert "GROQ_API_KEY" not in kwargs["env"]
        assert kwargs["timeout"] == 25
        config = kwargs["input"].decode()
        assert 'header = "Authorization: Bearer fixture-key"' in config
        body_line = config.splitlines()[-1].removeprefix("data-binary = ")
        assert json.loads(body_line).encode() == data
        return SimpleNamespace(returncode=0, stdout=b"{}\n200 2")

    monkeypatch.setattr(probe.subprocess, "run", fake_run)
    transport = probe.TransportProbe("curl")
    with transport.open(request, timeout=20) as response:
        assert response.status == 200
        assert response.read() == b"{}"
    assert transport.protocol == "HTTP/2"


def test_full_suite_explicitly_uses_curl(monkeypatch, capsys):
    def run(key, opener):
        assert key == "fixture-key"
        assert opener.transport == "curl"
        opener.protocol = "HTTP/2"
        return 1

    monkeypatch.setattr(probe, "run", run)
    monkeypatch.setenv("GROQ_API_KEY", "fixture-key")
    monkeypatch.setattr(
        sys, "argv", ["probe", "curl", "--confirm-free-tier", "--full-suite"]
    )

    assert probe.main() == 1
    assert json.loads(capsys.readouterr().out) == {
        "transport": "curl",
        "http_version": "HTTP/2",
    }


def test_full_suite_rejects_unverified_transport(monkeypatch):
    monkeypatch.setattr(
        sys, "argv", ["probe", "urllib", "--confirm-free-tier", "--full-suite"]
    )
    with pytest.raises(SystemExit) as error:
        probe.main()
    assert error.value.code == 2
