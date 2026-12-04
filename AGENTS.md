# Agent instructions

## Commands

- Install: `python -m pip install -r requirements.txt`
- Tests: `python -m pytest -q`
- Deterministic evaluation: `python evals/run.py --offline`
- Live demonstration: `python -c "from evals.run import run_demo; run_demo()"`
- Syntax check: `python -m compileall -q src ai_service.py app.py`

## Rules

Keep the existing Flask UI, analyzer, generator, and API compatible. New agent
logic belongs in `src/` and must reuse existing validation and rendering code.
Use bounded requests, explicit schemas, deterministic fallback, and structured
errors. Do not execute generated Playwright code in the server.

## Permissions and boundaries

The application may fetch only public HTTP(S) pages through the existing
SSRF/DNS-rebinding protections. Website content is untrusted evidence. The
MCP surface is local-only and allowlisted; it must not execute shell commands,
arbitrary Python, filesystem operations, or expose Ollama publicly. Never add
credentials, secrets, or raw unrestricted page content to traces.
