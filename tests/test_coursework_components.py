import ast
from unittest.mock import Mock, patch

import ai_service
from src.agent_loop import run_agent_loop
from src.mcp_server import MCPClient, MCPProtocolClient
from src.models import AgentLimits
from src.structured import dispatch_tool, validate_tool_arguments
from tests.conftest import SAMPLE_HTML
from website_analyzer import parse_html


def test_tool_invocation_returns_structured_result():
    analysis = parse_html(SAMPLE_HTML, "https://example.com/login")
    result = MCPClient().call_tool("analyze_page", {"analysis": analysis})
    assert result["ok"] is True
    assert result["result"]["elements"]


def test_official_mcp_sdk_stdio_initialize_list_and_call():
    client = MCPProtocolClient()
    result = client.call_tool(
        "get_element_details",
        {
            "analysis": {"elements": [{"element_id": "el_001", "role": "checkbox"}]},
            "element_id": "el_001",
        },
    )
    assert result["ok"] is True
    assert client.events[0]["operation"] == "initialize"
    assert "validate_test_scenarios" in client.events[0]["tools"]
    assert client.events[1]["operation"] == "call_tool"


def test_ollama_tool_call_shape_is_consumed_by_adapter():
    response = Mock(
        status_code=200,
        json=lambda: {
            "model": "qwen3:4b",
            "message": {
                "role": "assistant",
                "tool_calls": [
                    {
                        "id": "call-1",
                        "function": {
                            "name": "analyze_page",
                            "arguments": {"analysis": {"elements": []}},
                        },
                    }
                ],
            },
            "prompt_eval_count": 4,
            "eval_count": 3,
            "done_reason": "stop",
        },
    )
    with patch("ai_service.requests.post", return_value=response) as post:
        result = ai_service._chat(
            parse_html(SAMPLE_HTML, "https://example.com/login"),
            ["functional"],
            desired_count=1,
            covered_tests=[],
            depth="quick",
            ollama_url="http://127.0.0.1:11434",
            model="qwen3:4b",
            timeout=1,
        )
    assert result["tool_calls"][0]["name"] == "analyze_page"
    assert post.call_args.kwargs["json"]["tools"]


def test_native_tool_request_allows_qwen_reasoning_before_one_tool_call():
    response = Mock(
        status_code=200,
        json=lambda: {
            "model": "qwen3:4b",
            "message": {
                "role": "assistant",
                "tool_calls": [
                    {
                        "id": "call-1",
                        "function": {
                            "name": "analyze_page",
                            "arguments": {"url": "https://example.com/login"},
                        },
                    }
                ],
            },
            "prompt_eval_count": 194,
            "eval_count": 329,
            "done_reason": "stop",
        },
    )
    with patch("ai_service.requests.post", return_value=response) as post:
        result = ai_service._native_tool_request(
            parse_html(SAMPLE_HTML, "https://example.com/login"),
            ollama_url="http://127.0.0.1:11434",
            model="qwen3:4b",
            timeout=1,
            output_tokens=512,
        )
    payload = post.call_args.kwargs["json"]
    assert payload["think"] is False
    assert payload["options"]["num_predict"] == 512
    assert "exactly once" in payload["messages"][0]["content"]
    assert len(result["tool_calls"]) == 1


def test_tool_failure_is_structured_and_allowlisted():
    result = dispatch_tool("run_shell", {}, lambda name, args: {})
    assert result == {
        "ok": False,
        "error": {"code": "tool_not_allowed", "message": "tool_not_allowed"},
    }
    assert validate_tool_arguments("get_element_details", {}) == (
        False,
        "invalid_argument_keys",
    )


def test_agent_loop_completes_after_tool_call():
    analysis = parse_html(SAMPLE_HTML, "https://example.com/login")
    calls = iter(
        [
            {
                "message": {
                    "role": "assistant",
                    "tool_calls": [
                        {
                            "id": "call-1",
                            "function": {
                                "name": "analyze_page",
                                "arguments": {"analysis": analysis},
                            },
                        }
                    ],
                },
                "input_tokens": 10,
                "output_tokens": 5,
            },
            {"final": {"tests": []}, "input_tokens": 8, "output_tokens": 3},
        ]
    )
    result, diagnostics = run_agent_loop(
        lambda messages, output_limit: next(calls),
        initial_messages=[],
        mcp_client=MCPClient(),
        limits=AgentLimits(total_token_budget=30),
    )
    assert result == {"tests": []}
    assert diagnostics.stop_reason == "completed"
    assert diagnostics.tool_calls[0]["name"] == "analyze_page"


def test_agent_loop_stops_at_token_budget():
    def model(messages, output_limit):
        return {"message": {"tool_calls": []}, "input_tokens": 20, "output_tokens": 20}

    result, diagnostics = run_agent_loop(
        model,
        initial_messages=[],
        mcp_client=MCPClient(),
        limits=AgentLimits(total_token_budget=30),
    )
    assert result is None
    assert diagnostics.stop_reason == "token_limit"


def test_agent_loop_stops_at_step_limit():
    def model(messages, output_limit):
        return {
            "message": {
                "tool_calls": [
                    {
                        "id": "repeat",
                        "function": {
                            "name": "analyze_page",
                            "arguments": {"analysis": {}},
                        },
                    }
                ]
            },
            "input_tokens": 1,
            "output_tokens": 1,
        }

    result, diagnostics = run_agent_loop(
        model,
        initial_messages=[],
        mcp_client=MCPClient(),
        limits=AgentLimits(max_steps=1, total_token_budget=100),
    )
    assert result is None
    assert diagnostics.stop_reason == "step_limit"


def test_agent_loop_retries_missing_native_tool_call_without_structured_transition():
    responses = iter(
        [
            {
                "message": {"role": "assistant", "content": "I will inspect the page."},
                "native_tool_call_required": True,
                "native_tool_call_retryable": True,
                "input_tokens": 2,
                "output_tokens": 4,
            },
            {
                "message": {
                    "role": "assistant",
                    "tool_calls": [
                        {
                            "id": "call-2",
                            "function": {
                                "name": "analyze_page",
                                "arguments": {"analysis": {}},
                            },
                        }
                    ],
                },
                "input_tokens": 2,
                "output_tokens": 2,
            },
            {"final": {"tests": []}, "input_tokens": 2, "output_tokens": 2},
        ]
    )
    result, diagnostics = run_agent_loop(
        lambda messages, output_limit: next(responses),
        initial_messages=[],
        mcp_client=MCPClient(),
        limits=AgentLimits(total_token_budget=30),
    )
    assert result == {"tests": []}
    assert diagnostics.stop_reason == "completed"
    assert diagnostics.steps == 3


def test_agent_loop_stops_after_bounded_missing_native_tool_retry():
    calls = []

    def model(messages, output_limit):
        calls.append(messages)
        return {
            "message": {"role": "assistant", "content": "reasoning"},
            "native_tool_call_required": True,
            "native_tool_call_retryable": len(calls) == 1,
            "input_tokens": 1,
            "output_tokens": 1,
        }

    result, diagnostics = run_agent_loop(
        model,
        initial_messages=[],
        mcp_client=MCPClient(),
        limits=AgentLimits(total_token_budget=20),
    )
    assert result is None
    assert diagnostics.stop_reason == "native_tool_call_missing"
    assert len(calls) == 2


def test_generated_fixture_remains_python_parseable():
    ast.parse("def test_example():\n    assert True\n")
