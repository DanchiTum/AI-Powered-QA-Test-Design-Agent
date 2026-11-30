# Limits and known gaps

- Static HTML cannot observe JavaScript-created controls, server-side outcomes,
  authentication flows, or dynamic redirects.
- Ollama may be unavailable or time out; hybrid mode retains deterministic
  fallback and reports the error.
- Agent calls are bounded by steps, total tokens, output tokens, and deadline.
- MCP Inspector CLI was verified with `tools/list` and a real
  `tools/call analyze_page` against the public checkbox fixture. No MCP port
  was exposed.
- No cloud provider run is claimed; no paid API is required.
