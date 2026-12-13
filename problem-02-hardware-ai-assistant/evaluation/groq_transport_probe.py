"""Run synthetic Groq diagnostics over an explicitly chosen transport."""

import argparse
import io
import json
import os
import re
import subprocess
from urllib.error import HTTPError
from urllib.request import ProxyHandler, build_opener

from evaluation.groq_diagnostic import (
    ENDPOINT,
    RESPONSE_LIMIT,
    NoRedirects,
    diagnose,
    lookup_request,
    run,
)

USER_AGENT = "hardware-assistant-groq-probe/1.0"


class TransportProbe:
    def __init__(self, transport):
        self.transport = transport
        self.protocol = None

    def open(self, request, timeout):
        if request.full_url != ENDPOINT or request.get_method() != "POST":
            raise ValueError("unexpected probe destination")
        if self.transport == "curl":
            return self.open_curl(request, timeout)
        request.add_header("User-Agent", USER_AGENT)
        if self.transport == "httpx":
            return self.open_httpx(request, timeout)
        opener = build_opener(ProxyHandler({}), NoRedirects())
        try:
            response = opener.open(request, timeout=timeout)
        except HTTPError as error:
            self.protocol = {10: "HTTP/1.0", 11: "HTTP/1.1"}.get(
                getattr(error.fp, "version", None)
            )
            raise
        self.protocol = {10: "HTTP/1.0", 11: "HTTP/1.1"}.get(response.version)
        return response

    def open_curl(self, request, timeout):
        key = request.get_header("Authorization").removeprefix("Bearer ")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,512}", key):
            raise ValueError("invalid credential format")
        config = (
            f'header = "Authorization: Bearer {key}"\n'
            'header = "Content-Type: application/json"\n'
            f"data-binary = {json.dumps(request.data.decode(), ensure_ascii=True)}\n"
        )
        try:
            result = subprocess.run(
                [
                    "/usr/bin/curl",
                    "-q",
                    "--config",
                    "-",
                    "--noproxy",
                    "*",
                    "--proto",
                    "=https",
                    "--silent",
                    "--max-time",
                    str(timeout),
                    "--max-filesize",
                    str(RESPONSE_LIMIT),
                    "--write-out",
                    "\n%{http_code} %{http_version}",
                    ENDPOINT,
                ],
                input=config.encode(),
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                timeout=timeout + 5,
                check=False,
                env={k: v for k, v in os.environ.items() if k != "GROQ_API_KEY"},
            )
        except subprocess.TimeoutExpired:
            raise OSError("curl timeout") from None
        if result.returncode:
            raise OSError("curl request failed")
        body, _, metadata = result.stdout.rpartition(b"\n")
        match = re.fullmatch(rb"([1-5][0-9]{2}) (1\.0|1\.1|2|3)", metadata)
        if match is None:
            raise ValueError("invalid curl response metadata")
        self.protocol = "HTTP/" + match[2].decode()
        return self.response(int(match[1]), body)

    def open_httpx(self, request, timeout):
        import httpx

        transport = httpx.HTTPTransport(verify=True, trust_env=False, retries=0)
        try:
            with (
                httpx.Client(
                    transport=transport,
                    trust_env=False,
                    follow_redirects=False,
                    timeout=timeout,
                ) as client,
                client.stream(
                    "POST",
                    ENDPOINT,
                    content=request.data,
                    headers={
                        **dict(request.header_items()),
                        "Accept-Encoding": "identity",
                    },
                ) as response,
            ):
                if response.http_version in {"HTTP/1.0", "HTTP/1.1", "HTTP/2"}:
                    self.protocol = response.http_version
                body = bytearray()
                for chunk in response.iter_raw(chunk_size=8192):
                    body.extend(chunk)
                    if len(body) > RESPONSE_LIMIT:
                        raise ValueError("response limit")
                return self.response(response.status_code, bytes(body))
        except httpx.HTTPError:
            raise OSError("httpx request failed") from None

    @staticmethod
    def response(status, body):
        if len(body) > RESPONSE_LIMIT:
            raise ValueError("response limit")
        stream = io.BytesIO(body)
        if not 200 <= status < 300:
            raise HTTPError(ENDPOINT, status, "request rejected", {}, stream)
        stream.status = status
        return stream


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("transport", choices=("curl", "urllib", "httpx"))
    parser.add_argument("--confirm-free-tier", action="store_true")
    parser.add_argument(
        "--full-suite",
        action="store_true",
        help="Run up to five cases using the verified direct curl transport.",
    )
    args = parser.parse_args()
    if not args.confirm_free_tier:
        parser.error("Explicit free-tier authorization is required.")
    if args.full_suite and args.transport != "curl":
        parser.error("The full suite requires the verified curl transport.")
    key = os.environ.get("GROQ_API_KEY", "").strip()
    if not key:
        parser.error("GROQ_API_KEY is unavailable in this terminal.")
    if args.transport == "httpx":
        from importlib.util import find_spec

        if find_spec("httpx") is None:
            parser.error("HTTPX is unavailable. No dependency was installed.")
    probe = TransportProbe(args.transport)
    if args.full_suite:
        exit_code = run(key, opener=probe)
        print(json.dumps({"transport": args.transport, "http_version": probe.protocol}))
        return exit_code
    message, tool = lookup_request()
    result = diagnose(
        probe, key, "A", [message], [tool], {"get_test_value": {"key": "alpha"}}
    )
    print(json.dumps({"transport": args.transport, "http_version": probe.protocol}))
    return int(result is None)


if __name__ == "__main__":
    raise SystemExit(main())
