# Defense procedure

1. Install dependencies and run `python -m pytest -q`.
2. Run `python evals/run.py --offline` and show the ten cases, including real
   invalid-URL, unsafe-address, unsupported-behavior, and token-limit logic.
3. Start the private MCP stdio server with `python -m src.mcp_server`; use an
   MCP Inspector client for `tools/list` and `tools/call analyze_page`.
4. With Ollama running locally, set `QA_MCP_TRANSPORT=stdio` and
   `QA_REQUIRE_NATIVE_TOOL_CALL=1`, then run `python evals/run.py --live`.
5. Demonstrate the Flask UI at `http://127.0.0.1:5000`, review generated code,
   and execute it only against a controlled fixture or authorized QA target.

Source locations: `website_analyzer.py` for SSRF-safe evidence,
`src/structured.py` for contracts and tool parsing, `src/agent_loop.py` for
bounded orchestration, `src/mcp_server.py` for MCP, and `ai_service.py` for
semantic validation and deterministic Playwright rendering.

Likely questions:

- Why local inference? It keeps API cost at zero and preserves private
  deployment, at the cost of CPU latency.
- Why not execute generated code on the server? Generated code is untrusted;
  review/download keeps execution outside Flask.
- Why can AI acceptance be low? Static HTML does not establish dynamic
  outcomes; invalid proposals are rejected rather than counted as successes.
- Why is the cloud profile unverified? The course contract is documented as
  disabled, but no cloud provider or key was activated.
