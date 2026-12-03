"""Gateway reliability (retry, rate limit, invalid output, circuit breaker, budget, cache, ledger) and adapters."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import func, select

from dyad.config import BudgetSection, LLMSection
from dyad.db.base import session_scope
from dyad.db.models import FailedCall, LLMCall
from dyad.providers.anthropic_provider import AnthropicProvider
from dyad.providers.base import (BudgetExceeded, CircuitOpen, FatalError, LLMRequest, ProviderResponse, RateLimited,
                                 TransientError)
from dyad.providers.gateway import Gateway, recover_ledger
from dyad.providers.openai_provider import OpenAIProvider
from dyad.providers.codex_provider import CodexProvider

VALID = json.dumps({"post": "hello"})


def test_codex_turn_isolated_and_subscription_accounted(monkeypatch):
    from dyad.simulation.schemas import SCHEMAS, provider_json_schema

    monkeypatch.setenv("CODEX_APP_RUNTIME_CLI_PATH", "/test/codex")
    monkeypatch.setenv("CODEX_API_KEY", "unused")
    monkeypatch.setenv("OPENAI_API_KEY", "unused")
    schema = provider_json_schema(SCHEMAS["turn"])
    assert "title" in schema["$defs"]["InvitationProposal"]["required"]
    req = LLMRequest("turn", "persona instructions", "current context", "k", "v",
                     structured={"private_mock_hint": "never pass to CLI"})
    dirs = []

    def run(args, **kwargs):
        assert "CODEX_API_KEY" not in kwargs["env"] and "OPENAI_API_KEY" not in kwargs["env"]
        if args[1:] == ["login", "status"]:
            return SimpleNamespace(returncode=0, stdout="", stderr="Logged in using ChatGPT")
        assert args[args.index("--model") + 1] == "gpt-5.6-luna"
        assert "--ephemeral" in args and "--ignore-user-config" in args and "forced_login_method=chatgpt" in args
        assert kwargs["input"] == req.user
        assert not list(Path(kwargs["cwd"]).iterdir())
        directory = Path(args[args.index("--output-schema") + 1]).parent
        dirs.append(directory)
        assert req.system in (directory / "instructions.txt").read_text()
        assert json.loads((directory / "schema.json").read_text()) == schema
        events = [{"type": "item.completed", "item": {"type": "error", "message": "startup diagnostic"}},
                  {"type": "item.completed", "item": {"type": "agent_message", "text": VALID}},
                  {"type": "turn.completed", "usage": {"input_tokens": 80, "cached_input_tokens": 30, "output_tokens": 10}}]
        return SimpleNamespace(returncode=0, stdout="\n".join(map(json.dumps, events)), stderr="")

    monkeypatch.setattr("dyad.providers.codex_provider.subprocess.run", run)
    provider = CodexProvider()
    llm = LLMSection(provider="codex", model="gpt-5.6-luna")
    for _ in range(2):
        response = provider.generate(req, schema, llm)
        assert response.text == VALID and response.model_served is None
        assert (response.input_tokens, response.cache_read_tokens, response.output_tokens) == (50, 30, 10)
        assert Gateway(provider, llm)._cost(response) == 0
    assert dirs[0] != dirs[1] and all(not d.exists() for d in dirs)


def test_codex_requires_chatgpt_login(monkeypatch):
    monkeypatch.setenv("CODEX_APP_RUNTIME_CLI_PATH", "/test/codex")
    status = SimpleNamespace(returncode=0, stdout="", stderr="Logged in using an API key")
    monkeypatch.setattr("dyad.providers.codex_provider.subprocess.run", lambda *a, **kw: status)
    with pytest.raises(FatalError, match="Sign in to Codex with ChatGPT"):
        CodexProvider()


class Scripted:
    name = "anthropic"

    def __init__(self, script):
        self.script = list(script)
        self.calls = 0

    def generate(self, req, schema, settings):
        self.calls += 1
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return ProviderResponse(text=item, raw={}, input_tokens=100, output_tokens=20, model_served="claude-haiku-5-5")


def _req(key="k1", run_id=None):
    return LLMRequest(purpose="forum_post", system="sys", user="usr", call_key=key, prompt_version="forum_post@1",
                      run_id=run_id, benchmark_run_id="bench-test" if run_id is None else None)


def _gw(script, **kw):
    llm = LLMSection(provider="anthropic", model="claude-haiku-5-5", max_retries=3, circuit_breaker_threshold=kw.pop("cb", 5))
    return Gateway(Scripted(script), llm, kw.pop("budget", BudgetSection(max_total_usd=100)), sleeper=lambda s: None, **kw)


def test_retry_transient_then_success():
    gw = _gw([TransientError("503"), RateLimited("429", retry_after=0.01), VALID])
    res = gw.call(_req("retry1"))
    assert res.success and res.parsed == {"post": "hello"} and gw.provider.calls == 3
    with session_scope() as s:
        rows = list(s.scalars(select(LLMCall).where(LLMCall.call_key == "retry1")))
    assert [r.success for r in rows].count(False) == 2 and all(r.cost_usd >= 0 for r in rows)


def test_fatal_error_not_retried_and_dead_lettered():
    gw = _gw([FatalError("400 bad request")])
    res = gw.call(_req("fatal1"))
    assert not res.success and res.error_category == "fatal" and gw.provider.calls == 1
    with session_scope() as s:
        assert s.scalar(select(func.count(FailedCall.id)).where(FailedCall.llm_call_id == res.call_id)) == 1


def test_invalid_output_one_repair_then_marked_missing():
    gw = _gw(["not json", json.dumps({"wrong": 1})])
    res = gw.call(_req("invalid1"))
    assert not res.success and res.error_category == "invalid_output" and res.parsed is None
    gw2 = _gw(["{bad", VALID])
    assert gw2.call(_req("invalid2")).success


def test_circuit_breaker_opens():
    gw = _gw([TransientError("x")] * 10, cb=2)
    gw.settings.max_retries = 1
    gw.call(_req("cb1"))
    with pytest.raises(CircuitOpen):
        gw.call(_req("cb2"))


def test_budget_exceeded_raises_before_call():
    gw = _gw([VALID], budget=BudgetSection(max_total_usd=0.0000001))
    with pytest.raises(BudgetExceeded):
        gw.call(_req("budget1"))
    assert gw.provider.calls == 0


def test_cache_hit_and_ledger_recovery():
    gw = _gw([VALID])
    r1 = gw.call(_req("cache1"))
    r2 = gw.call(_req("cache1"))
    assert r2.cache_hit and r2.parsed == r1.parsed and gw.provider.calls == 1
    with session_scope() as s:
        s.query(LLMCall).filter(LLMCall.call_key == "cache1").delete()
    assert recover_ledger("bench-test") >= 1
    with session_scope() as s:
        assert s.scalar(select(func.count(LLMCall.id)).where(LLMCall.call_key == "cache1")) == 1


def test_unknown_model_price_blocks_gateway():
    with pytest.raises(ValueError):
        Gateway(Scripted([]), LLMSection(provider="anthropic", model="not-a-model"), BudgetSection())


def test_anthropic_request_shape_and_parsing():
    captured = {}

    class Msgs:
        def create(self, **kw):
            captured.update(kw)
            return SimpleNamespace(content=[SimpleNamespace(type="text", text=VALID)], stop_reason="end_turn",
                                   model="claude-haiku-5-5", usage=SimpleNamespace(input_tokens=10, output_tokens=5,
                                   cache_read_input_tokens=3, cache_creation_input_tokens=0), to_dict=lambda: {"ok": 1})

    prov = AnthropicProvider(client=SimpleNamespace(messages=Msgs()))
    llm = LLMSection(provider="anthropic", model="claude-haiku-5-5", effort="low")
    out = prov.generate(_req(), {"type": "object"}, llm)
    assert out.text == VALID and out.cache_read_tokens == 3
    assert "temperature" not in captured and captured["output_config"]["effort"] == "low"
    assert captured["output_config"]["format"]["type"] == "json_schema"
    assert captured["system"][0]["cache_control"] == {"type": "ephemeral"}


def test_anthropic_refusal_is_not_fabricated():
    from dyad.providers.base import RefusalError

    class Msgs:
        def create(self, **kw):
            return SimpleNamespace(content=[], stop_reason="refusal", model="m",
                                   usage=SimpleNamespace(input_tokens=1, output_tokens=0), to_dict=lambda: {})

    with pytest.raises(RefusalError):
        AnthropicProvider(client=SimpleNamespace(messages=Msgs())).generate(_req(), {}, LLMSection(provider="anthropic", model="m"))


def test_openai_adapter_with_fake_client():
    class Comp:
        def create(self, **kw):
            assert kw["response_format"]["json_schema"]["strict"] is True
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=VALID, refusal=None),
                                                            finish_reason="stop")],
                                   usage=SimpleNamespace(prompt_tokens=50, completion_tokens=5,
                                                         prompt_tokens_details=SimpleNamespace(cached_tokens=10)),
                                   model="gpt-x", model_dump=lambda: {})

    prov = OpenAIProvider(client=SimpleNamespace(chat=SimpleNamespace(completions=Comp())))
    out = prov.generate(_req(), {"type": "object"}, LLMSection(provider="openai", model="gpt-x", temperature=0.7))
    assert out.text == VALID and out.input_tokens == 40 and out.cache_read_tokens == 10
