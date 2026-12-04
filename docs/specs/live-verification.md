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

## Native tool-call reliability finding

The successful local trace and the failing production request used the same
Qwen3:4b Thinking model and native `/api/chat` shape: `think: false`, temperature `0`,
and `num_ctx: 1024`. The failing request capped `num_predict` at 256, which
ended during reasoning with no `message.tool_calls`. A measured local probe
with the same model and `num_predict: 512` returned one genuine native call
with `done_reason: "stop"` and 329 output tokens; a 768-token probe also
returned native calls. The earlier successful trace returned a tool call even
with `done_reason: "length"`, so a length stop alone does not justify
fabricating or accepting a tool call.

The reliability defect was in the agent loop. When the first native request
returned reasoning text without `message.tool_calls`, the next loop iteration
entered structured generation with tools disabled. The native request now permits
Qwen's bounded reasoning budget (512 tokens by default, capped at 768) and asks
for exactly one call. The loop also permits one bounded native-only retry within
the existing step, token, and deadline budgets;
if the retry also lacks a native call, it stops with
`native_tool_call_missing`. No tool call is inferred from prose or truncated
content.

## Oracle CPU pipeline optimization

The overall deadline now starts before the initial MCP evidence call and is
passed as remaining time to every Ollama and MCP operation. A successful native
call is recorded in the shared budget immediately, so a later structured
generation timeout retains its tool-call and token diagnostics. Final
structured generation uses `QA_AGENT_FINAL_OUTPUT_TOKENS` (default `384`)
separately from the native `QA_AGENT_OUTPUT_TOKENS` budget.

Final requests use only compact evidence from the real MCP result: assistant
reasoning is removed, MCP metadata is removed, and the page catalog is not
duplicated in the user prompt. Semantic repair reuses the successful native
tool context instead of calling `analyze_page` again. A local stdio run on
2026-12-04 measured 43.21 seconds total, 501 final-request input tokens and
300 final-request output tokens; the native call contributed 198 input and 509
output tokens. The model produced invalid scenarios for that fixture, so the
pipeline correctly used rule-based fallback.

## Verified primary production model

The primary production profile is `qwen3:4b-instruct`, model ID
`0edcdef34593`; the prior `qwen3:4b` Thinking profile, ID `359d7dd4bcda`, is
experimental. A single Oracle ARM64 run at revision `365b04b` completed in
90.30 seconds with two agent steps, successful MCP stdio analysis and
validation, 536 input tokens, 91 output tokens, one accepted AI scenario, no
rejections, three deterministic scenarios, and four total tests. These figures
are measured evidence for that run only.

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
