# Coursework components specification

## Scope

Add three integrated capabilities to the existing Flask QA generator:

1. Structured Ollama tool calls with validated arguments and structured errors.
2. A bounded custom agent loop that reuses the existing scenario sanitizer and fallback.
3. An MCP-compatible local server/client exposing the existing analyzer and validator.

The original UI, Flask routes, analyzer, generator templates, security checks, and
Ollama model remain unchanged in purpose.

## Acceptance criteria

- Tool definitions are explicit JSON objects and only allowlisted tools can run.
- Invalid tool arguments produce structured errors without raising through the
  application boundary.
- A mocked model can successfully request a tool and receive its result.
- A mocked model that repeatedly requests tools stops at the configured step limit.
- Prompt and completion token totals, elapsed time, per-call output limits, and the
  stop reason are recorded.
- The MCP server exposes `analyze_page`, `get_element_details`, and
  `validate_test_scenarios` through bounded structured contracts.
- The generation workflow invokes the MCP client before accepting model scenarios.
- Existing deterministic generation remains available when Ollama is unavailable.
- Unit and integration tests run without network access or paid credentials.

## Non-goals

- No frontend redesign, crawler, browser execution on the production server, or
  public MCP/Ollama listener.
- No replacement of the existing analyzer, validator, or Playwright renderer.
- No claim of a verified cloud model run where provider access is unavailable.

## Risks and mitigations

- Model tool-call syntax varies by Ollama/model version: accept only the documented
  `message.tool_calls` shape and fall back safely on malformed output.
- Tool results could contain untrusted page text: cap and sanitize serialized
  evidence, and never expose arbitrary execution primitives.
- A slow local model could exhaust resources: enforce steps, tokens, output tokens,
  and a monotonic deadline.
