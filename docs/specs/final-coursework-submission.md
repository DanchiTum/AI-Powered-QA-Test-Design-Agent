# Final Coursework Submission Specification

## Status

Approved for implementation in this working session on 2026-12-04. This
specification records the remaining submission work before implementation; it
does not claim instructor approval.

## Scope

Finalize the existing Python/Flask QA test-design agent without changing its
frontend, deployment architecture, local Ollama model choice, security
boundaries, or production timeouts.

## Required changes

1. Prevent generated client-side HTML5-invalid scenarios from clicking any
   submit button. This applies to deterministic functional/negative paths and
   AI-sanitized paths. Unconfigured forms, including external form actions,
   must never be submitted.
2. Extend static-control filtering to recognize hidden ancestors and modal or
   wizard containers where the markup provides an explicit hidden marker.
   Document that CSS media queries and JavaScript visibility remain
   unobservable from static HTML.
3. Replace hardcoded offline refusal and budget results with calls to the
   actual URL safety and bounded-agent components. Keep the existing benchmark
   cases and success criteria unchanged.
4. Make baseline and hybrid evaluation records expose separate benchmark
   success, evidence coverage, structured validity, native tool-call success,
   semantic AI acceptance, deterministic fallback, and browser-execution
   metrics. Preserve historical reports and write new sanitized traces to
   separate files.
5. Complete coursework documentation: requirement checklist, architecture and
   contracts, decisions, cost, results, limitations, defense procedure,
   verified coursework facts, agent instructions, and data provenance.
6. Verify clean-clone commands, MCP Inspector operations, repository history,
   tracked evidence, secrets, and personal-data boundaries without exposing
   sensitive values.

## Evidence and acceptance

- Focused regression tests cover external/unconfigured forms, invalid HTML5
  paths without submit clicks, hidden ancestor filtering, actual refusal
  handling, and actual budget exhaustion.
- `python -m compileall -q src ai_service.py app.py`
- `python -m ruff check src evals`
- `python -m mypy src --follow-imports=skip`
- `python -m pytest -q`
- `python evals/run.py --offline`
- A separate live run uses `qwen3:4b-instruct`, native tool calls, official
  MCP stdio, and a separate trace directory.
- Documentation cites only measured results and identifies unverified
  requirements, including instructor approval and public defense.

## Constraints

Do not submit third-party forms or perform unauthorized state-changing browser
actions. Do not hardcode website-specific selectors, weaken semantic
validation, rewrite historical reports, fabricate missing history, expose
secrets, or push/deploy changes.

## Historical process note

Earlier work preceded this specification because the project was developed
incrementally before the final coursework submission audit. The autonomy log
must state that ordering gap truthfully rather than backdating this document.
