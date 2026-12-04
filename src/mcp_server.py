"""Local MCP-compatible QA tools and a bounded in-process client.

The in-process transport keeps the Flask deployment private. ``run_stdio`` is a
small JSON-RPC transport suitable for MCP Inspector and local demonstrations.
"""

from __future__ import annotations

import asyncio
import json
import sys
from datetime import timedelta
from pathlib import Path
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
        if name == "analyze_page" and "url" in arguments and not analysis:
            from website_analyzer import analyze_website

            analysis = analyze_website(arguments["url"])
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

    def call_tool(
        self,
        name: str,
        arguments: Any,
        timeout_seconds: float | None = None,
    ) -> dict[str, Any]:
        return dispatch_tool(name, arguments, self.server.dispatch)


class MCPProtocolClient:
    """Official MCP SDK client over a private stdio server subprocess."""

    def __init__(self, analysis_context: dict[str, Any] | None = None) -> None:
        self.events: list[dict[str, Any]] = []
        self.analysis_context = analysis_context

    def call_tool(
        self,
        name: str,
        arguments: dict[str, Any],
        timeout_seconds: float | None = None,
    ) -> dict[str, Any]:
        return asyncio.run(self._call_tool(name, arguments, timeout_seconds))

    async def _call_tool(
        self,
        name: str,
        arguments: dict[str, Any],
        timeout_seconds: float | None = None,
    ) -> dict[str, Any]:
        if timeout_seconds is not None and timeout_seconds <= 0:
            raise TimeoutError("MCP operation deadline expired.")
        operation = self._call_tool_inner(name, arguments, timeout_seconds)
        if timeout_seconds is None:
            return await operation
        return await asyncio.wait_for(operation, timeout=timeout_seconds)

    async def _call_tool_inner(
        self,
        name: str,
        arguments: dict[str, Any],
        timeout_seconds: float | None,
    ) -> dict[str, Any]:
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "src.mcp_server", "--sdk-stdio"],
            cwd=str(Path(__file__).resolve().parents[1]),
        )
        async with stdio_client(params) as (read, write), ClientSession(read, write) as session:
                await session.initialize()
                listed = await session.list_tools()
                names = [tool.name for tool in listed.tools]
                self.events.append(
                    {"operation": "initialize", "ok": True, "tools": names}
                )
                if name not in names:
                    return {
                        "ok": False,
                        "error": {"code": "tool_not_allowed", "message": name},
                        "_mcp": {"transport": "stdio", "operation": "call_tool", "ok": False},
                    }
                call_arguments = dict(arguments)
                if name == "analyze_page" and self.analysis_context is not None:
                    call_arguments["analysis"] = self.analysis_context
                result = await session.call_tool(
                    name,
                    call_arguments,
                    read_timeout_seconds=timedelta(
                        seconds=min(30, timeout_seconds)
                        if timeout_seconds is not None
                        else 30
                    ),
                )
                value = _sdk_result_value(result)
                ok = not bool(getattr(result, "isError", False))
                event = {
                    "operation": "call_tool",
                    "name": name,
                    "ok": ok,
                    "transport": "stdio",
                }
                self.events.append(event)
                if isinstance(value, dict) and "ok" in value:
                    value = dict(value)
                    value["_mcp"] = event
                    return value
                if not ok:
                    return {
                        "ok": False,
                        "error": {"code": "mcp_tool_error", "message": str(value)},
                        "_mcp": event,
                    }
                return {"ok": True, "result": value, "_mcp": event}


def _sdk_result_value(result: Any) -> Any:
    structured = getattr(result, "structuredContent", None)
    if structured is not None:
        return structured
    for item in getattr(result, "content", []) or []:
        text = getattr(item, "text", None)
        if text:
            try:
                return json.loads(text)
            except json.JSONDecodeError:
                return {"text": text}
    return {}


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

    def analyze_page(
        url: str,
        analysis: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        args: dict[str, Any] = {"url": url}
        if analysis is not None:
            args["analysis"] = analysis
        return dispatch_tool("analyze_page", args, server.dispatch)

    def get_element_details(analysis: dict[str, Any], element_id: str) -> dict[str, Any]:
        return dispatch_tool(
            "get_element_details",
            {"analysis": analysis, "element_id": element_id},
            server.dispatch,
        )

    def validate_test_scenarios(
        analysis: dict[str, Any],
        scenarios: list[dict[str, Any]],
        test_types: list[str],
    ) -> dict[str, Any]:
        return dispatch_tool(
            "validate_test_scenarios",
            {
                "analysis": analysis,
                "scenarios": scenarios,
                "test_types": test_types,
            },
            server.dispatch,
        )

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
    if "--sdk-stdio" in sys.argv:
        create_sdk_server().run(transport="stdio")
    else:
        run_stdio()
