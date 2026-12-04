# Coursework submission checklist

This checklist adapts the course's TypeScript-oriented examples to this
repository's Python 3.11/Flask structure. Statuses mean **verified**,
**partial**, **unverified**, or **not claimed**.

## Seven rubric categories

1. **Problem definition and boundaries** — task, user, inputs, outputs, and
   domain/technical/ethical limits are in `README.md`.
2. **Architecture** — the real Flask, analyzer, service, loop, MCP, contract,
   validator, and renderer flow is in `docs/architecture.md`.
3. **Model use** — local Ollama profiles, native calls, budgets, and the
   disabled cloud contract are in `src/models.py` and `docs/decisions.md`.
4. **Functional components** — structured tool calling, custom loop, and MCP
   each have source, tests, and measured metrics in `docs/results.md`.
5. **Evaluation and observability** — cases, traces, refusal/budget checks,
   token/time accounting, and separate metrics are in `evals/` and
   `docs/traces/`.
6. **Efficiency and limitations** — Oracle CPU constraints, cost, rate limit,
   and static-analysis limitations are in `docs/cost.md` and `docs/limits.md`.
7. **Documentation and presentation** — reproducibility, defense procedure,
   facts, data provenance, and process artifacts are in `README.md`,
   `AGENTS.md`, `docs/defense.md`, and this checklist.

| Requirement | Evidence path | Status and limitation |
|---|---|---|
| Formal task, user, input, output | `README.md` | Verified; static public-page scope is explicit. |
| Domain, technical, ethical/legal boundaries | `README.md`, `docs/limits.md` | Verified. |
| Numeric success criterion and deterministic baseline | `README.md`, `evals/run.py`, `evals/report.md` | Verified; evidence coverage is not functional correctness. |
| Architecture and data flow | `docs/architecture.md` | Verified against Python modules and MCP stdio flow. |
| Structured outputs/tool calling | `src/structured.py`, `tests/test_coursework_components.py` | Verified. |
| Custom bounded agent loop | `src/agent_loop.py`, `tests/test_coursework_components.py` | Verified. |
| Custom MCP server | `src/mcp_server.py`, `docs/traces/final/mcp-calls.jsonl` | Verified for local stdio; no public MCP port. |
| At least three functional components with metrics | `docs/results.md`, `evals/report.md` | Verified for the three components above; no RAG, subagent, multi-agent, or multimodal claim. |
| Evaluation set and automated checks | `evals/queries.jsonl`, `evals/run.py`, `evals/report.md` | Verified; offline 10/10. |
| Model-call tracing and token/time accounting | `docs/traces/`, `docs/cost.md` | Partial; cache metrics are not reported by Ollama and browser execution is separate. |
| Efficiency and limitations analysis | `docs/cost.md`, `docs/limits.md` | Verified for measured Oracle/local runs. |
| Local and cloud model profile contract | `src/models.py`, `docs/decisions.md` | Partial; local Ollama is verified, cloud profile is explicitly disabled and untested. |
| Reproducible installation and CI commands | `README.md`, `AGENTS.md`, `.github/workflows/ci.yml` | Verified in repository environment; a fresh external clone is not claimed here. |
| MCP Inspector `tools/list` and `tools/call` | `docs/architecture.md`, `docs/limits.md` | Verified in prior recorded evidence; command output is sanitized. |
| Secrets and personal-data handling | `.gitignore`, `AGENTS.md`, `docs/autonomy-log.md` | Verified by policy and repository scan; no secret values are printed. |
| Instructor approval/public defense | — | Unverified; no approval is claimed. |

## Agent-process criteria

| Criterion | Evidence | Status |
|---|---|---|
| `AGENTS.md` with commands and permissions | `AGENTS.md` | Verified. |
| Specification before significant final changes | `docs/specs/final-coursework-submission.md`, commit `2a9cfce` | Verified for this final phase; earlier work preceded its specification and is disclosed. |
| Autonomy log with interventions and corrections | `docs/autonomy-log.md` | Verified for recorded evidence; missing historical facts remain unclaimed. |
| Cost report with actual measurements | `docs/cost.md`, `evals/report.md` | Verified; unknown cache values remain null/not reported. |
