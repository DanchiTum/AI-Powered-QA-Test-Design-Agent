# Results

## Corrected offline benchmark

`python evals/run.py --offline` evaluates the ten unchanged cases in
`evals/queries.jsonl`. The deterministic baseline now uses the same controlled
fixture and evidence references for every case. It passed **10/10**:

- checkbox, numeric, select, email, required, and complex-form cases achieved
  1.0 evidence coverage;
- unsupported server behavior returned configuration-required output without a
  submission;
- invalid and unsafe URLs called the real analyzer safety functions;
- budget exhaustion called the real bounded agent loop and stopped with
  `token_limit`.

Evidence coverage measures references in scenario evidence; it is not full
functional correctness or browser execution.

## Live and production measurements

The final local live run with returned model `qwen3:4b-instruct`, genuine native
tool calls, and MCP stdio passed 10/10 benchmark cases. Seven model-backed
cases made seven native tool calls and recorded 98 MCP events. Median latency
was 22.505 seconds, with 9,345 input and 2,323 output tokens and `$0.00` model
API cost. Of 32 proposed AI scenarios, 1 was accepted (3.1%) and 31 rejected:
26 `unsupported_or_misordered_assertion` and 5
`select_without_selected_value_assertion`. These figures are a measured sample,
not a universal reliability claim.

The verified Oracle ARM64 run at revision `365b04b` used
`qwen3:4b-instruct` ID `0edcdef34593`, MCP stdio, two agent steps, and completed
in 90.30 seconds. It used 536 input and 91 output tokens, accepted one AI
scenario, added three deterministic scenarios, and generated four tests with
no fallback or Ollama error.

The regression suite passed 126/126. Controlled authorized browser execution
was verified separately; Flask never executes generated code and no
third-party form was submitted.
