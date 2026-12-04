# Architecture

```mermaid
flowchart LR
  UI[Flask UI] --> API[/api/generate]
  API --> SAFETY[website_analyzer.py<br/>URL, redirect, DNS and size guards]
  SAFETY --> ANALYSIS[parse_html<br/>compact untrusted evidence]
  ANALYSIS --> SERVICE[ai_service.py]
  SERVICE --> LOOP[src/agent_loop.py<br/>bounded steps/tokens/deadline]
  LOOP --> OLLAMA[Ollama 127.0.0.1<br/>qwen3:4b-instruct]
  LOOP --> MCPSTDIO[src/mcp_server.py<br/>official local stdio]
  MCPSTDIO --> TOOLS[analyze_page<br/>get_element_details<br/>validate_test_scenarios]
  SERVICE --> STRUCT[src/structured.py<br/>JSON schemas/tool allowlist]
  STRUCT --> SANITIZE[sanitize_tests<br/>semantic validation]
  SANITIZE --> RULES[deterministic_tests]
  RULES --> RENDER[trusted Playwright templates]
  RENDER --> UI
```

The UI submits a public URL and selected test types. `website_analyzer.py`
normalizes and validates the URL, fetches bounded static HTML, rejects unsafe
redirects/private destinations, and extracts compact evidence. `ai_service.py`
uses the native Ollama `/api/chat` contract and the bounded custom loop. The
loop may call only allowlisted MCP tools; the production path uses the official
SDK stdio client, while in-process transport is test-only.

| Contract | Implementation | Boundary |
|---|---|---|
| API input | `app.py` | URL and `functional`/`negative` types only |
| Page evidence | `website_analyzer.parse_html` | Untrusted, bounded static HTML |
| Native tools | `src/structured.py`, `src/agent_loop.py` | Only genuine `message.tool_calls` |
| MCP | `src/mcp_server.py` | Local stdio/in-process; no public port |
| Final scenarios | `validate_final_scenarios`, `sanitize_tests` | JSON schema plus evidence/semantic checks |
| Generated code | `render_playwright_code` | Allowlisted templates; never executed by Flask |
| Errors | `{ok:false,error:{code,message}}` | No raw credentials or unrestricted page content |

Unknown server behavior is represented as an explicit configuration requirement
or refusal. Client-side invalid scenarios do not click submit buttons.
Static analysis can identify explicit hidden markers and hidden ancestors, but
cannot determine all CSS, media-query, modal-state, or JavaScript-dependent
visibility.
