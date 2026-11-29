import ipaddress
import json
import threading
from unittest.mock import patch

import requests
import pytest

import app as app_module
from ai_service import AIServiceError
from tests.conftest import SAMPLE_HTML
from website_analyzer import parse_html


def _mock_successful_generation(monkeypatch):
    monkeypatch.setattr("app.analyze_website", lambda url: {"url": url, "title": "Sample"})
    monkeypatch.setattr(
        "app.generate_tests",
        lambda *args, **kwargs: {
            "tests": [],
            "code": "",
            "filename": "generated_tests.py",
            "model": "qwen3:4b",
            "duration_seconds": 0,
            "generation_source": "rule_based_fallback",
            "generation_mode": "hybrid",
            "summary": {},
        },
    )


def test_index_route(client):
    response = client.get("/")
    assert response.status_code == 200
    assert b"QA Agent" in response.data


def test_generate_rejects_missing_test_types(client):
    response = client.post(
        "/api/generate",
        json={"url": "https://example.com"},
    )
    assert response.status_code == 400
    assert response.get_json()["code"] == "invalid_test_types"


def test_generate_rejects_invalid_url(client):
    response = client.post(
        "/api/generate",
        json={"url": "ftp://example.com", "test_types": ["functional"]},
    )
    assert response.status_code == 400
    assert response.get_json()["code"] in {"invalid_url", "unsafe_url"}


def test_generate_rejects_ssrf_localhost(client):
    response = client.post(
        "/api/generate",
        json={"url": "http://127.0.0.1/", "test_types": ["functional"]},
    )
    assert response.status_code == 400
    assert response.get_json()["code"] == "unsafe_url"


@pytest.mark.parametrize(
    ("body", "code"),
    [
        ({"url": 42, "test_types": ["functional"]}, "invalid_url"),
        ({"url": "https://example.com", "test_types": ["functional", 1]}, "invalid_test_types"),
        (
            {"url": "https://example.com", "test_types": ["functional"], "generation_mode": []},
            "invalid_generation_mode",
        ),
        (
            {"url": "https://example.com", "test_types": ["functional"], "depth": "unbounded"},
            "invalid_depth",
        ),
        (
            {"url": "https://example.com", "test_types": ["functional"], "unexpected": True},
            "invalid_request",
        ),
        (
            {
                "url": "https://example.com",
                "test_types": ["functional"],
                "requirements": {"test_requirements": ["not", "text"]},
            },
            "invalid_requirements",
        ),
    ],
)
def test_generate_rejects_invalid_request_parameters(client, body, code):
    response = client.post("/api/generate", json=body)
    assert response.status_code == 400
    assert response.get_json()["code"] == code


def test_generate_rejects_oversized_and_non_json_requests(client):
    oversized = client.post(
        "/api/generate",
        data=b"x" * (16 * 1024 + 1),
        content_type="application/json",
    )
    assert oversized.status_code == 413
    assert oversized.get_json()["code"] == "request_too_large"

    non_json = client.post("/api/generate", data="url=https://example.com")
    assert non_json.status_code == 400
    assert non_json.get_json()["code"] == "invalid_json"


def test_generate_rejects_long_urls_and_query_parameters(client):
    too_long = client.post(
        "/api/generate",
        json={"url": "https://example.com/" + "a" * 2048, "test_types": ["functional"]},
    )
    assert too_long.status_code == 400
    assert too_long.get_json()["code"] == "invalid_url"

    query = client.post(
        "/api/generate?mode=ai_only",
        json={"url": "https://example.com", "test_types": ["functional"]},
    )
    assert query.status_code == 400
    assert query.get_json()["code"] == "invalid_request"


def test_generation_rate_limit_is_per_client(client, monkeypatch):
    _mock_successful_generation(monkeypatch)
    app_module.app.config["GENERATION_RATE_LIMIT"] = 3

    responses = [
        client.post(
            "/api/generate",
            json={"url": "https://example.com", "test_types": ["functional"]},
        )
        for _ in range(3)
    ]
    limited = client.post(
        "/api/generate",
        json={"url": "https://example.com", "test_types": ["functional"]},
    )

    assert [response.status_code for response in responses] == [200, 200, 200]
    assert limited.status_code == 429
    assert limited.get_json()["code"] == "rate_limited"


def test_untrusted_forwarded_for_cannot_bypass_rate_limit(client, monkeypatch):
    _mock_successful_generation(monkeypatch)
    app_module.app.config["GENERATION_RATE_LIMIT"] = 1
    app_module.app.config["TRUSTED_PROXY_NETWORKS"] = ()
    payload = {"url": "https://example.com", "test_types": ["functional"]}

    first = client.post(
        "/api/generate", json=payload, headers={"X-Forwarded-For": "198.51.100.1"}
    )
    second = client.post(
        "/api/generate", json=payload, headers={"X-Forwarded-For": "203.0.113.2"}
    )

    assert first.status_code == 200
    assert second.status_code == 429
    assert second.get_json()["code"] == "rate_limited"


def test_trusted_proxy_forwarded_ip_is_used_as_rate_limit_identity(client, monkeypatch):
    _mock_successful_generation(monkeypatch)
    app_module.app.config["GENERATION_RATE_LIMIT"] = 1
    app_module.app.config["TRUSTED_PROXY_NETWORKS"] = (
        ipaddress.ip_network("127.0.0.1/32"),
    )
    payload = {"url": "https://example.com", "test_types": ["functional"]}

    first = client.post(
        "/api/generate", json=payload, headers={"X-Forwarded-For": "198.51.100.1"}
    )
    second = client.post(
        "/api/generate", json=payload, headers={"X-Forwarded-For": "203.0.113.2"}
    )

    assert first.status_code == 200
    assert second.status_code == 200


def test_only_one_generation_runs_at_a_time_and_lock_is_released(client, monkeypatch):
    entered = threading.Event()
    release = threading.Event()
    result_holder = []

    def blocked_analysis(url):
        entered.set()
        assert release.wait(timeout=3)
        return {"url": url, "title": "Sample"}

    monkeypatch.setattr("app.analyze_website", blocked_analysis)
    monkeypatch.setattr(
        "app.generate_tests",
        lambda *args, **kwargs: {
            "tests": [],
            "code": "",
            "filename": "generated_tests.py",
            "model": "qwen3:4b",
            "duration_seconds": 0,
            "generation_source": "rule_based_fallback",
            "generation_mode": "hybrid",
            "summary": {},
        },
    )
    payload = {"url": "https://example.com", "test_types": ["functional"]}

    def first_request():
        with app_module.app.test_client() as thread_client:
            result_holder.append(thread_client.post("/api/generate", json=payload))

    worker = threading.Thread(target=first_request)
    worker.start()
    assert entered.wait(timeout=3)
    busy = client.post("/api/generate", json=payload)
    release.set()
    worker.join(timeout=3)

    assert busy.status_code == 429
    assert busy.get_json()["code"] == "generator_busy"
    assert not worker.is_alive()
    assert result_holder[0].status_code == 200


def test_generation_lock_is_released_after_unexpected_exception(client, monkeypatch):
    _mock_successful_generation(monkeypatch)
    monkeypatch.setattr("app.analyze_website", lambda _url: (_ for _ in ()).throw(RuntimeError()))
    with pytest.raises(RuntimeError):
        client.post(
            "/api/generate",
            json={"url": "https://example.com", "test_types": ["functional"]},
        )

    _mock_successful_generation(monkeypatch)
    response = client.post(
        "/api/generate",
        json={"url": "https://example.com", "test_types": ["functional"]},
    )
    assert response.status_code == 200


def test_generation_lock_is_released_after_ai_timeout(client, monkeypatch):
    successful = {
        "tests": [],
        "code": "",
        "filename": "generated_tests.py",
        "model": "qwen3:4b",
        "duration_seconds": 0,
        "generation_source": "rule_based_fallback",
        "generation_mode": "hybrid",
        "summary": {},
    }
    monkeypatch.setattr("app.analyze_website", lambda url: {"url": url, "title": "Sample"})
    results = iter([AIServiceError("Timed out.", "ai_timeout"), successful])

    def generate_or_timeout(*_args, **_kwargs):
        result = next(results)
        if isinstance(result, Exception):
            raise result
        return result

    monkeypatch.setattr("app.generate_tests", generate_or_timeout)
    payload = {"url": "https://example.com", "test_types": ["functional"]}

    timed_out = client.post("/api/generate", json=payload)
    recovered = client.post("/api/generate", json=payload)

    assert timed_out.status_code == 504
    assert recovered.status_code == 200


def test_generate_succeeds_with_only_url_and_selected_test_types(client):
    analysis = parse_html(SAMPLE_HTML, "https://example.com/login")
    username_id = next(
        element["element_id"]
        for element in analysis["elements"]
        if element.get("name") == "username"
    )
    model_payload = {
        "model": "qwen3:4b:latest",
        "message": {
            "content": json.dumps(
                {
                    "tests": [
                        {
                            "id": "TC-001",
                            "type": "functional",
                            "title": "Enter a username",
                            "description": "Enters a sample value and verifies the page title.",
                            "steps": ["Open the page", "Fill the username field"],
                            "expected_result": "The page title is Login Lab and the username value is sample_input.",
                            "actions": [
                                {"op": "goto", "url": "https://example.com/login"},
                                {"op": "fill", "element_id": username_id, "value": "sample_input"},
                            ],
                            "assertions": [
                                {"op": "expect_title", "text": "Login Lab"},
                                {"op": "expect_value", "element_id": username_id, "value": "sample_input"},
                            ],
                        }
                    ]
                }
            )
        }
    }

    with patch("app.analyze_website", return_value=analysis):
        with patch("ai_service.requests.post") as post:
            post.return_value.status_code = 200
            post.return_value.json.return_value = model_payload
            response = client.post(
                "/api/generate",
                json={
                    "url": "https://example.com/login",
                    "test_types": ["functional"],
                },
            )

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["filename"] == "generated_tests.py"
    assert payload["tests"]
    assert "def test_" in payload["code"]
    assert "expect(page)" in payload["code"]
    assert payload["model"] == "qwen3:4b:latest"
    assert payload["generation_source"] in {"ai", "hybrid"}
    assert payload["generation_mode"] == "hybrid"
    assert payload["duration_seconds"] >= 0
    assert "origin" in payload["tests"][0]
    assert "summary" in payload
    assert payload["summary"]["accepted_ai_scenarios"] >= 1
    assert payload["code"].index(
        'page.goto(TARGET_URL, wait_until="domcontentloaded")'
    ) < payload["code"].index(
        "expect(page).to_have_title"
    )
    assert post.call_args.kwargs["proxies"] == {"http": None, "https": None}


def test_hybrid_reports_malformed_ai_json_and_uses_labeled_fallback(client):
    analysis = parse_html(SAMPLE_HTML, "https://example.com/login")
    with patch("app.analyze_website", return_value=analysis):
        with patch("ai_service.requests.post") as post:
            post.return_value.status_code = 200
            post.return_value.json.return_value = {"message": {"content": "not-json"}}
            response = client.post(
                "/api/generate",
                json={"url": "https://example.com/login", "test_types": ["negative"]},
            )
    assert response.status_code == 200
    payload = response.get_json()
    assert payload["generation_source"] == "rule_based_fallback"
    assert payload["model"] == "qwen3:4b"
    assert payload["summary"]["ollama_error"]
    assert {test["origin"] for test in payload["tests"]} == {"rule_based_fallback"}


def test_hybrid_reports_missing_model_and_uses_labeled_fallback(client):
    analysis = parse_html(SAMPLE_HTML, "https://example.com/login")
    with patch("app.analyze_website", return_value=analysis):
        with patch("ai_service.requests.post") as post:
            post.return_value.status_code = 404
            post.return_value.json.return_value = {"error": "model not found"}
            response = client.post(
                "/api/generate",
                json={"url": "https://example.com/login", "test_types": ["functional"]},
            )
    assert response.status_code == 200
    payload = response.get_json()
    assert payload["generation_source"] == "rule_based_fallback"
    assert "model" in payload["summary"]["ollama_error"].lower()


def test_ai_only_returns_error_when_ollama_response_is_malformed(client):
    analysis = parse_html(SAMPLE_HTML, "https://example.com/login")
    with patch("app.analyze_website", return_value=analysis):
        with patch("ai_service.requests.post") as post:
            post.return_value.status_code = 200
            post.return_value.json.return_value = {"message": {"content": "not-json"}}
            response = client.post(
                "/api/generate",
                json={
                    "url": "https://example.com/login",
                    "test_types": ["negative"],
                    "generation_mode": "ai_only",
                },
            )
    assert response.status_code == 502
    assert response.get_json()["code"] == "malformed_ai_response"


def test_hybrid_reports_initial_ollama_timeout_and_uses_fallback(client):
    analysis = parse_html(SAMPLE_HTML, "https://example.com/login")
    with patch("app.analyze_website", return_value=analysis):
        with patch("ai_service.requests.post", side_effect=requests.Timeout):
            response = client.post(
                "/api/generate",
                json={"url": analysis["url"], "test_types": ["functional"]},
            )
    assert response.status_code == 200
    payload = response.get_json()
    assert payload["generation_source"] == "rule_based_fallback"
    assert "initial request" in payload["summary"]["fallback_reason"]
    assert payload["summary"]["ollama_error"]


def test_health_reports_missing_ollama(client):
    with patch("app.check_ollama", return_value={"ollama": False, "model": "qwen3:4b", "model_available": False}):
        response = client.get("/api/health")
    assert response.status_code == 503
    body = response.get_json()
    assert body["status"] == "unavailable"
    assert body["ollama"] is False


def test_health_ok(client):
    with patch(
        "app.check_ollama",
        return_value={"ollama": True, "model": "qwen3:4b", "model_available": True},
    ):
        response = client.get("/api/health")
    assert response.status_code == 200
    assert response.get_json()["status"] == "ok"
