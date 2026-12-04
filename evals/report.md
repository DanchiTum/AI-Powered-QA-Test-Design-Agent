# Evaluation report

Run `python evals/run.py --offline` for deterministic CI evaluation or
`python evals/run.py --live` for the complete Qwen3:4b/MCP evaluation. The
benchmark has ten controlled cases in `queries.jsonl`; it covers controls,
constraints, refusals, SSRF input, and budget exhaustion.

The offline runner measures the deterministic baseline and syntax validity
without network access. Local Ollama metrics are recorded only when a live run
is explicitly performed; unavailable token, latency, and API-cost values are
reported as `null`, not zero. Browser execution is intentionally not performed
by the Flask server.

Measured offline run on 2026-11-30: 10 cases, 8 passed and 2 failed baseline
cases (`checkbox` and `select` were not covered at quick depth), 0 model calls,
and API cost `null`. The baseline preserved these failures.

Measured live run on 2026-11-30 from source revision `741e5ea` with the
coursework verification changes present in the working tree (committed as
`6a8d252` afterward): 10/10 cases passed,
median latency 50.017 seconds, 14,623 input tokens, 3,717 output tokens, seven
model-backed cases, one native tool call per model-backed case, six MCP protocol
events per model-backed case, and local model API cost `$0.00`. Every
model-backed case produced valid Python; the budget case stopped with
`token_limit`. Sanitized evidence is in `docs/traces/live-evaluation.jsonl`,
`live-verification.jsonl`, `mcp-calls.jsonl`, and `validation.jsonl`.
