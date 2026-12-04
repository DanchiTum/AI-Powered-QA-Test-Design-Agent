# AI-Powered QA Test Design Agent

A Flask application that analyzes a public website's static HTML and creates useful Functional and/or Negative Playwright test scenarios. The local application uses AI-assisted scenario generation with Ollama `qwen3:4b-instruct`, validated against extracted page evidence. Hybrid generation supplements accepted AI scenarios with deterministic rule-based scenarios where useful. Python then renders the accepted plans into Playwright code using deterministic templates.

**Task:** turn bounded, public static-page evidence into reviewable QA scenarios.
**User:** a QA engineer or developer testing a public page they are authorized to inspect.
**Input:** one public HTTP(S) URL and one or more requested test types.
**Output:** validated scenario JSON and deterministic Python/Playwright source for review and download.

The three explicit boundaries are: **domain**—static public-page QA only, not complete application testing;
**technical**—local Ollama, bounded MCP tools, no server-side browser execution, and allowlisted actions;
**ethical/legal**—only authorized public read-only analysis, no credentials or third-party submissions.

The model does not write or execute Python. Generated tests are shown for review and downloaded to the user's computer; the Flask server never executes generated test code. This is a local, free application and does not require API keys or paid AI services.

## Features

- Simple UI: enter a website URL and select Functional Tests and/or Negative Tests.
- Static HTML analysis of forms, inputs, labels, buttons, links, select options, and HTML validation constraints.
- Automatic Hybrid generation with Qwen3:4b-instruct as the primary scenario source and rule-based supplementation when appropriate.
- Semantic validation and deduplication across AI and rule-based scenarios; unsupported or contradictory plans are rejected.
- Deterministic Playwright code generation, unique selectors, initial navigation, scenario origins, and generation diagnostics.
- Copy and download the generated Python tests from the results view.
- SSRF, unsafe redirect, private-address, and NAT64 protections when fetching target pages.
- Optional API-only generation requirements for explicit server-side outcomes. These controls are not exposed in the simple UI.

The measurable success criterion is that every benchmark case must either satisfy its evidence/behavior expectation or produce the specified refusal/budget reason; this is useful because unsupported behavior must not be hidden by plausible-looking code. It is not a promise of complete website coverage or a fixed test count. Rule-based tests are identified as such and are not represented as AI-generated.

## Technology stack

- Python 3.11+
- Flask 3.0.3
- Local Ollama with `qwen3:4b-instruct` (the previous `qwen3:4b` Thinking model remains experimental)
- Requests and Beautiful Soup for static website retrieval and analysis
- Playwright and pytest-playwright for generated browser tests
- pytest for the internal regression suite
- Gunicorn for Linux/Render WSGI hosting

## Architecture

```text
Browser UI
  -> Flask /api/generate
  -> safety-checked static HTML analyzer
  -> compact page evidence
  -> Ollama scenario proposals and/or deterministic rules
  -> semantic validation and cross-source deduplication
  -> deterministic Python/Playwright templates
  -> browser results, copy, and download
```

The UI sends the target URL and selected test types. Flask fetches only static HTML through the analyzer's network-safety checks. In Hybrid mode, `ai_service.py` sends compact evidence to the configured Ollama endpoint using `qwen3:4b-instruct`; the model returns structured actions and assertions, not source code. The service validates these against the page evidence, supplements missing supported coverage with rules, and renders Python from trusted templates. Generated code is syntax-checked but not run by Flask.

The UI automatically uses Hybrid generation and the Standard depth default. Direct API callers may provide optional generation-mode or test-requirement fields; the frontend does not show these advanced settings. Credentials are not sent to Ollama. Generated tests that need configured credentials read them from environment variables at test execution time.

## Coursework completion

This submission integrates the three selected course components into the existing
workflow:

- `src/structured.py` defines tool contracts, argument validation, allowlisted
  dispatch, structured errors, and final-output checks.
- `src/agent_loop.py` implements bounded custom steps, token accounting,
  deadlines, tool-result continuation, and explicit stop reasons.
- `src/mcp_server.py` exposes bounded `analyze_page`, `get_element_details`, and
  `validate_test_scenarios` tools over a private in-process client and local
  stdio transport.

The Flask generation path invokes MCP evidence and validation while retaining
the existing sanitizer, deterministic baseline, and trusted Playwright renderer.
Model calls are traced to sanitized JSONL records under `docs/traces/` when
enabled. `qwen3:4b-instruct` is the primary local model and `qwen3:4b` is an
experimental Thinking profile; no paid or cloud API is required, including on
the Oracle deployment.

Run the coursework checks:

```powershell
python -m compileall -q src ai_service.py app.py
python -m ruff check src evals
python -m mypy src --follow-imports=skip
python -m pytest -q
python evals/run.py --offline
python -m src.mcp_server
```

The live end-to-end demonstration is `python evals/run.py --live`. MCP
Inspector verification was performed with `tools/list` and
`tools/call analyze_page`; current sanitized evidence is under `docs/traces/`.
Current deployment: <https://144.24.165.137>.

For a clean-clone check, use a separate directory without copying `.env`,
`.venv`, caches, or traces. On Windows:

```powershell
git clone https://github.com/DanchiTum/AI-Powered-QA-Test-Design-Agent.git qa-agent-clean
Set-Location .\qa-agent-clean
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m playwright install chromium
```

On Linux:

```bash
git clone https://github.com/DanchiTum/AI-Powered-QA-Test-Design-Agent.git qa-agent-clean
cd qa-agent-clean
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m playwright install chromium
```

Run the same compile, lint, typecheck, test, and offline-evaluation commands
from the activated environment. A clean-clone run must not be described as
live Ollama verification unless the local model is separately installed.

## Local installation (Windows)

1. Install Python 3.11 or newer and [Ollama for Windows](https://ollama.com/download).
2. Open PowerShell in the repository and create/activate a virtual environment:

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   python -m pip install --upgrade pip
   python -m pip install -r requirements.txt
   python -m playwright install chromium
   if (-not (Test-Path .env)) { Copy-Item .env.example .env }
   ```

   If `.env` already exists, keep it and edit it locally rather than overwriting it.
3. Pull the local model once:

   ```powershell
   ollama pull qwen3:4b-instruct
   ```

   Ensure Ollama is running. If it is not already running as a service, start it with `ollama serve` in a separate terminal. Keep its default local endpoint private; do not expose port `11434` to the public internet.
4. Review `.env` and set only the local Ollama options you need (see below).
5. Start Flask in the activated virtual environment:

   ```powershell
   python app.py
   ```

6. Open <http://127.0.0.1:5000>.

## Oracle Cloud deployment (Ubuntu 24.04 ARM64)

Use an OCI Ampere VM with 2 OCPU and 12 GB RAM. In the VCN security list or network security group, allow inbound SSH only from your administration IP and allow public web traffic only on ports 80/443. Do not expose ports 5000, 8000, or 11434.

Install the application and system packages:

```bash
sudo apt update
sudo apt install -y git nginx python3-venv python3-pip
sudo adduser --system --group --home /opt/qa-agent qa-agent
sudo -u qa-agent git clone https://github.com/DanchiTum/AI-Powered-QA-Test-Design-Agent.git /opt/qa-agent
sudo -u qa-agent python3 -m venv /opt/qa-agent/.venv
sudo -u qa-agent /opt/qa-agent/.venv/bin/pip install --upgrade pip
sudo -u qa-agent /opt/qa-agent/.venv/bin/pip install -r /opt/qa-agent/requirements.txt
```

Install Ollama on the VM, bind its service to loopback, and download the local model:

```bash
curl -fsSL https://ollama.com/install.sh | sh
sudo systemctl edit ollama
```

Add this systemd override:

```ini
[Service]
Environment="OLLAMA_HOST=127.0.0.1:11434"
```

Then activate it and fetch the model:

```bash
sudo systemctl daemon-reload
sudo systemctl restart ollama
ollama pull qwen3:4b-instruct
```

Create the application environment file and keep it readable only by the service account:

```bash
sudo install -d -o root -g qa-agent -m 0750 /etc/qa-agent
sudo cp /opt/qa-agent/.env.example /etc/qa-agent/qa-agent.env
sudo chown root:qa-agent /etc/qa-agent/qa-agent.env
sudo chmod 0640 /etc/qa-agent/qa-agent.env
sudoedit /etc/qa-agent/qa-agent.env
```

Create `/etc/systemd/system/qa-agent.service`:

```ini
[Unit]
Description=AI-Powered QA Test Design Agent
After=network-online.target ollama.service
Wants=network-online.target

[Service]
Type=simple
User=qa-agent
Group=qa-agent
WorkingDirectory=/opt/qa-agent
EnvironmentFile=/etc/qa-agent/qa-agent.env
ExecStart=/opt/qa-agent/.venv/bin/gunicorn --bind 127.0.0.1:8000 --workers 1 --threads 2 --timeout 240 app:app
Restart=on-failure
RestartSec=5
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true
ReadWritePaths=/opt/qa-agent

[Install]
WantedBy=multi-user.target
```

Start the service:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now qa-agent
sudo systemctl status qa-agent
```

Configure Nginx for your domain and TLS certificate (for example, certificates provisioned with Certbot). The critical proxy setting is to **replace**, not append to, the incoming forwarded-for header. This lets the app trust only its loopback Nginx peer and prevents clients from choosing their own rate-limit identity:

```nginx
server {
    listen 80;
    server_name qa.example.com;
    return 301 https://$host$request_uri;
}

server {
    listen 443 ssl;
    server_name qa.example.com;

    ssl_certificate /etc/letsencrypt/live/qa.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/qa.example.com/privkey.pem;
    client_max_body_size 16k;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_connect_timeout 5s;
        proxy_read_timeout 250s;
    }
}
```

Enable the site, check the configuration, and reload Nginx:

```bash
sudoedit /etc/nginx/sites-available/qa-agent
sudo ln -s /etc/nginx/sites-available/qa-agent /etc/nginx/sites-enabled/qa-agent
sudo nginx -t
sudo systemctl enable --now nginx
sudo systemctl reload nginx
```

`TRUSTED_PROXY_IPS` must contain only the immediate proxy addresses that connect to Gunicorn. The example trusts loopback because Nginx and Gunicorn are on this VM; keep Nginx bound to the local upstream and overwrite `X-Forwarded-For` as shown. If another load balancer is placed in front, configure its exact trusted network at the proxy layer and avoid accepting client-supplied forwarding chains. The in-memory rate limiter is per process, so retain one Gunicorn worker; the two worker threads share the concurrency lock and rate state.

## Environment configuration

`.env.example` contains local defaults. In production, copy it to the systemd environment file as described above; `.env` is ignored by Git and must not be committed.

| Variable | Default | Purpose |
| --- | --- | --- |
| `OLLAMA_URL` | `http://127.0.0.1:11434` | Local Ollama endpoint; only localhost and loopback addresses are accepted |
| `OLLAMA_MODEL` | `qwen3:4b-instruct` | Primary local model name |
| `OLLAMA_TIMEOUT` | `180` | Per-request timeout in seconds |
| `OLLAMA_GENERATION_DEADLINE` | `180` | Overall generation deadline in seconds |
| `OLLAMA_NUM_PREDICT` | `512` | Requested output-token limit; the service clamps it to 256–768 |
| `MAX_REQUEST_BODY_BYTES` | `16384` | Maximum Flask request body size; cannot be configured above 16 KiB |
| `GENERATION_RATE_LIMIT` | `3` | Generation requests allowed per client per rate-limit window |
| `GENERATION_RATE_WINDOW_SECONDS` | `600` | Rate-limit window length in seconds |
| `TRUSTED_PROXY_IPS` | `127.0.0.1/32,::1/128` | Immediate reverse proxies whose single `X-Forwarded-For` address may be trusted |

Generated tests may require `QA_USERNAME`, `QA_PASSWORD`, or `QA_EMAIL`. Set these in the shell where pytest will run them, not in the website URL or source code. Do not use real production credentials.

The Flask `GET /api/health` endpoint reports whether the Flask process can reach its configured Ollama service and find the selected model. A failed health check does not affect the static website itself; it means AI-backed generation is unavailable in that environment.

## Generate, download, and execute tests

1. In the UI, enter a target URL and select Functional Tests and/or Negative Tests.
2. Review the generated test cards and Python code. Each test's origin is tracked; scenarios may be AI-generated or rule-based.
3. Use **Copy** or **Download** to save `generated_tests.py`.
4. In a separate local terminal, activate the Python environment, install Chromium if needed, set any required test-only credentials, and execute the reviewed file:

   ```powershell
   .\.venv\Scripts\Activate.ps1
   python -m playwright install chromium
   $env:QA_USERNAME = "your-test-user"
   $env:QA_PASSWORD = "your-test-password"
   pytest .\generated_tests.py
   ```

   Set only variables the generated test requires. Review the file before execution and run it only against a site you are authorized to test. The app does not execute this file on the Flask server.

Unknown server-side behavior, such as a login success destination or application-specific error text, is not invented. Such scenarios require explicit outcome configuration through the API or manual adaptation after observing the application. The simple UI intentionally has no advanced configuration controls.

## API

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/` | Serve the web interface |
| `GET` | `/api/health` | Check Ollama and model availability from the Flask host |
| `POST` | `/api/generate` | Analyze the requested URL and generate tests |

The basic generate request contains `url` and `test_types` (a list containing `functional`, `negative`, or both). The backend defaults to Hybrid generation. Direct API callers can optionally pass `generation_mode` and `requirements`; these fields are not required by the frontend. Errors include a message and a machine-readable code.

## Internal tests

Install dependencies as above, activate the virtual environment, then run the full suite:

```powershell
python -m pytest -o addopts=''
```

The internal tests cover the Flask API, static analyzer, semantic validator, deterministic code renderer, security protections, and frontend behavior. They use mocked Ollama/site responses and controlled fixtures; they are not a substitute for testing generated code against each target website.

## Coursework verification

The final coursework evidence is summarized in [docs/results.md](docs/results.md)
and [evals/report.md](evals/report.md). The corrected offline benchmark is
10/10. The latest recorded local live evaluation used genuine native tool calls
and MCP stdio; its AI acceptance, rejection reasons, latency, token usage, and
fallback metrics are reported separately. These are measured runs, not a claim
of universal AI reliability. The historical report in
[docs/testing-results.md](docs/testing-results.md) is preserved unchanged.

## Render and other public deployments

The repository does not contain a `render.yaml` or `Procfile`, so the Render dashboard's current build/start settings cannot be independently verified from this checkout. `gunicorn` is included for non-Windows installations, and Flask exposes the WSGI application as `app`. A Render Web Service using this checkout can use:

- Build command: `pip install -r requirements.txt`
- Start command: `gunicorn --bind 0.0.0.0:$PORT app:app`

The public interface and the fully functional local application are not equivalent. Ollama requests are made by the Flask server, never by browser JavaScript to the visitor's computer. On Render, `localhost:11434` refers to the Render instance—not the user's PC. Unless a private Ollama service is deliberately provisioned in the same hosting environment, `/api/health` will report Ollama unavailable and AI-backed generation will fail. This project is intended to provide full generation locally with Ollama on the same machine. Do not point a public service at a user's private computer or expose Ollama publicly.

## Limitations and security

- **Static analysis only:** the analyzer reads an HTTP response; it does not execute JavaScript, render a SPA, explore dynamic states, submit forms, or discover controls added after page load. Inline handler names may be noted, but their code is not executed and their behavior is not claimed as tested.
- **Evidence-limited scenarios:** the model can propose invalid or unsupported plans. Semantic validation rejects them; Hybrid rules supplement only supported behavior. Not every scenario comes from AI, and neither AI nor rules guarantee full website coverage.
- **Unknown server outcomes:** authentication, redirects, and application-specific error messages require observed/configured evidence. The system does not invent credentials or expected outcomes.
- **Target access:** generation requires the Flask host to reach the target website. Generated tests also require a working browser installation and an authorized, reachable target.
- **Public hosting:** the current repository has no checked-in Render manifest, and a public host does not inherit the user's local Ollama installation.
- **Network safety:** website fetches are checked against unsafe/private destinations and redirects, including NAT64-related cases. Website HTML and AI output are untrusted; generated Python is never executed by the Flask service.
- **Production limits:** generation is serialized and returns HTTP 429 when busy. The default per-client limit is three requests per ten minutes. For multiple app processes or VM replicas, replace the in-memory limiter with shared storage before scaling beyond the documented one-worker deployment.
