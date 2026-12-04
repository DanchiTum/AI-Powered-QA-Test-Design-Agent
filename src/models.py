"""Small model/profile and agent diagnostic data contracts."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class ModelProfile:
    name: str
    model: str
    endpoint: str
    model_id: str = ""
    provider: str = "local"
    enabled: bool = True


LOCAL_PROFILE = ModelProfile(
    name="local-qwen",
    model="qwen3:4b-instruct",
    endpoint="http://127.0.0.1:11434",
    model_id="0edcdef34593",
)

EXPERIMENTAL_THINKING_PROFILE = ModelProfile(
    name="local-qwen-thinking-experimental",
    model="qwen3:4b",
    endpoint="http://127.0.0.1:11434",
    model_id="359d7dd4bcda",
)

DISABLED_CLOUD_PROFILE = ModelProfile(
    name="cloud-disabled",
    model="",
    endpoint="",
    provider="cloud",
    enabled=False,
)

MODEL_REGISTRY = {
    LOCAL_PROFILE.name: LOCAL_PROFILE,
    EXPERIMENTAL_THINKING_PROFILE.name: EXPERIMENTAL_THINKING_PROFILE,
    DISABLED_CLOUD_PROFILE.name: DISABLED_CLOUD_PROFILE,
}


@dataclass(frozen=True)
class AgentLimits:
    max_steps: int = 4
    total_token_budget: int = 4096
    timeout_seconds: float = 120.0
    per_call_output_tokens: int = 512


@dataclass
class AgentDiagnostics:
    steps: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    stop_reason: str = "not_started"
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    calls: list[dict[str, Any]] = field(default_factory=list)

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens
