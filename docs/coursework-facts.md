# Verified coursework facts

- Repository: `DanchiTum/AI-Powered-QA-Test-Design-Agent`.
- Primary model: `qwen3:4b-instruct`, Ollama ID `0edcdef34593`.
- Experimental model: `qwen3:4b` Thinking, Ollama ID `359d7dd4bcda`.
- Production uses local Ollama on Oracle Cloud ARM64; this is not cloud-model
  inference.
- Production settings include MCP stdio, mandatory native tool calls, a
  180-second shared deadline, and a rate limit of 3 requests per 600 seconds.
- Oracle verified run: 90.30 seconds, two agent steps, 536 input tokens, 91
  output tokens, one accepted AI scenario, three deterministic scenarios, four
  total tests, no fallback, at revision `365b04b`.
- Final local live evaluation recorded 10/10 benchmark cases, seven native
  tool calls, 9,345 input tokens, 2,323 output tokens, 22.505-second median
  latency, and `$0.00` local model API cost. Seven model-backed cases accepted
  1/32 proposed AI scenarios; 31 were rejected.
- Corrected offline evaluation: 10/10 cases, with real URL safety and
  token-budget component calls.
- Regression suite: 126 tests passed in the documented final verification.
- Browser execution is not performed by Flask. Authorized controlled-fixture
  execution is a separate verification activity.
- Instructor approval and universal AI reliability are not verified or claimed.

Evidence: `docs/results.md`, `docs/cost.md`, `evals/report.md`,
`docs/traces/`, `docs/specs/`, and the cited source revisions.
