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

The full regression suite passed 117/117 tests in the final verification run;
this is not a claim of browser execution coverage.

The verified Oracle ARM64 production run at revision `365b04b` used
`qwen3:4b-instruct` (model ID `0edcdef34593`) with MCP stdio and completed in
90.30 seconds. It used two agent steps, 536 input tokens and 91 output tokens;
the native `analyze_page` call took 52.40 seconds (225/29 tokens) and final
structured generation took 35.44 seconds (311/62 tokens). It accepted one AI
scenario, rejected none, added three deterministic scenarios, and generated
four tests with no Ollama error or fallback.

This is one measured run, not a universal reliability or quality claim.

The final local live evaluation on 2026-12-04 used the returned Ollama model
`qwen3:4b-instruct`, genuine native tool calls, and MCP stdio. All 10/10
evaluation cases passed. The seven model-backed cases made seven native tool
calls and 90 recorded MCP events; median latency was 17.462 seconds, with
8,574 input and 1,350 output tokens and `$0.00` API cost. Across those cases,
3 of 15 proposed AI scenarios were accepted (20.0%), 12 were rejected, and
the rejection reasons were `unsupported_or_misordered_assertion` (10) and
`select_without_selected_value_assertion` (2). The remaining scenarios came
from deterministic fallback; these acceptance figures are not universal.
