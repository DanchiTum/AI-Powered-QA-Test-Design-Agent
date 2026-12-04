# Agent instructions

## Commands

```text
python -m pip install -r requirements.txt
python app.py
python -m compileall -q src ai_service.py app.py
python -m ruff check src evals
python -m mypy src --follow-imports=skip
python -m pytest -q
python evals/run.py --offline
python evals/run.py --live
```

Install Chromium separately with `python -m playwright install chromium` when
executing generated tests.

## Boundaries

- Fetch only public HTTP(S) pages through `website_analyzer.py` and preserve
  SSRF, DNS-rebinding, redirect, size, timeout, and rate-limit protections.
- Keep Ollama and MCP local/private. MCP tools are allowlisted and may not run
  shell commands, arbitrary Python, filesystem operations, or network actions
  outside the existing analyzer.
- Never execute generated browser code in Flask and never submit an
  unconfigured or third-party form.
- Do not add credentials, secrets, paid APIs, cloud inference, or raw
  unrestricted page content to traces.

## Repository conventions

Use Python 3.11, type annotations, explicit JSON contracts, deterministic
Playwright templates, focused pytest regressions, and existing helpers. New
agent logic belongs in `src/`; keep the Flask UI and API compatible.

Generated traces, benchmark reports, downloaded tests, caches, `.env` files,
and credentials are local artifacts. Sanitize evidence and keep final traces
separate from regression-test traces. Do not rewrite historical reports or
backdate autonomy records. Write a specification under `docs/specs/` before a
significant implementation and record measured results truthfully.
