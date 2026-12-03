"""Provider-agnostic LLM interface."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass
class LLMRequest:
    purpose: str                    # task / schema key
    system: str
    user: str
    call_key: str                   # deterministic key → response cache & replay
    prompt_version: str
    structured: dict[str, Any] = field(default_factory=dict)   # facts for the mock agent only; never sent
    run_id: str | None = None
    experiment_id: str | None = None
    benchmark_run_id: str | None = None
    agent_id: str | None = None
    dyad_id: str | None = None
    day: int | None = None
    window: int | None = None
    max_output_tokens: int | None = None


@dataclass
class ProviderResponse:
    text: str
    raw: dict[str, Any]
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    model_served: str | None = None
    stop_reason: str | None = None
    tokens_estimated: bool = False


@dataclass
class LLMResult:
    success: bool
    parsed: dict[str, Any] | None
    call_id: str | None
    model_served: str | None = None
    error_category: str | None = None
    error_message: str | None = None
    cost_usd: float = 0.0
    cache_hit: bool = False


class ProviderError(Exception):
    category = "provider_error"
    retryable = False


class RateLimited(ProviderError):
    category = "rate_limit"
    retryable = True

    def __init__(self, msg: str, retry_after: float | None = None):
        super().__init__(msg)
        self.retry_after = retry_after


class TransientError(ProviderError):
    category = "transient"
    retryable = True


class FatalError(ProviderError):
    category = "fatal"


class UsageLimitReached(ProviderError):
    category = "subscription_usage_limit"


class RefusalError(ProviderError):
    category = "refusal"


class MaxTokensError(ProviderError):
    category = "max_tokens"


class ReplayMissing(ProviderError):
    category = "replay_missing"


class BudgetExceeded(Exception):
    """Raised before a call when the call would exceed a budget ceiling."""


class CircuitOpen(Exception):
    """Raised when the provider circuit breaker is open."""


class LLMProvider(Protocol):
    name: str

    def generate(self, req: LLMRequest, schema: dict[str, Any], settings: Any) -> ProviderResponse: ...
