# Autonomy log

This entry is written from the current session evidence and is not backdated.

| Date | Action | Evidence |
| --- | --- | --- |
| 2026-11-30 | Created a recoverable worktree snapshot and local coursework branch. | Git commands in this session; snapshot directory is local and ignored. |
| 2026-11-30 | Wrote the component specification before implementation. | `docs/specs/coursework-components.md`, commit `6570a8a`. |
| 2026-11-30 | Implemented structured contracts, bounded loop, MCP tools, tests, and evaluation scaffolding. | Current worktree and passing pytest run. |
| 2026-11-30 | Reconstructed and verified native Qwen tool selection, official MCP stdio transport, shared budgets, and live evaluation. | Live run: 10/10 cases, `docs/traces/live-evaluation.jsonl`, `mcp-calls.jsonl`, `validation.jsonl`. |
| 2026-12-04 | Investigated and fixed native Qwen tool-call reliability. | `num_predict=256` exhausted during reasoning with no call; measured `num_predict=512` returned one genuine call (`done_reason=stop`, 329 output tokens). The loop no longer transitions missing calls into structured generation: it retries natively once, then records `native_tool_call_missing`. |
| 2026-12-04 | Optimized the Oracle CPU agent pipeline without changing the model or UI. | The deadline now includes MCP and decreases per request; final output uses a separate 384-token cap; final prompts contain compact MCP evidence only; repair reuses prior native evidence. Local stdio demonstration: 43.21s total, native 198/509 tokens, final 501/300 tokens, then truthful rule-based fallback after semantic rejection. |

No delegated agent action is claimed. The initial in-process MCP approach was
corrected to an official stdio client after inspection; failed baseline cases and
live repair/budget failures were retained in the measured reports rather than
removed.
