"""Contracts and validation for model tool calls and final scenario output."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

TOOL_SCHEMAS: tuple[dict[str, Any], ...] = (
    {
        "type": "function",
        "function": {
            "name": "analyze_page",
            "description": "Fetch and return bounded static evidence for a public page.",
            "parameters": {
                "type": "object",
                "properties": {"url": {"type": "string", "maxLength": 2048}},
                "required": ["url"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_element_details",
            "description": "Return safe details for one element id from analyzed evidence.",
            "parameters": {
                "type": "object",
                "properties": {
                    "analysis": {"type": "object"},
                    "element_id": {"type": "string", "maxLength": 32},
                },
                "required": ["analysis", "element_id"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "validate_test_scenarios",
            "description": "Validate proposed scenarios against page evidence.",
            "parameters": {
                "type": "object",
                "properties": {
                    "analysis": {"type": "object"},
                    "scenarios": {"type": "array", "maxItems": 8},
                    "test_types": {
                        "type": "array",
                        "items": {"type": "string", "enum": ["functional", "negative"]},
                    },
                },
                "required": ["analysis", "scenarios", "test_types"],
                "additionalProperties": False,
            },
        },
    },
)

TOOL_NAMES = frozenset(
    item["function"]["name"] for item in TOOL_SCHEMAS
)


def _error(code: str, message: str) -> dict[str, Any]:
    return {"ok": False, "error": {"code": code, "message": message}}


def validate_tool_arguments(name: str, arguments: Any) -> tuple[bool, dict[str, Any] | str]:
    if name not in TOOL_NAMES:
        return False, "tool_not_allowed"
    if not isinstance(arguments, dict):
        return False, "arguments_must_be_object"
    required_keys = {
        "analyze_page": {"url"},
        "get_element_details": {"analysis", "element_id"},
        "validate_test_scenarios": {"analysis", "scenarios", "test_types"},
    }
    if name == "analyze_page" and set(arguments) not in (
        {"url"},
        {"analysis"},
        {"url", "analysis"},
    ):
        return False, "invalid_argument_keys"
    if name != "analyze_page" and set(arguments) != required_keys[name]:
        return False, "invalid_argument_keys"
    if name == "analyze_page" and "url" in arguments and (
        not isinstance(arguments["url"], str)
        or not arguments["url"]
        or len(arguments["url"]) > 2048
    ):
        return False, "invalid_url"
    if name == "analyze_page" and "analysis" in arguments and not isinstance(
        arguments["analysis"], dict
    ):
        return False, "analysis_must_be_object"
    if name != "analyze_page" and not isinstance(arguments["analysis"], dict):
        return False, "analysis_must_be_object"
    if name == "get_element_details" and (
        not isinstance(arguments["element_id"], str)
        or not arguments["element_id"]
        or len(arguments["element_id"]) > 32
    ):
        return False, "invalid_element_id"
    if name == "validate_test_scenarios" and (
        not isinstance(arguments["scenarios"], list)
        or len(arguments["scenarios"]) > 8
        or not isinstance(arguments["test_types"], list)
        or not set(arguments["test_types"]).issubset({"functional", "negative"})
    ):
        return False, "invalid_scenarios"
    return True, arguments


def dispatch_tool(
    name: str,
    arguments: Any,
    dispatcher: Callable[[str, dict[str, Any]], dict[str, Any]],
) -> dict[str, Any]:
    valid, value = validate_tool_arguments(name, arguments)
    if not valid:
        code = str(value) if value == "tool_not_allowed" else "invalid_tool_arguments"
        return _error(code, str(value))
    if not isinstance(value, dict):
        return _error("invalid_tool_arguments", "Arguments must be an object.")
    try:
        result = dispatcher(name, value)
    except Exception as exc:  # noqa: BLE001 - tool boundary must return structured errors
        return _error("tool_execution_error", str(exc))
    if not isinstance(result, dict):
        return _error("invalid_tool_result", "Tool result must be an object.")
    return {"ok": True, "result": result}


def parse_tool_calls(message: dict[str, Any]) -> list[dict[str, Any]]:
    calls = message.get("tool_calls")
    if not isinstance(calls, list):
        return []
    parsed: list[dict[str, Any]] = []
    for call in calls:
        function = call.get("function") if isinstance(call, dict) else None
        if not isinstance(function, dict) or not isinstance(function.get("name"), str):
            continue
        arguments = function.get("arguments", {})
        if isinstance(arguments, str):
            try:
                arguments = json.loads(arguments)
            except json.JSONDecodeError:
                arguments = None
        parsed.append(
            {
                "id": str(call.get("id") or f"call_{len(parsed) + 1}"),
                "name": function["name"],
                "arguments": arguments,
            }
        )
    return parsed


def validate_final_scenarios(value: Any) -> tuple[bool, dict[str, Any] | str]:
    if not isinstance(value, dict) or not isinstance(value.get("tests"), list):
        return False, "final_output_requires_tests_array"
    if len(value["tests"]) > 8:
        return False, "too_many_tests"
    return True, value
