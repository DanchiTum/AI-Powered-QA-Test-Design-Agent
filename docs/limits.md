# Limits and known gaps

- Static HTML cannot observe JavaScript-created controls, server-side outcomes,
  authentication flows, or dynamic redirects.
- Ollama may be unavailable or time out; hybrid mode retains deterministic
  fallback and reports the error.
- Agent calls are bounded by steps, total tokens, output tokens, and deadline.
- The MCP Inspector verification is outstanding unless the Inspector is
  installed and run against `python -m src.mcp_server`.
- No cloud provider run is claimed; no paid API is required.
