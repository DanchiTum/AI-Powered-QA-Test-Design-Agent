"""Local MCP-compatible QA tools and a bounded in-process client.

The in-process transport keeps the Flask deployment private. ``run_stdio`` is a
small JSON-RPC transport suitable for MCP Inspector and local demonstrations.
"""

from __future__ import annotations

import json
import sys
from typing import Any

from src.structured import dispatch_tool

MAX_RESULT_CHARS = 12_000


def _bounded(value: Any) -> Any:
    encoded = json.dumps(value, ensure_ascii=True, separators=(",", ":"))
    if len(encoded) <= MAX_RESULT_CHARS:
        return value
    return {"truncated": True, "preview": encoded[:MAX_RESULT_CHARS]}


class QAMCPServer:
    def dispatch(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        analysis = arguments.get("analysis") or {}
        if name == "analyze_page":
            return _bounded(
                {
                    "url": analysis.get("url"),
                    "title": analysis.get("title"),
                    "elements": analysis.get("elements", [])[:80],
                    "forms": analysis.get("forms", [])[:20],
                    "instructions": analysis.get("instructions", [])[:20],
                }
            )
        if name == "get_element_details":
            element_id = arguments["element_id"]
            element = next(
                (item for item in analysis.get("elements", []) if item.get("element_id") == element_id),
                None,
            )
            return _bounded({"element": element})
        if name == "validate_test_scenarios":
            from ai_service import sanitize_tests

            rejected: list[str] = []
            accepted = sanitize_tests(
                arguments["scenarios"],
                analysis,
                arguments["test_types"],
                rejection_feedback=rejected,
            )
            return _bounded({"accepted": accepted, "rejected": rejected})
        raise ValueError("tool_not_allowed")


class MCPClient:
    def __init__(self, server: QAMCPServer | None = None) -> None:
        self.server = server or QAMCPServer()

    def call_tool(self, name: str, arguments: Any) -> dict[str, Any]:
        return dispatch_tool(name, arguments, self.server.dispatch)


def create_sdk_server():
    """Create the SDK server when the optional MCP SDK is installed."""
    try:
        from mcp.server.fastmcp import FastMCP
    except ImportError as exc:
        raise RuntimeError(
            "The MCP SDK is required for Inspector verification. Install requirements.txt."
        ) from exc

    sdk = FastMCP("qa-test-design-agent")
    server = QAMCPServer()

    def analyze_page(arguments: dict[str, Any]) -> dict[str, Any]:
        return server.dispatch("analyze_page", arguments)

    def get_element_details(arguments: dict[str, Any]) -> dict[str, Any]:
        return server.dispatch("get_element_details", arguments)

    def validate_test_scenarios(arguments: dict[str, Any]) -> dict[str, Any]:
        return server.dispatch("validate_test_scenarios", arguments)

    sdk.add_tool(analyze_page, name="analyze_page")
    sdk.add_tool(get_element_details, name="get_element_details")
    sdk.add_tool(validate_test_scenarios, name="validate_test_scenarios")
    return sdk


def run_stdio() -> None:
    server = QAMCPServer()
    for line in sys.stdin:
        try:
            request = json.loads(line)
            result = dispatch_tool(
                request.get("name", ""),
                request.get("arguments"),
                server.dispatch,
            )
            print(json.dumps({"id": request.get("id"), **result}), flush=True)
        except (json.JSONDecodeError, AttributeError) as exc:
            print(
                json.dumps(
                    {"id": None, "ok": False, "error": {"code": "invalid_request", "message": str(exc)}}
                ),
                flush=True,
            )


if __name__ == "__main__":
    run_stdio()
