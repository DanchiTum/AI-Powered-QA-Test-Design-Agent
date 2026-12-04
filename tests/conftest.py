import pytest

import app as app_module
import ai_service
from app import app

@pytest.fixture(autouse=True)
def isolate_generation_environment(monkeypatch):
    """Keep local .env settings from changing ordinary test behavior."""
    monkeypatch.setenv("QA_MCP_TRANSPORT", "inprocess")
    monkeypatch.setenv("QA_REQUIRE_NATIVE_TOOL_CALL", "0")
    monkeypatch.setenv("OLLAMA_MODEL", ai_service.DEFAULT_MODEL)
    monkeypatch.setenv("QA_TRACE_DIR", "docs/traces/test-runtime")


@pytest.fixture
def client():
    app.config["TESTING"] = True
    app.config["GENERATION_RATE_LIMIT"] = 3
    app.config["GENERATION_RATE_WINDOW_SECONDS"] = 600
    with app_module._rate_lock:
        app_module._generation_requests.clear()
    with app.test_client() as test_client:
        yield test_client


SAMPLE_HTML = """
<!doctype html>
<html>
<head><title>Login Lab</title></head>
<body>
  <h1>Login</h1>
  <form id="login" method="post" action="/login">
    <label for="username">Username</label>
    <input id="username" name="username" type="text" required>
    <label for="password">Password</label>
    <input id="password" name="password" type="password" required>
    <label for="email">Email</label>
    <input id="email" name="email" type="email">
    <button type="submit">Login</button>
  </form>
  <a href="/about">About</a>
</body>
</html>
"""
