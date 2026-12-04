# Cost

The local Ollama profile has no model API charge; infrastructure and electricity
costs are separate and are not represented as API cost. The measured live
evaluation used 14,623 input tokens and 3,717 output tokens, with a measured
local model API charge of `$0.00`. Cached-token metrics were not reported and
remain `null`.

The verified Oracle `qwen3:4b-instruct` run at revision `365b04b` also had
`$0.00` model API cost (536 input and 91 output tokens). Oracle CPU, memory,
and electricity costs are separate.

For ten times this measured workload, the simple token projection is 146,230
input and 37,170 output tokens. This is not a promise of linear wall-clock
performance; the likely bottlenecks on Oracle are local model inference, MCP
subprocess startup, and available RAM.
