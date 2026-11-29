from __future__ import annotations

import ipaddress
import os
import threading
import time
from collections import defaultdict, deque

from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request
from werkzeug.exceptions import BadRequest, RequestEntityTooLarge, UnsupportedMediaType

from ai_service import AIServiceError, check_ollama, generate_tests
from website_analyzer import MAX_URL_LENGTH, WebsiteAnalyzerError, analyze_website

load_dotenv()

app = Flask(__name__)

MAX_ALLOWED_REQUEST_BYTES = 16 * 1024


def _positive_int_env(name: str, default: int, maximum: int | None = None) -> int:
    raw = os.environ.get(name)
    try:
        value = int(raw) if raw is not None else default
    except ValueError as exc:
        raise ValueError(f"{name} must be a positive integer.") from exc
    if value < 1 or (maximum is not None and value > maximum):
        if maximum is not None:
            raise ValueError(f"{name} must be an integer between 1 and {maximum}.")
        raise ValueError(f"{name} must be a positive integer.")
    return value


def _proxy_networks_from_env() -> tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...]:
    configured = os.environ.get("TRUSTED_PROXY_IPS", "")
    return tuple(
        ipaddress.ip_network(entry.strip(), strict=False)
        for entry in configured.split(",")
        if entry.strip()
    )


request_body_limit = _positive_int_env(
    "MAX_REQUEST_BODY_BYTES", MAX_ALLOWED_REQUEST_BYTES, MAX_ALLOWED_REQUEST_BYTES
)
app.config.update(
    MAX_CONTENT_LENGTH=request_body_limit,
    GENERATION_RATE_LIMIT=_positive_int_env("GENERATION_RATE_LIMIT", 3),
    GENERATION_RATE_WINDOW_SECONDS=_positive_int_env(
        "GENERATION_RATE_WINDOW_SECONDS", 600
    ),
    TRUSTED_PROXY_NETWORKS=_proxy_networks_from_env(),
)

_generation_lock = threading.Lock()
_rate_lock = threading.Lock()
_generation_requests: dict[str, deque[float]] = defaultdict(deque)

ALLOWED_TEST_TYPES = {"functional", "negative"}
ALLOWED_GENERATION_MODES = {"ai_only", "hybrid", "rule_based_only"}
ALLOWED_DEPTHS = {"quick", "standard", "extended", "comprehensive"}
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
    "invalid_request": 400,
    "invalid_json": 400,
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
    if request.args:
        return _error("Query parameters are not accepted.", "invalid_request", 400)
    if not request.is_json:
        return _error(
            "Content-Type must be application/json.",
            "invalid_json",
            400,
        )
    try:
        data = request.get_json(silent=False)
    except (BadRequest, UnsupportedMediaType):
        return _error("Request body must contain valid JSON.", "invalid_json", 400)
    if not isinstance(data, dict):
        return _error("Request body must be a JSON object.", "invalid_json", 400)
    allowed_fields = {"url", "test_types", "generation_mode", "depth", "requirements"}
    if set(data) - allowed_fields:
        return _error("Request contains unsupported parameters.", "invalid_request", 400)

    url = data.get("url")
    if not isinstance(url, str) or not url.strip():
        return _error("A website URL is required.", "invalid_url", 400)
    if len(url.strip()) > MAX_URL_LENGTH:
        return _error("The website URL is too long.", "invalid_url", 400)

    raw_test_types = data.get("test_types")
    if raw_test_types is not None and (
        not isinstance(raw_test_types, list)
        or len(raw_test_types) > len(ALLOWED_TEST_TYPES)
        or any(
            not isinstance(item, str) or item.strip().lower() not in ALLOWED_TEST_TYPES
            for item in raw_test_types
        )
    ):
        return _error(
            "Test types must be functional and/or negative.",
            "invalid_test_types",
            400,
        )
    test_types = _normalize_test_types(raw_test_types)
    if not test_types:
        return _error(
            "Select at least one test type: functional and/or negative.",
            "invalid_test_types",
            400,
        )

    mode = data.get("generation_mode", "hybrid")
    if not isinstance(mode, str) or mode.strip().lower() not in ALLOWED_GENERATION_MODES:
        return _error(
            "Generation mode must be ai_only, hybrid, or rule_based_only.",
            "invalid_generation_mode",
            400,
        )
    depth = data.get("depth", "comprehensive")
    if not isinstance(depth, str) or depth.strip().lower() not in ALLOWED_DEPTHS:
        return _error(
            "Generation depth must be quick, standard, extended, or comprehensive.",
            "invalid_depth",
            400,
        )
    requirements = data.get("requirements")
    invalid_requirements = _validate_requirements(requirements)
    if invalid_requirements:
        return _error(invalid_requirements, "invalid_requirements", 400)

    client_ip = _client_ip()
    if not _allow_generation_request(client_ip):
        return _error(
            "Generation rate limit exceeded. Try again later.",
            "rate_limited",
            429,
        )
    if not _generation_lock.acquire(blocking=False):
        return _error("The generator is busy. Please try again shortly.", "generator_busy", 429)

    try:
        analysis = analyze_website(url)
        result = generate_tests(
            analysis,
            test_types,
            depth=depth,
            mode=mode,
            requirements=requirements,
        )
    except (WebsiteAnalyzerError, AIServiceError) as exc:
        details = exc.details if isinstance(exc, AIServiceError) else None
        return _error(str(exc), exc.code, HTTP_BY_CODE.get(exc.code, 502), details)
    finally:
        _generation_lock.release()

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


def _validate_requirements(value) -> str | None:
    if value is None:
        return None
    if not isinstance(value, dict):
        return "Requirements must be a JSON object."
    allowed = {
        "test_requirements",
        "success_url",
        "success_indicator",
        "error_indicators",
    }
    if set(value) - allowed:
        return "Requirements contain unsupported parameters."
    string_limits = {
        "test_requirements": 1000,
        "success_url": 300,
        "success_indicator": 200,
    }
    for key, limit in string_limits.items():
        item = value.get(key)
        if item is not None and (
            not isinstance(item, str)
            or len(item) > limit
            or any(ord(char) < 32 for char in item)
        ):
            return f"{key} must be a string of at most {limit} characters."
    errors = value.get("error_indicators")
    if errors is not None:
        if isinstance(errors, str):
            errors = errors.split(",")
        if (
            not isinstance(errors, list)
            or len(errors) > 6
            or any(
                not isinstance(item, str)
                or len(item) > 200
                or any(ord(char) < 32 for char in item)
                for item in errors
            )
        ):
            return "Error indicators must contain at most six strings of 200 characters."
    return None


def _trusted_proxy_networks() -> tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...]:
    return tuple(app.config["TRUSTED_PROXY_NETWORKS"])


def _client_ip() -> str:
    peer_text = request.remote_addr or ""
    try:
        peer = ipaddress.ip_address(peer_text)
    except ValueError:
        return peer_text or "unknown"

    if any(
        peer.version == network.version and peer in network
        for network in _trusted_proxy_networks()
    ):
        forwarded = request.headers.get("X-Forwarded-For", "").strip()
        if forwarded and "," not in forwarded:
            try:
                return str(ipaddress.ip_address(forwarded))
            except ValueError:
                pass
    return str(peer)


def _allow_generation_request(client_ip: str) -> bool:
    now = time.monotonic()
    window = app.config["GENERATION_RATE_WINDOW_SECONDS"]
    limit = app.config["GENERATION_RATE_LIMIT"]
    with _rate_lock:
        for ip, timestamps in list(_generation_requests.items()):
            while timestamps and timestamps[0] <= now - window:
                timestamps.popleft()
            if not timestamps:
                _generation_requests.pop(ip, None)
        timestamps = _generation_requests[client_ip]
        if len(timestamps) >= limit:
            return False
        timestamps.append(now)
        return True


@app.errorhandler(RequestEntityTooLarge)
def request_too_large(_error):
    return _error_response(
        "Request body must not exceed 16 KB.",
        "request_too_large",
        413,
    )


def _error_response(message: str, code: str, status: int):
    return jsonify({"error": message, "code": code}), status


def _error(message: str, code: str, status: int, details: dict | None = None):
    payload = {"error": message, "code": code}
    if details:
        payload["details"] = details
    return jsonify(payload), status


if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=5000,
        debug=os.environ.get("FLASK_DEBUG") == "1",
    )
