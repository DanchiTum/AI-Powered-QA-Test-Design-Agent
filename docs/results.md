# Results

The reproducible benchmark is implemented in `evals/run.py` and uses the
synthetic form fixture. Offline evaluation passed 8/10 cases; the two preserved
baseline failures were checkbox and select coverage at quick depth.

The live run on 2026-11-30 used Qwen3:4b and the official MCP stdio client at
revision `741e5ea`. It passed 10/10 cases, with 14,623 input tokens, 3,717
output tokens, median latency 50.017 seconds, seven model-backed cases, and
zero local model API cost. Each model-backed case made one native
`analyze_page` tool call and six initialize/list/call MCP events. The budget case
stopped at `token_limit`. These results are preserved in `evals/report.md` and
the sanitized files under `docs/traces/`.

The full regression suite passed 116/116 tests in the final verification run;
this is not a claim of browser execution coverage.
