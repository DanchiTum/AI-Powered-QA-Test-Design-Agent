# Decisions

## Local model and deployment

`qwen3:4b-instruct` is primary because the measured Instruct profile produced
native tool calls reliably within the Oracle CPU budget. The previous
`qwen3:4b` Thinking profile remains experimental (`359d7dd4bcda`); the
transition is documented from measured behavior, not a universal benchmark.
Inference remains local Ollama on both Windows and Oracle Cloud, so model API
cost is zero but CPU time, memory, electricity, and VM cost remain.

`src.models.DISABLED_CLOUD_PROFILE` provides the required cloud-role contract
with `enabled=False`, an empty endpoint, and no model name. No provider, key,
subscription, or cloud inference path is activated or claimed as tested.

## Agent architecture

Structured native tool calls, a custom bounded loop, and a custom MCP server
were selected as the three coursework components. An agent framework was not
added because the existing loop provides explicit deadlines, token accounting,
retry limits, and security review points.

The model proposes actions only. `sanitize_tests` validates evidence and
semantics, and trusted Python templates render Playwright. Generated code is
never executed by Flask.

## Evidence and safety

Static HTML was chosen over a crawler or browser-rendering analyzer because it
is bounded, explainable, and preserves SSRF protections. Unknown server
outcomes are not invented. Explicitly invalid HTML5 scenarios and
unconfigured forms do not click submit controls.

The final coursework specification was committed separately as `2a9cfce`
before the remaining implementation changes. Earlier incremental work
preceded that final specification; history was not rewritten.
