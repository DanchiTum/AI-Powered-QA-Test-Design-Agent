"""Reproducible offline benchmark runner.

The offline mode intentionally measures deterministic generation only and never
pretends that an LLM or cloud provider was available.
"""

from __future__ import annotations

import argparse
import ast
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ai_service import deterministic_tests, render_playwright_code
from website_analyzer import parse_html


def _queries() -> list[dict]:
    return [
        json.loads(line)
        for line in (ROOT / "evals" / "queries.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def run_demo() -> dict:
    html = (ROOT / "data/sample/forms.html").read_text(encoding="utf-8")
    analysis = parse_html(html, "https://example.test/forms")
    started = time.monotonic()
    tests = deterministic_tests(analysis, ["functional", "negative"], depth="standard")
    code = render_playwright_code(tests, analysis)
    ast.parse(code)
    return {
        "scenario_count": len(tests),
        "python_syntax": "pass",
        "duration_seconds": round(time.monotonic() - started, 4),
        "source": "rule_based_only",
    }


def run_offline() -> dict:
    result = run_demo()
    result.update(
        {
            "evaluation_date": time.strftime("%Y-%m-%d"),
            "revision": subprocess.check_output(
                ["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, text=True
            ).strip(),
            "working_tree": subprocess.check_output(
                ["git", "status", "--short"], cwd=ROOT, text=True
            ).strip() or "clean",
            "cases": len(_queries()),
            "model_calls": 0,
            "model_api_cost_usd": None,
            "note": "Offline mode does not contact Ollama.",
        }
    )
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    result = run_offline() if args.offline else run_demo()
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
