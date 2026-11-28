import json
from unittest.mock import patch

import requests

from tests.conftest import SAMPLE_HTML
from website_analyzer import parse_html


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
                            "title": "Login form is visible",
                            "description": "Evidence-based visibility check",
                            "steps": ["Open the page", "Look at the form"],
                            "expected_result": "Username and password fields are visible",
                            "actions": [
                                {"op": "goto", "url": "https://example.com/login"},
                            ],
                            "assertions": [
                                {"op": "expect_title", "text": "Login Lab"},
                                {"op": "expect_visible", "element_id": username_id},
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
    assert payload["code"].index("page.goto(TARGET_URL)") < payload["code"].index(
        "expect(page).to_have_title"
    )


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
