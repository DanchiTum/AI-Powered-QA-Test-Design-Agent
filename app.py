from __future__ import annotations

import os

from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request

from ai_service import AIServiceError, check_ollama, generate_tests
from website_analyzer import WebsiteAnalyzerError, analyze_website

load_dotenv()

app = Flask(__name__)

ALLOWED_TEST_TYPES = {"functional", "negative"}
HTTP_BY_CODE = {
    "invalid_url": 400,
    "unsafe_url": 400,
    "unsafe_redirect": 400,
    "website_unavailable": 502,
    "website_timeout": 504,
    "analyze_error": 502,
    "ollama_unavailable": 503,
    "model_unavailable": 503,
    "ai_timeout": 504,
    "malformed_ai_response": 502,
    "ai_error": 502,
    "invalid_test_types": 400,
    "invalid_generation_mode": 400,
    "invalid_requirements": 400,
    "invalid_depth": 400,
    "no_usable_ai_tests": 502,
    "no_usable_tests": 422,
}


@app.route("/")
def index():
    return render_template("index.html")


@app.get("/api/health")
def health():
    status = check_ollama()
    ok = bool(status.get("ollama") and status.get("model_available"))
    payload = {
        "status": "ok" if ok else "unavailable",
        "ollama": status.get("ollama"),
        "model": status.get("model"),
        "model_available": status.get("model_available"),
    }
    return jsonify(payload), 200 if ok else 503


@app.post("/api/generate")
def generate():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return _error("Request body must be JSON.", "invalid_url", 400)

    url = data.get("url")
    test_types = _normalize_test_types(data.get("test_types"))
    if not test_types:
        return _error(
            "Select at least one test type: functional and/or negative.",
            "invalid_test_types",
            400,
        )

    try:
        analysis = analyze_website(str(url) if url is not None else "")
        result = generate_tests(
            analysis,
            test_types,
            mode=str(data.get("generation_mode") or "hybrid"),
            requirements=data.get("requirements"),
        )
    except (WebsiteAnalyzerError, AIServiceError) as exc:
        details = exc.details if isinstance(exc, AIServiceError) else None
        return _error(str(exc), exc.code, HTTP_BY_CODE.get(exc.code, 502), details)

    return jsonify(
        {
            "tests": result["tests"],
            "code": result["code"],
            "filename": result["filename"],
            "url": analysis.get("url"),
            "title": analysis.get("title"),
            "model": result["model"],
            "duration_seconds": result["duration_seconds"],
            "generation_source": result["generation_source"],
            "generation_mode": result["generation_mode"],
            "summary": result["summary"],
        }
    )


def _normalize_test_types(value) -> list[str]:
    if not isinstance(value, list):
        return []
    types = []
    for item in value:
        name = str(item).strip().lower()
        if name in ALLOWED_TEST_TYPES and name not in types:
            types.append(name)
    return types


def _error(message: str, code: str, status: int, details: dict | None = None):
    payload = {"error": message, "code": code}
    if details:
        payload["details"] = details
    return jsonify(payload), status


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
