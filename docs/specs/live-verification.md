# Live verification specification

## Scope

Make the coursework evidence truthful and reproducible by separating native
Ollama tool selection from final JSON-schema generation, routing production tool
calls through the official MCP SDK over private stdio, sharing one agent budget,
and adding offline/live benchmark modes.

## Acceptance criteria

- A local Qwen3:4b request produces a real `message.tool_calls` response.
- The tool request is dispatched through an MCP SDK stdio client that performs
  initialize, list-tools, and call-tool operations.
- The returned tool result is included in a subsequent final structured model
  request and accepted by the existing sanitizer.
- One generation has one run ID and distinct model call IDs.
- Model, MCP, validation, and budget diagnostics contain actual outcomes.
- Live evaluation evaluates every benchmark case against its expected behavior;
  offline evaluation remains deterministic and network-free.
- Existing regression, SSRF, rate-limit, fallback, and generated-code guarantees
  remain intact.

## Non-goals

- No frontend redesign, public MCP/Ollama listener, crawler, browser execution
  in Flask, paid API, new model, or replacement of existing validation.

## Risks and mitigations

- Qwen may return prose instead of a function call: use one bounded repair
  prompt, then preserve deterministic fallback and record the reason.
- A subprocess MCP transport adds latency: use a short-lived local stdio
  session, bounded tool results, and the existing generation deadline.
- Live benchmark cases may fail: preserve the failures and report them rather
  than changing expected behavior or results.
