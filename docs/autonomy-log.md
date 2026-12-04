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
| 2026-12-05 | Corrected final MCP evidence handoff and tightened generic scenario safety. | MCP `result.evidence` is now unwrapped into one explicit final page contract; hidden/honeypot controls are excluded, external form submission is rejected, multi-select assertions render with `to_have_values`, and mixed mobile/desktop actions are rejected. Regression suite: 126 passed. |
| 2026-12-05 | Finalized the primary model documentation. | `qwen3:4b-instruct` ID `0edcdef34593` is primary; `qwen3:4b` ID `359d7dd4bcda` is experimental. The documented Oracle run at revision `365b04b` measured 90.30s, 536/91 tokens, one accepted AI scenario, three deterministic scenarios, and four total tests. |
| 2026-12-04 | Completed final local verification with the primary model. | Ollama returned `qwen3:4b-instruct`; 10/10 Live Eval cases passed with seven genuine native calls and MCP stdio. Seven model-backed cases measured 9,345/2,323 tokens and 22.505s median latency. AI acceptance was 1/32 (3.1%); 31 rejections were recorded without weakening validation: 26 `unsupported_or_misordered_assertion`, 5 `select_without_selected_value_assertion`. |
| 2026-12-04 | Wrote and committed the final coursework specification before implementation. | `docs/specs/final-coursework-submission.md`, commit `2a9cfce`. |
| 2026-12-04 | Corrected final safety and evaluation behavior. | Hidden ancestors are filtered conservatively; client-side invalid and unconfigured scenarios no longer click submit; offline refusal and budget cases call real components. Focused AI-service tests and offline evaluation passed. |

## Action summary

| Category | Recorded fact |
|---|---|
| Delegated | No delegation was used in this final coursework session; earlier historical delegation is not asserted without evidence. |
| Rejected | No paid/cloud inference, model change, UI rewrite, unauthorized submission, fabricated tool call, or weakened semantic validation was accepted. |
| Corrected | In-process/stdio documentation, stale model labels, evidence compaction, unconfigured submits, hidden ancestors, and hardcoded offline refusal/budget outcomes were corrected where measured evidence supported the change. |

Copilot assistance was used through the terminal session for code inspection,
implementation, testing, and documentation. Human instructions selected scope,
constraints, and acceptance criteria. No instructor approval is claimed.
