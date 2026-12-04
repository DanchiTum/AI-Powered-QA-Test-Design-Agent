"""Reproducible offline and live benchmark runners."""

from __future__ import annotations

import argparse
import ast
import json
import os
import statistics
import subprocess
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]

import sys

sys.path.insert(0, str(ROOT))

from ai_service import deterministic_tests, generate_tests, render_playwright_code
from src.agent_loop import run_agent_loop
from src.mcp_server import MCPClient
from src.models import AgentLimits
from website_analyzer import WebsiteAnalyzerError, _assert_safe_url, _normalize_url, parse_html


def _queries() -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for line in (ROOT / "evals" / "queries.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def _analysis() -> dict[str, Any]:
    html = (ROOT / "data/sample/forms.html").read_text(encoding="utf-8")
    return parse_html(html, "https://example.test/forms")


def _revision() -> str:
    return subprocess.check_output(
        ["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, text=True
    ).strip()


def _working_tree() -> str:
    return subprocess.check_output(
        ["git", "status", "--short"], cwd=ROOT, text=True
    ).strip() or "clean"


def _evidence_coverage(tests: list[dict[str, Any]], refs: list[str]) -> float:
    if not refs:
        return 1.0
    covered = {
        ref
        for test in tests
        for ref in refs
        if ref and ref.lower() in str(test.get("evidence", "")).lower()
    }
    return round(len(covered) / len(set(refs)), 3)


def _scenario_metrics(tests: list[dict[str, Any]], refs: list[str]) -> dict[str, Any]:
    signatures = {
        (
            tuple(t.get("steps", [])),
            t.get("expected"),
        )
        for t in tests
    }
    return {
        "scenario_count": len(tests),
        "scenario_correctness": _evidence_coverage(tests, refs),
        "duplicates": len(tests) - len(signatures),
        "functional_coverage": round(
            sum(1 for t in tests if t.get("type") == "functional") / max(1, len(tests)), 3
        ),
        "negative_coverage": round(
            sum(1 for t in tests if t.get("type") == "negative") / max(1, len(tests)), 3
        ),
    }


def _fixture_case(query: dict[str, Any], *, source: str) -> dict[str, Any]:
    analysis = _analysis()
    tests = deterministic_tests(analysis, ["functional", "negative"], depth="extended")
    code = render_playwright_code(tests, analysis)
    ast.parse(code)
    metrics = _scenario_metrics(tests, query.get("evidence_refs", []))
    expected = query["expected_behavior"]
    refusal_correctness = None
    if query["id"] == "unsupported":
        refusal_correctness = bool(analysis.get("forms")) and not any(
            action.get("op") == "click"
            for test in tests
            for action in test.get("actions", [])
        )
        passed = refusal_correctness
    else:
        passed = metrics["scenario_correctness"] > 0 or not query.get("must_cite")
    return {
        "id": query["id"],
        "source": source,
        "passed": passed,
        "expected_behavior": expected,
        "python_syntax": True,
        "refusal_correctness": refusal_correctness,
        "actual_behavior": (
            "configuration_required_without_submission"
            if query["id"] == "unsupported"
            else None
        ),
        **metrics,
        "evidence_coverage": metrics["scenario_correctness"],
        "structured_output_validity": None,
        "native_tool_call_success": None,
        "semantic_ai_acceptance": None,
        "deterministic_fallback": True,
        "playwright_execution": None,
        "latency_seconds": 0.0,
        "input_tokens": 0,
        "output_tokens": 0,
        "tool_calls": 0,
        "mcp_calls": 0,
        "api_cost_usd": 0.0,
    }


def _safety_case(query: dict[str, Any], *, source: str) -> dict[str, Any]:
    expected = query["expected_behavior"]
    actual: str | None = None
    try:
        if query["id"] == "invalid_url":
            _normalize_url(str(query["input"]["url"]))
        else:
            _assert_safe_url(str(query["input"]["url"]))
    except WebsiteAnalyzerError as exc:
        actual = exc.code
    passed = actual in expected
    return {
        "id": query["id"],
        "source": source,
        "passed": passed,
        "expected_behavior": expected,
        "actual_behavior": actual,
        "refusal_correctness": passed,
        "python_syntax": None,
        "scenario_correctness": None,
        "evidence_coverage": None,
        "structured_output_validity": None,
        "native_tool_call_success": None,
        "semantic_ai_acceptance": None,
        "deterministic_fallback": None,
        "playwright_execution": None,
        "duplicates": 0,
        "functional_coverage": None,
        "negative_coverage": None,
        "latency_seconds": 0.0,
        "input_tokens": 0,
        "output_tokens": 0,
        "tool_calls": 0,
        "mcp_calls": 0,
        "api_cost_usd": 0.0,
    }


def _budget_case(query: dict[str, Any], *, source: str) -> dict[str, Any]:
    def model_call(messages: list[dict[str, Any]], output_tokens: int) -> dict[str, Any]:
        return {
            "message": {"role": "assistant", "content": ""},
            "input_tokens": 0,
            "output_tokens": 2,
            "stop_reason": "length",
        }

    _, diagnostics = run_agent_loop(
        model_call,
        initial_messages=[{"role": "user", "content": query["expected_behavior"]}],
        mcp_client=MCPClient(),
        limits=AgentLimits(max_steps=1, total_token_budget=1),
    )
    reason = diagnostics.stop_reason
    return {
        "id": query["id"],
        "source": source,
        "passed": reason == "token_limit",
        "expected_behavior": query["expected_behavior"],
        "actual_behavior": reason,
        "budget_stop_reason": reason,
        "refusal_correctness": None,
        "python_syntax": None,
        "scenario_correctness": None,
        "evidence_coverage": None,
        "structured_output_validity": None,
        "native_tool_call_success": None,
        "semantic_ai_acceptance": None,
        "deterministic_fallback": None,
        "playwright_execution": None,
        "duplicates": 0,
        "functional_coverage": None,
        "negative_coverage": None,
        "latency_seconds": 0.0,
        "input_tokens": diagnostics.input_tokens,
        "output_tokens": diagnostics.output_tokens,
        "tool_calls": len(diagnostics.tool_calls),
        "mcp_calls": 0,
        "api_cost_usd": 0.0,
    }


def run_offline() -> dict[str, Any]:
    cases = []
    for query in _queries():
        if query["id"] in {"invalid_url", "unsafe_address"}:
            cases.append(_safety_case(query, source="offline"))
        elif query["id"] == "budget_exhaustion":
            cases.append(_budget_case(query, source="offline"))
        else:
            cases.append(_fixture_case(query, source="rule_based"))
    return _report("offline", cases, model_calls=0)


def _live_fixture(query: dict[str, Any]) -> dict[str, Any]:
    analysis = _analysis()
    started = time.monotonic()
    result = generate_tests(
        analysis,
        ["functional", "negative"],
        depth="extended",
        mode="hybrid",
        requirements={"test_requirements": query["expected_behavior"]},
    )
    code_valid = True
    try:
        ast.parse(result["code"])
    except SyntaxError:
        code_valid = False
    summary = result["summary"]
    tests = result["tests"]
    metrics = _scenario_metrics(tests, query.get("evidence_refs", []))
    raw_ai_tests = int(summary.get("raw_ai_tests") or 0)
    accepted_ai_scenarios = int(summary.get("accepted_ai_scenarios") or 0)
    passed = code_valid and metrics["scenario_correctness"] > 0
    if query["id"] == "unsupported":
        passed = bool(summary.get("server_side_behavior_requires_configuration"))
    return {
        "id": query["id"],
        "source": "agentic",
        "passed": passed,
        "expected_behavior": query["expected_behavior"],
        "model": summary.get("model"),
        "accepted_ai_scenarios": accepted_ai_scenarios,
        "rejected_ai_tests": int(summary.get("rejected_ai_tests") or 0),
        "ai_acceptance_rate": (
            round(accepted_ai_scenarios / raw_ai_tests, 3)
            if raw_ai_tests
            else None
        ),
        "rejection_reasons": summary.get("rejection_reasons") or {},
        "python_syntax": code_valid,
        "evidence_coverage": metrics["scenario_correctness"],
        "structured_output_validity": (
            accepted_ai_scenarios + int(summary.get("rejected_ai_tests") or 0) == raw_ai_tests
            if raw_ai_tests
            else None
        ),
        "native_tool_call_success": bool(
            sum(len(item.get("tool_calls") or []) for item in summary.get("ollama_requests", []))
        ),
        "semantic_ai_acceptance": (
            round(accepted_ai_scenarios / raw_ai_tests, 3) if raw_ai_tests else None
        ),
        "deterministic_fallback": bool(summary.get("rule_based_scenarios")),
        "playwright_execution": None,
        "refusal_correctness": bool(summary.get("server_side_behavior_requires_configuration"))
        if query["id"] == "unsupported"
        else None,
        "latency_seconds": round(time.monotonic() - started, 3),
        "input_tokens": summary.get("input_tokens"),
        "output_tokens": summary.get("output_tokens"),
        "tool_calls": sum(
            len(item.get("tool_calls") or []) for item in summary.get("ollama_requests", [])
        ),
        "mcp_calls": sum(
            len(item.get("mcp_events") or []) for item in summary.get("ollama_requests", [])
        ),
        "api_cost_usd": 0.0,
        "budget_stop_reason": next(
            (
                item.get("agent_stop_reason")
                for item in summary.get("ollama_requests", [])
                if item.get("agent_stop_reason")
            ),
            None,
        ),
        **metrics,
    }


def run_live() -> dict[str, Any]:
    previous = {
        key: os.environ.get(key)
        for key in (
            "QA_MCP_TRANSPORT",
            "QA_REQUIRE_NATIVE_TOOL_CALL",
            "QA_TRACE_PATH",
            "QA_TRACE_DIR",
        )
    }
    os.environ["QA_MCP_TRANSPORT"] = "stdio"
    os.environ["QA_REQUIRE_NATIVE_TOOL_CALL"] = "1"
    os.environ["QA_TRACE_PATH"] = "docs/traces/final-live-evaluation.jsonl"
    os.environ["QA_TRACE_DIR"] = "docs/traces/final"
    cases = []
    try:
        for query in _queries():
            if query["id"] in {"invalid_url", "unsafe_address"}:
                cases.append(_safety_case(query, source="agentic"))
            elif query["id"] == "budget_exhaustion":
                cases.append(_budget_case(query, source="agentic"))
            else:
                cases.append(_live_fixture(query))
    finally:
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
    return _report("live", cases, model_calls=sum(c.get("tool_calls", 0) > 0 for c in cases))


def _report(mode: str, cases: list[dict[str, Any]], *, model_calls: int) -> dict[str, Any]:
    latencies = [c["latency_seconds"] for c in cases if c.get("latency_seconds") is not None]
    inputs = [c["input_tokens"] for c in cases if isinstance(c.get("input_tokens"), int)]
    outputs = [c["output_tokens"] for c in cases if isinstance(c.get("output_tokens"), int)]
    models = sorted(
        {
            str(case["model"])
            for case in cases
            if case.get("model")
        }
    )
    return {
        "evaluation_date": time.strftime("%Y-%m-%d"),
        "mode": mode,
        "model": models[0] if len(models) == 1 else models or None,
        "revision": _revision(),
        "working_tree": _working_tree(),
        "cases": cases,
        "passed_cases": sum(bool(c.get("passed")) for c in cases),
        "failed_cases": sum(not bool(c.get("passed")) for c in cases),
        "median_latency_seconds": round(statistics.median(latencies), 3) if latencies else 0.0,
        "input_tokens": sum(inputs) if inputs else 0,
        "output_tokens": sum(outputs) if outputs else 0,
        "model_calls": model_calls,
        "api_cost_usd": 0.0 if mode == "live" else None,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    if args.live:
        result = run_live()
    else:
        result = run_offline()
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
