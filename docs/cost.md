# Cost and efficiency

All model inference is local Ollama. The reported model API cost is therefore
`$0.00`; this does not mean Oracle VM, CPU, memory, electricity, or operator
cost is zero.

| Run | Latency | Input tokens | Output tokens | Cached input | Cached output | API cost |
|---|---:|---:|---:|---|---|---:|
| Oracle production, revision `365b04b` | 90.30 s | 536 | 91 | null/not reported | null/not reported | $0.00 |
| Local live evaluation, instruct model | 22.505 s median | 9,345 | 2,323 | null/not reported | null/not reported | $0.00 |

The local live evaluation covered seven model-backed cases. A tenfold token
projection is 93,450 input and 23,230 output tokens; it is only arithmetic,
not a linear latency guarantee. For the Oracle trace, the corresponding
projection is 5,360 input and 910 output tokens.

The main bottlenecks are CPU inference on 2 OCPU, memory pressure, serial
generation, MCP stdio startup/validation, and the shared 180-second deadline.
The application also limits generation to 3 requests per 600 seconds per
client. Reducing evidence and using separate native/final output budgets
reduces work without weakening mandatory native tool calls.
