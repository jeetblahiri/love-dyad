"""OpenAI provider adapter (optional dependency `openai`).

UNTESTED AGAINST THE LIVE API in this repository (no credentials available at build time);
covered by unit tests with a fake client only. Uses Chat Completions with a strict JSON-schema
response_format. temperature/top_p are passed only when configured.
"""
from __future__ import annotations

from typing import Any

from dyad.providers.base import (FatalError, LLMRequest, MaxTokensError, ProviderResponse, RateLimited,
                                 RefusalError, TransientError)


class OpenAIProvider:
    name = "openai"

    def __init__(self, client: Any | None = None, timeout_s: float = 90.0):
        if client is None:
            try:
                import openai
            except ImportError as e:  # pragma: no cover
                raise FatalError("Install the optional dependency: uv pip install -e '.[openai]'") from e
            client = openai.OpenAI(timeout=timeout_s, max_retries=0)
        self.client = client

    def generate(self, req: LLMRequest, schema: dict[str, Any], settings: Any) -> ProviderResponse:
        kwargs: dict[str, Any] = {
            "model": settings.model,
            "messages": [{"role": "system", "content": req.system}, {"role": "user", "content": req.user}],
            "response_format": {"type": "json_schema",
                                "json_schema": {"name": req.purpose, "schema": schema, "strict": True}},
            "max_completion_tokens": req.max_output_tokens or settings.max_output_tokens,
        }
        if settings.temperature is not None:
            kwargs["temperature"] = settings.temperature
        if settings.top_p is not None:
            kwargs["top_p"] = settings.top_p
        try:
            resp = self.client.chat.completions.create(**kwargs)
        except Exception as e:  # map by status code where available
            status = getattr(e, "status_code", None)
            name = type(e).__name__
            if status == 429 or "RateLimit" in name:
                raise RateLimited(str(e)) from e
            if status is None or status >= 500 or "Timeout" in name or "Connection" in name:
                raise TransientError(str(e)) from e
            raise FatalError(str(e)) from e
        choice = resp.choices[0]
        usage = getattr(resp, "usage", None)
        cached = 0
        details = getattr(usage, "prompt_tokens_details", None)
        if details is not None:
            cached = int(getattr(details, "cached_tokens", 0) or 0)
        prompt_tokens = int(getattr(usage, "prompt_tokens", 0) or 0)
        common = dict(raw=resp.model_dump() if hasattr(resp, "model_dump") else {},
                      input_tokens=max(0, prompt_tokens - cached),
                      output_tokens=int(getattr(usage, "completion_tokens", 0) or 0),
                      cache_read_tokens=cached, model_served=getattr(resp, "model", settings.model),
                      stop_reason=getattr(choice, "finish_reason", None))
        if getattr(choice.message, "refusal", None):
            raise RefusalError(str(choice.message.refusal))
        if common["stop_reason"] == "length":
            raise MaxTokensError("output truncated")
        return ProviderResponse(text=choice.message.content or "", **common)
