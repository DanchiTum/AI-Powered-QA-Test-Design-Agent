"""A small custom bounded agent loop; no agent framework is used."""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from typing import Any

from src.mcp_server import MCPClient, MCPProtocolClient
from src.models import AgentDiagnostics, AgentLimits
from src.structured import parse_tool_calls, validate_final_scenarios

ModelCall = Callable[[list[dict[str, Any]], int], dict[str, Any]]
ToolCall = Callable[[str, Any], dict[str, Any]]


def run_agent_loop(
    model_call: ModelCall,
    *,
    initial_messages: list[dict[str, Any]],
    mcp_client: MCPClient | MCPProtocolClient,
    limits: AgentLimits | None = None,
    clock: Callable[[], float] = time.monotonic,
    tool_call: ToolCall | None = None,
) -> tuple[dict[str, Any] | None, AgentDiagnostics]:
    limits = limits or AgentLimits()
    diagnostics = AgentDiagnostics()
    messages = list(initial_messages)
    started = clock()
    dispatch_tool = tool_call or mcp_client.call_tool

    for step in range(1, limits.max_steps + 1):
        if clock() - started >= limits.timeout_seconds:
            diagnostics.stop_reason = "time_limit"
            break
        diagnostics.steps = step
        response = model_call(messages, limits.per_call_output_tokens)
        diagnostics.input_tokens += int(response.get("input_tokens") or 0)
        diagnostics.output_tokens += int(response.get("output_tokens") or 0)
        diagnostics.calls.append(
            {
                "step": step,
                "input_tokens": response.get("input_tokens"),
                "output_tokens": response.get("output_tokens"),
                "stop_reason": response.get("stop_reason"),
            }
        )
        if diagnostics.total_tokens > limits.total_token_budget:
            diagnostics.stop_reason = "token_limit"
            break

        calls = parse_tool_calls(response.get("message") or response)
        if calls:
            assistant_message = response.get("message") or response
            messages.append(assistant_message)
            for call in calls:
                result = dispatch_tool(call["name"], call["arguments"])
                diagnostics.tool_calls.append(
                    {
                        "name": call["name"],
                        "id": call["id"],
                        "ok": result.get("ok", False),
                        "mcp": result.get("_mcp"),
                    }
                )
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": call["id"],
                        "name": call["name"],
                        "content": json.dumps(result, ensure_ascii=True),
                    }
                )
            continue

        if response.get("native_tool_call_required"):
            if response.get("native_tool_call_retryable"):
                continue
            diagnostics.stop_reason = "native_tool_call_missing"
            break

        candidate = response.get("final", response)
        valid, value = validate_final_scenarios(candidate)
        if valid and isinstance(value, dict):
            diagnostics.stop_reason = "completed"
            return value, diagnostics
        messages.append({"role": "user", "content": {"repair": str(value)}})

    if diagnostics.stop_reason == "not_started":
        diagnostics.stop_reason = "step_limit"
    return None, diagnostics
