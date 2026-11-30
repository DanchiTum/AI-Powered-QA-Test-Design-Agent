# Decisions

- **Qwen3:4b:** it is the existing local default, requires no paid API, and
  fits the Oracle VM constraint. Cloud profiles remain optional and unverified.
- **Selected components:** structured tool calls, a custom loop, and an own MCP
  server are integrated around existing validation instead of adding a framework.
- **Trusted Playwright templates:** the model proposes actions only; Python
  renders code from allowlisted operations, preventing model-written code
  execution.
- **Static analysis:** it is bounded, explainable, and preserves the existing
  SSRF protections. A crawler was out of scope.
- **No production browser execution:** generated code is for review/download and
  running it on the server would create unnecessary security and resource risk.
- **Reused modules:** analyzer and scenario sanitizer are existing repository
  modules; no external laboratory origin is claimed.
