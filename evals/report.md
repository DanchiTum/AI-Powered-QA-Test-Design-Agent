# Evaluation report

Run `python evals/run.py --offline` to regenerate the measured offline result.
The benchmark has ten controlled cases in `queries.jsonl`; it covers controls,
constraints, refusals, SSRF input, and budget exhaustion.

The offline runner measures the deterministic baseline and syntax validity
without network access. Local Ollama metrics are recorded only when a live run
is explicitly performed; unavailable token, latency, and API-cost values are
reported as `null`, not zero. Browser execution is intentionally not performed
by the Flask server.

Latest measured offline run on 2026-11-30: 10 cases loaded, 8 deterministic
scenarios generated, Python syntax `pass`, 0 model calls, and model API cost
`null`. The run took 0.0039 seconds on the development machine; this latency is
not a production performance claim.
