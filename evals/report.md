# Evaluation report

Run `python evals/run.py --offline` to regenerate the measured offline result.
The benchmark has ten controlled cases in `queries.jsonl`; it covers controls,
constraints, refusals, SSRF input, and budget exhaustion.

The offline runner measures the deterministic baseline and syntax validity
without network access. Local Ollama metrics are recorded only when a live run
is explicitly performed; unavailable token, latency, and API-cost values are
reported as `null`, not zero. Browser execution is intentionally not performed
by the Flask server.
