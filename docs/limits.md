# Limits and known gaps

- Static HTML cannot observe JavaScript-created controls, server-side outcomes,
  authentication flows, or dynamic redirects.
- Explicit hidden attributes, hidden ancestors, and obvious static hidden
  markers are excluded, but CSS media queries, runtime modal/wizard state, and
  JavaScript-dependent visibility cannot be inferred reliably from HTML.
- Ollama may be unavailable or time out; hybrid mode retains deterministic
  fallback and reports the error.
- Agent calls are bounded by steps, total tokens, output tokens, and deadline.
- MCP Inspector CLI was verified with `tools/list` and a real
  `tools/call analyze_page` against the public checkbox fixture. No MCP port
  was exposed.
- No paid model API is required; the documented Oracle run uses local Ollama.
- The primary production model is `qwen3:4b-instruct` (ID `0edcdef34593`).
  The prior Thinking model `qwen3:4b` (ID `359d7dd4bcda`) remains experimental.
- AI scenario semantic acceptance is not guaranteed: recent production
  samples showed low acceptance and truthful deterministic fallback remains
  necessary. Static HTML cannot establish dynamic application outcomes.
- Client-side HTML5-invalid scenarios are checked without clicking submit;
  configured server-side outcomes remain outside the static evidence boundary.
- A disabled cloud-model profile is documented for coursework compatibility,
  but no cloud inference integration is activated or tested.
