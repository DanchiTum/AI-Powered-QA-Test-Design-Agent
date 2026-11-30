"""Provider cost helpers; unavailable metrics remain null."""

from __future__ import annotations

from typing import Any


def calculate_model_cost(
    input_tokens: int | None,
    output_tokens: int | None,
    *,
    input_usd_per_million: float | None = None,
    output_usd_per_million: float | None = None,
) -> float | None:
    if (
        input_tokens is None
        or output_tokens is None
        or input_usd_per_million is None
        or output_usd_per_million is None
    ):
        return None
    return round(
        input_tokens * input_usd_per_million / 1_000_000
        + output_tokens * output_usd_per_million / 1_000_000,
        8,
    )


def cost_record(metrics: dict[str, Any]) -> dict[str, Any]:
    return {
        "input_tokens": metrics.get("input_tokens"),
        "output_tokens": metrics.get("output_tokens"),
        "cached_tokens": metrics.get("cached_tokens"),
        "uncached_tokens": metrics.get("uncached_tokens"),
        "api_cost_usd": metrics.get("api_cost_usd"),
    }
