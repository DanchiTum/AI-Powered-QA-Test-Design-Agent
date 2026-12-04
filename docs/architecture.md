# Architecture

```mermaid
flowchart LR
  UI[Existing Flask UI] --> API[/api/generate]
  API --> SAFE[website_analyzer.py]
  SAFE --> MCP[src/mcp_server.py]
  MCP --> LOOP[src/agent_loop.py]
  LOOP --> OLLAMA[Local Ollama qwen3:4b-instruct]
  LOOP --> STRUCT[src/structured.py]
  STRUCT --> VALID[Existing sanitize_tests]
  VALID --> RULE[Existing deterministic_tests]
  RULE --> PW[Trusted Playwright templates]
```

The input contract is a public URL plus `functional` and/or `negative` test
types. The output is validated scenario JSON and deterministic Python source.
Tool errors use `{ok:false,error:{code,message}}`; successful tool calls use
`{ok:true,result:{...}}`.

HTML is untrusted evidence. The existing analyzer enforces URL, redirect,
private-address, DNS-rebinding, size, timeout, and response limits. MCP is
in-process for Flask and has a local stdio transport for inspection; neither
MCP nor Ollama is publicly exposed. No tool can execute shell, filesystem, or
arbitrary Python operations.
