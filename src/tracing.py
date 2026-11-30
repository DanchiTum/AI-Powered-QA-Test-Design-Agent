"""Sanitized JSONL model-call tracing."""

from __future__ import annotations

import json
import os
import uuid
from pathlib import Path
from typing import Any


def append_trace(
    *,
    model: str,
    profile: str = "local-qwen",
    component: str = "agent_loop",
    metrics: dict[str, Any] | None = None,
    stop_reason: str | None = None,
    tool_calls: list[dict[str, Any]] | None = None,
    validation: str | None = None,
    run_id: str | None = None,
) -> None:
    path = os.environ.get("QA_TRACE_PATH")
    if not path:
        path = str(Path("docs") / "traces" / "model-calls.jsonl")
    record = {
        "run_id": run_id or os.environ.get("QA_RUN_ID") or str(uuid.uuid4()),
        "call_id": str(uuid.uuid4()),
        "model": model,
        "profile": profile,
        "component": component,
        "input_tokens": (metrics or {}).get("input_tokens"),
        "output_tokens": (metrics or {}).get("output_tokens"),
        "cached_tokens": (metrics or {}).get("cached_tokens"),
        "uncached_tokens": (metrics or {}).get("uncached_tokens"),
        "latency_seconds": (metrics or {}).get("latency_seconds"),
        "stop_reason": stop_reason,
        "tool_calls": [
            {"id": item.get("id"), "name": item.get("name")}
            for item in (tool_calls or [])
        ],
        "validation": validation,
        "api_cost_usd": (metrics or {}).get("api_cost_usd"),
    }
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=True) + "\n")


def append_event(
    filename: str,
    *,
    run_id: str,
    event: dict[str, Any],
) -> None:
    path = os.environ.get("QA_TRACE_DIR") or str(Path("docs") / "traces")
    target = Path(path) / filename
    target.parent.mkdir(parents=True, exist_ok=True)
    target.open("a", encoding="utf-8").write(
        json.dumps({"run_id": run_id, **event}, ensure_ascii=True) + "\n"
    )
