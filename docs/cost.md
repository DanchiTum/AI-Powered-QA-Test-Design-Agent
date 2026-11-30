# Cost

The local Ollama profile has no model API charge; infrastructure and electricity
costs are separate and are not represented as API cost. Ollama token counts and
latency are read from its response when available. Missing provider metrics are
`null`/“not reported”.

The ten-times workload projection is simply ten times the measured token and
latency totals; it is not a promise of linear wall-clock performance. The
likely bottleneck on the Oracle VM is local model inference and available RAM.
