"""Anthropic Claude provider (official `anthropic` SDK, structured outputs via output_config.format).

Notes for current Claude models (Opus 5.5 / Sonnet 5.5 / Haiku 5.5 / Fable):
* temperature / top_p / top_k are rejected (HTTP 400) → not sent; `effort` is the only
  generation-depth control. Adaptive thinking is on by default and billed as output tokens.
* Forced tool_choice is rejected → JSON is obtained with structured outputs instead.
* Server-side refusal fallback would silently switch models → disabled unless
  `llm.allow_refusal_fallback: true`; the served model is always recorded.
* SDK retries are disabled (max_retries=0); the gateway owns retry/backoff/circuit-breaking
  so every attempt is logged.
"""
from __future__ import annotations

from typing import Any

from dyad.providers.base import (FatalError, LLMRequest, MaxTokensError, ProviderResponse, RateLimited,
                                 RefusalError, TransientError)


class AnthropicProvider:
    name = "anthropic"

    def __init__(self, client: Any | None = None, timeout_s: float = 90.0):
        if client is None:
            import anthropic

            client = anthropic.Anthropic(timeout=timeout_s, max_retries=0)
        self.client = client

    def build_kwargs(self, req: LLMRequest, schema: dict[str, Any], settings: Any) -> dict[str, Any]:
        system: Any = req.system
        if settings.prompt_caching:
            system = [{"type": "text", "text": req.system, "cache_control": {"type": "ephemeral"}}]
        output_config: dict[str, Any] = {"format": {"type": "json_schema", "schema": schema}}
        if settings.effort:
            output_config["effort"] = settings.effort
        kwargs: dict[str, Any] = {
            "model": settings.model,
            "max_tokens": req.max_output_tokens or settings.max_output_tokens,
            "system": system,
            "messages": [{"role": "user", "content": req.user}],
            "output_config": output_config,
        }
        return kwargs

    def generate(self, req: LLMRequest, schema: dict[str, Any], settings: Any) -> ProviderResponse:
        import anthropic

        kwargs = self.build_kwargs(req, schema, settings)
        try:
            if settings.allow_refusal_fallback:
                resp = self.client.beta.messages.create(betas=["server-side-fallback-2026-07-01"],
                                                        fallbacks="default", **kwargs)
            else:
                resp = self.client.messages.create(**kwargs)
        except anthropic.RateLimitError as e:
            ra = None
            try:
                ra = float(e.response.headers.get("retry-after", "0")) or None
            except Exception:  # pragma: no cover
                pass
            raise RateLimited(str(e), retry_after=ra) from e
        except (anthropic.APITimeoutError, anthropic.APIConnectionError) as e:
            raise TransientError(str(e)) from e
        except anthropic.APIStatusError as e:
            if e.status_code >= 500 or e.status_code in (408, 409, 529):
                raise TransientError(f"{e.status_code}: {e}") from e
            raise FatalError(f"{e.status_code}: {e}") from e

        raw = resp.to_dict() if hasattr(resp, "to_dict") else dict(resp)
        stop = getattr(resp, "stop_reason", None)
        usage = getattr(resp, "usage", None)
        common = dict(
            raw=raw,
            input_tokens=int(getattr(usage, "input_tokens", 0) or 0),
            output_tokens=int(getattr(usage, "output_tokens", 0) or 0),
            cache_read_tokens=int(getattr(usage, "cache_read_input_tokens", 0) or 0),
            cache_write_tokens=int(getattr(usage, "cache_creation_input_tokens", 0) or 0),
            model_served=getattr(resp, "model", settings.model),
            stop_reason=stop,
        )
        if stop == "refusal":
            err = RefusalError("model refused the request")
            err.response = ProviderResponse(text="", **common)  # type: ignore[attr-defined]
            raise err
        if stop == "max_tokens":
            err2 = MaxTokensError("output truncated at max_tokens")
            err2.response = ProviderResponse(text="", **common)  # type: ignore[attr-defined]
            raise err2
        text = next((b.text for b in resp.content if getattr(b, "type", None) == "text"), "")
        return ProviderResponse(text=text, **common)
