# Evaluation report

This report records the corrected evaluator in `evals/run.py`. The benchmark
inputs and expectations remain in `evals/queries.jsonl`. Browser execution is
not performed by Flask; any execution metric is reported separately.

## Corrected offline run

- Date: 2026-12-04
- Source revision: `2a9cfce` plus working-tree changes
- Working tree: dirty during implementation
- Model/API calls: 0
- Result: **10/10 passed**
- Evidence coverage: 1.0 for the six fixture coverage cases and the
  unsupported configuration case
- Refusal cases: `invalid_url` -> `invalid_url`;
  `unsafe_address` -> `unsafe_url`
- Budget case: actual `src.agent_loop.run_agent_loop` call -> `token_limit`
- Output tokens: 2 from the bounded budget probe
- Local model API cost: null for offline; no model was called

The evaluator now calls the real URL normalization/safety functions and the
real bounded agent loop. It does not fabricate refusal or budget results.
Evidence coverage is intentionally not presented as functional correctness.

## Final local live evidence

The final measured local live run used the returned model `qwen3:4b-instruct`,
mandatory genuine native tool calls, and official MCP stdio. It passed 10/10
cases, made seven native tool calls, recorded 98 MCP events, and measured
22.505 seconds median latency, 9,345 input tokens, 2,323 output tokens, and
`$0.00` local model API cost. Seven model-backed cases proposed 32 AI
scenarios: 1 accepted (3.1%) and 31 rejected. Rejections were 26
`unsupported_or_misordered_assertion` and 5
`select_without_selected_value_assertion`. Deterministic fallback remained
truthful where required.

Sanitized final traces belong in separate local files such as
`docs/traces/final-live-evaluation.jsonl` and
`docs/traces/final/mcp-calls.jsonl`; regression traces use
`docs/traces/test-runtime/` and are ignored.

## Historical reports

Earlier reports under `docs/testing-results.md` and prior trace files are
preserved. Their measurements are not rewritten or presented as directly
comparable to this corrected methodology.
