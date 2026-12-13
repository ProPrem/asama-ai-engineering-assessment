"""Run the M008 offline scenario matrix from the project directory."""

import argparse
import json
import math
import platform
import statistics
import sys
from pathlib import Path

import pytest

EVALUATION = Path(__file__).resolve().parent
PROJECT = EVALUATION.parent


def load_cases():
    with (EVALUATION / "cases.jsonl").open(encoding="utf-8") as stream:
        cases = [json.loads(line) for line in stream if line.strip()]
    if not cases or len({case["id"] for case in cases}) != len(cases):
        raise ValueError("Empty dataset or duplicate case ID")
    return cases


def node_id(case):
    if case["mode"] == "regression":
        return case["test"]
    return f"evaluation/scenario_probe.py::test_question[{case['id']}]"


class Reports:
    def __init__(self):
        self.outcomes = {}
        self.measurements = {}

    def pytest_runtest_logreport(self, report):
        if report.failed or report.skipped or report.when == "call":
            prior = self.outcomes.get(report.nodeid)
            if prior is None or prior == ("PASS", None) or report.failed:
                self.outcomes[report.nodeid] = (
                    ("FAIL", f"{report.when}_failed")
                    if report.failed
                    else ("BLOCKED", f"{report.when}_skipped")
                    if report.skipped
                    else ("PASS", None)
                )
        if report.when == "call":
            self.measurements[report.nodeid] = dict(report.user_properties)

    def result(self, case):
        node = node_id(case)
        outcomes = [
            outcome
            for key, outcome in self.outcomes.items()
            if key == node or key.startswith(f"{node}[")
        ]
        status, reason = next(
            (outcome for outcome in outcomes if outcome[0] == "FAIL"),
            next(
                (outcome for outcome in outcomes if outcome[0] == "BLOCKED"),
                ("PASS", None) if outcomes else ("BLOCKED", "no_test_result"),
            ),
        )
        return {
            "id": case["id"],
            "category": case["category"],
            "mode": case["mode"],
            "status": status,
            "reason": reason,
            **self.measurements.get(node, {}),
        }


def rate(checks):
    return {"passed": sum(checks), "evaluated": len(checks)}


def observation(results, key):
    samples = sorted(row[key] for row in results if key in row)
    if not samples:
        return {"samples": 0}
    return {
        "samples": len(samples),
        "median": statistics.median(samples),
        "p95_nearest_rank": samples[math.ceil(0.95 * len(samples)) - 1],
    }


def summarize(results):
    evaluated = [row for row in results if row["status"] != "BLOCKED"]
    fake = [row for row in evaluated if row["mode"] == "fake"]
    regression = [row for row in evaluated if row["mode"] == "regression"]
    return {
        "fake_scenario_pass_rate": rate([r["status"] == "PASS" for r in fake]),
        "registered_tool_selection": rate(
            [r["tool_selection"] for r in fake if "tool_selection" in r]
        ),
        "fixture_evidence_grounding": rate(
            [r["grounding"] for r in fake if "grounding" in r]
        ),
        "unsupported_claim_prevention": rate(
            [r["no_unsupported_claims"] for r in fake if "no_unsupported_claims" in r]
        ),
        "fake_refusal": rate(
            [r["status"] == "PASS" for r in fake if r["category"] == "security"]
        ),
        "fixture_security_regressions": rate(
            [r["status"] == "PASS" for r in regression if r["category"] == "security"]
        ),
        "conversation_regressions": rate(
            [
                r["status"] == "PASS"
                for r in regression
                if r["category"] == "conversation"
            ]
        ),
        "failure_handling_regressions": rate(
            [
                r["status"] == "PASS"
                for r in regression
                if r["category"] == "reliability"
            ]
        ),
        "unexpected_fake_dispatches": sum(
            r.get("unexpected_dispatches", 0) for r in fake
        ),
        "fake_dispatch_observations": sum("unexpected_dispatches" in r for r in fake),
        "fake_latency_ms": observation(fake, "latency_ms"),
        "fixture_inspection_ms": observation(fake, "inspection_ms"),
        "provider_rounds": observation(fake, "provider_rounds"),
        "tool_calls": observation(fake, "tool_calls"),
        "blocked": len(results) - len(evaluated),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", type=Path, help="Write results to this path")
    args = parser.parse_args()
    if Path.cwd().resolve() != PROJECT:
        parser.error("Run from the hardware assistant project directory")
    try:
        cases = load_cases()
    except (OSError, ValueError, KeyError):
        parser.error("Could not read the evaluation dataset")
    reports = Reports()
    nodes = list(dict.fromkeys(node_id(case) for case in cases))
    # The terminal plugin can print raw fixture failures. Only emit our status codes.
    code = pytest.main(
        ["-o", "addopts=", "-p", "no:terminal", "-p", "no:cacheprovider", *nodes],
        plugins=[reports],
    )
    results = [reports.result(case) for case in cases]
    metrics = summarize(results)
    output = {
        "environment": {
            "platform": platform.system(),
            "python": platform.python_version(),
        },
        "provider_modes": ["deterministic fake", "controlled fixture regressions"],
        "real_inference": "NOT EXECUTED",
        "metrics": metrics,
        "cases": results,
    }
    if args.json:
        args.json.write_text(json.dumps(output, indent=2) + "\n", encoding="utf-8")
        print(f"Machine-readable results written to {args.json}", file=sys.stderr)
    else:
        print(json.dumps(output, indent=2))
    for label, metric in metrics.items():
        print(f"{label} = {metric}", file=sys.stderr)
    for row in results:
        if row["reason"]:
            print(f"{row['id']} {row['status']} {row['reason']}", file=sys.stderr)
    if (
        code not in (pytest.ExitCode.OK, pytest.ExitCode.TESTS_FAILED)
        or metrics["blocked"]
    ):
        return 2
    return int(any(row["status"] == "FAIL" for row in results))


if __name__ == "__main__":
    raise SystemExit(main())
