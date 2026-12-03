"""LLM gateway: every model call in DYAD goes through here.

Responsibilities: response cache (resume/replay), budget protection, circuit breaker, retry
with exponential backoff + jitter, rate-limit handling, schema validation with a single
repair attempt, per-attempt logging (llm_calls), cost accounting, dead-letter records.
Invalid outputs are never converted into valid data: the caller receives success=False.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import random
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from pydantic import ValidationError
from sqlalchemy import func, select

from dyad.config import BudgetSection, LLMSection
from dyad.db.base import new_id, session_scope, utcnow
from dyad.db.models import FailedCall, LLMCall
from dyad.providers.base import (BudgetExceeded, CircuitOpen, FatalError, LLMProvider, LLMRequest, LLMResult, ProviderError,
                                 ProviderResponse, RateLimited, UsageLimitReached)
from dyad.providers.pricing import compute_cost, get_price
from dyad.settings import get_settings
from dyad.simulation.schemas import SCHEMAS, provider_json_schema

log = logging.getLogger("dyad.gateway")
_LEDGER_LOCK = threading.Lock()
_CALL_COLS = [c.name for c in LLMCall.__table__.columns]
_FAIL_COLS = [c.name for c in FailedCall.__table__.columns]


def ledger_dir() -> Path:
    d = get_settings().data_dir / "llm_ledger"
    d.mkdir(parents=True, exist_ok=True)
    return d


def ledger_append(row: LLMCall, failed: FailedCall | None) -> None:
    """Durable append-only journal of every LLM call (fsync), independent of DB transactions.
    Guarantees that spend and paid-for responses survive a crash/rollback of a simulation window."""
    key = row.run_id or row.benchmark_run_id or "misc"
    rec = {"call": {c: getattr(row, c) for c in _CALL_COLS},
           "failed": ({c: getattr(failed, c) for c in _FAIL_COLS} if failed is not None else None)}
    line = json.dumps(rec, default=str)
    with _LEDGER_LOCK:
        with open(ledger_dir() / f"{key}.jsonl", "a", encoding="utf-8") as f:
            f.write(line + "\n")
            f.flush()
            os.fsync(f.fileno())


def recover_ledger(key: str) -> int:
    """Re-insert ledger records missing from the DB (rolled back with an interrupted window)."""
    path = ledger_dir() / f"{key}.jsonl"
    if not path.exists():
        return 0
    from datetime import datetime

    n = 0
    with session_scope() as s:
        existing = set(s.scalars(select(LLMCall.id).where((LLMCall.run_id == key) | (LLMCall.benchmark_run_id == key))))
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            rec = json.loads(line)
            c = rec["call"]
            if c["id"] in existing:
                continue
            c["created_at"] = datetime.fromisoformat(c["created_at"]) if c.get("created_at") else utcnow()
            s.add(LLMCall(**c))
            if rec.get("failed"):
                f = rec["failed"]
                f["created_at"] = datetime.fromisoformat(f["created_at"]) if f.get("created_at") else utcnow()
                s.add(FailedCall(**f))
            existing.add(c["id"])
            n += 1
    if n:
        BudgetTracker.reset()
    return n


# --------------------------------------------------------------------------------------------
class BudgetTracker:
    """Process-wide spend tracker (thread-safe), lazily initialized from llm_calls."""

    _lock = threading.Lock()
    _exp: dict[str, float] = {}
    _run: dict[str, float] = {}
    _run_day: dict[tuple[str, int], float] = {}
    _global: float | None = None

    @classmethod
    def reset(cls) -> None:
        with cls._lock:
            cls._exp.clear()
            cls._run.clear()
            cls._run_day.clear()
            cls._global = None

    @classmethod
    def _load(cls, column, value) -> float:
        with session_scope() as s:
            return float(s.scalar(select(func.coalesce(func.sum(LLMCall.cost_usd), 0.0)).where(column == value)) or 0.0)

    @classmethod
    def spent(cls, experiment_id: str | None, run_id: str | None, day: int | None) -> dict[str, float]:
        with cls._lock:
            if cls._global is None:
                with session_scope() as s:
                    cls._global = float(s.scalar(select(func.coalesce(func.sum(LLMCall.cost_usd), 0.0))) or 0.0)
            if experiment_id and experiment_id not in cls._exp:
                cls._exp[experiment_id] = cls._load(LLMCall.experiment_id, experiment_id)
            if run_id and run_id not in cls._run:
                cls._run[run_id] = cls._load(LLMCall.run_id, run_id)
            out = {"global": cls._global,
                   "experiment": cls._exp.get(experiment_id, 0.0) if experiment_id else 0.0,
                   "run": cls._run.get(run_id, 0.0) if run_id else 0.0}
            if run_id is not None and day is not None:
                out["run_day"] = cls._run_day.get((run_id, day), 0.0)
            return out

    @classmethod
    def add(cls, experiment_id: str | None, run_id: str | None, day: int | None, cost: float) -> None:
        if cost <= 0:
            return
        with cls._lock:
            cls._global = (cls._global or 0.0) + cost
            if experiment_id:
                cls._exp[experiment_id] = cls._exp.get(experiment_id, 0.0) + cost
            if run_id:
                cls._run[run_id] = cls._run.get(run_id, 0.0) + cost
                if day is not None:
                    cls._run_day[(run_id, day)] = cls._run_day.get((run_id, day), 0.0) + cost


@dataclass
class CircuitBreaker:
    threshold: int
    cooldown_s: float
    failures: int = 0
    opened_at: float | None = None
    clock: Callable[[], float] = time.monotonic

    def check(self) -> None:
        if self.opened_at is not None:
            if self.clock() - self.opened_at < self.cooldown_s:
                raise CircuitOpen(f"circuit open after {self.failures} consecutive failures")
            self.opened_at = None  # half-open: allow a trial call

    def record(self, ok: bool) -> None:
        if ok:
            self.failures = 0
            self.opened_at = None
        else:
            self.failures += 1
            if self.failures >= self.threshold:
                self.opened_at = self.clock()


# --------------------------------------------------------------------------------------------
@dataclass
class Gateway:
    provider: LLMProvider
    settings: LLMSection
    budget: BudgetSection | None = None
    experiment_id: str | None = None
    run_budget_override: float | None = None
    sleeper: Callable[[float], None] = time.sleep
    use_cache: bool = True
    warnings: list[str] = field(default_factory=list)
    session: Any = None          # when set (inside a simulation window), calls are logged in that transaction
    _breaker: CircuitBreaker | None = None

    def __post_init__(self) -> None:
        self._breaker = CircuitBreaker(self.settings.circuit_breaker_threshold, self.settings.circuit_breaker_cooldown_s)
        if self.provider.name not in ("mock", "replay") and get_price(self.provider.name, self.settings.model) is None:
            raise ValueError(f"No price configured for {self.provider.name}/{self.settings.model}; "
                             "add it to backend/dyad/providers/models.yaml before running (budget protection).")

    # ---- helpers ---------------------------------------------------------------------------
    @staticmethod
    def _hash(text: str) -> str:
        return hashlib.sha256(text.encode()).hexdigest()

    def _request_record(self, req: LLMRequest, attempt_user: str) -> dict[str, Any]:
        return {
            "purpose": req.purpose, "model": self.settings.model, "provider": self.provider.name,
            "effort": self.settings.effort, "temperature": self.settings.temperature, "top_p": self.settings.top_p,
            "max_output_tokens": (None if self.provider.name == "codex" else
                                  req.max_output_tokens or self.settings.max_output_tokens),
            "system": req.system, "user": attempt_user,
            "system_hash": self._hash(req.system), "user_hash": self._hash(req.user),
        }

    def _cost(self, r: ProviderResponse) -> float:
        if self.provider.name in ("mock", "replay"):
            return 0.0
        return compute_cost(self.provider.name, self.settings.model, r.input_tokens, r.output_tokens,
                            r.cache_read_tokens, r.cache_write_tokens)

    def _estimate(self, req: LLMRequest) -> float:
        if self.provider.name in ("mock", "replay"):
            return 0.0
        p = get_price(self.provider.name, self.settings.model) or {"input": 0, "output": 0}
        in_tok = (len(req.system) + len(req.user)) / 3.5
        out_tok = (req.max_output_tokens or self.settings.max_output_tokens) * 0.5
        return (in_tok * p["input"] + out_tok * p["output"]) / 1e6

    def _check_budget(self, req: LLMRequest) -> None:
        est = self._estimate(req)
        if est <= 0:
            return
        spent = BudgetTracker.spent(self.experiment_id, req.run_id, req.day)
        limits: list[tuple[str, float, float]] = [("global", get_settings().global_budget_usd, spent["global"])]
        if self.budget is not None:
            limits.append(("experiment", self.budget.max_total_usd, spent["experiment"]))
            run_limit = self.run_budget_override or self.budget.per_run_usd
            if run_limit is not None and req.run_id:
                limits.append(("run", run_limit, spent["run"]))
            if self.budget.per_sim_day_usd is not None and "run_day" in spent:
                limits.append(("sim_day", self.budget.per_sim_day_usd, spent["run_day"]))
        for name, limit, used in limits:
            if used + est > limit:
                if self.budget is None or self.budget.pause_at_limit:
                    raise BudgetExceeded(f"{name} budget ${limit:.2f} would be exceeded (spent ${used:.4f}, "
                                         f"next call est. ${est:.4f})")
            thr = self.budget.warning_threshold if self.budget else 0.8
            if used >= thr * limit:
                msg = f"{name} budget at {used / limit:.0%} of ${limit:.2f}"
                if msg not in self.warnings:
                    self.warnings.append(msg)

    def _lookup_cache(self, req: LLMRequest) -> LLMCall | None:
        if not self.use_cache or (req.run_id is None and req.benchmark_run_id is None):
            return None
        q = select(LLMCall).where(LLMCall.call_key == req.call_key, LLMCall.success.is_(True))
        q = q.where(LLMCall.run_id == req.run_id) if req.run_id else q.where(
            LLMCall.benchmark_run_id == req.benchmark_run_id)
        q = q.order_by(LLMCall.created_at.desc())

        def check(row: LLMCall | None) -> bool:
            return bool(row and row.request.get("user_hash") == self._hash(req.user)
                        and row.request.get("system_hash") == self._hash(req.system))

        if self.session is not None:
            row = self.session.scalars(q).first()
            return row if check(row) else None
        with session_scope() as s:
            row = s.scalars(q).first()
            if check(row):
                s.expunge(row)
                return row
        return None

    def _log(self, req: LLMRequest, attempt_user: str, resp: ProviderResponse | None, parsed: dict | None,
             ok: bool, latency_ms: float, retry: int, err: ProviderError | Exception | None,
             cost: float) -> str:
        row = LLMCall(
            id=new_id(), run_id=req.run_id, experiment_id=self.experiment_id, benchmark_run_id=req.benchmark_run_id,
            agent_id=req.agent_id, dyad_id=req.dyad_id, purpose=req.purpose, call_key=req.call_key,
            provider=self.provider.name, model_requested=self.settings.model,
            model_served=resp.model_served if resp else None, prompt_version=req.prompt_version,
            request=self._request_record(req, attempt_user),
            response=({**(resp.raw or {}), "_text": resp.text, "_tokens_estimated": resp.tokens_estimated}
                      if resp else None),
            parsed=parsed, input_tokens=resp.input_tokens if resp else 0,
            output_tokens=resp.output_tokens if resp else 0,
            cache_read_tokens=resp.cache_read_tokens if resp else 0,
            cache_write_tokens=resp.cache_write_tokens if resp else 0,
            cost_usd=cost, latency_ms=latency_ms, retry_count=retry, success=ok,
            stop_reason=resp.stop_reason if resp else None,
            error_category=(getattr(err, "category", type(err).__name__) if err else None),
            error_message=(str(err)[:2000] if err else None), sim_day=req.day, sim_window=req.window,
            created_at=utcnow(),
        )
        failed = None
        if not ok and err is not None and not (isinstance(err, ProviderError) and err.retryable):
            failed = FailedCall(id=new_id(), llm_call_id=row.id, run_id=req.run_id, purpose=req.purpose,
                                error_category=getattr(err, "category", type(err).__name__),
                                error_message=str(err)[:2000], created_at=utcnow())
        ledger_append(row, failed)
        if self.session is not None:
            self.session.add(row)
            if failed is not None:
                self.session.add(failed)
            self.session.flush()
        else:
            with session_scope() as s:
                s.add(row)
                if failed is not None:
                    s.add(failed)
        return row.id

    # ---- main entry ------------------------------------------------------------------------
    def call(self, req: LLMRequest) -> LLMResult:
        model_cls = SCHEMAS[req.purpose]
        cached = self._lookup_cache(req)
        if cached is not None:
            return LLMResult(True, cached.parsed, cached.id, cached.model_served, cost_usd=0.0, cache_hit=True)

        schema = provider_json_schema(model_cls)
        user = req.user
        repair_used = False
        attempt = 0
        last_err: Exception | None = None
        call_id: str | None = None
        while attempt <= self.settings.max_retries:
            self._check_budget(req)
            assert self._breaker is not None
            self._breaker.check()
            attempt_req = LLMRequest(**{**req.__dict__, "user": user})
            t0 = time.perf_counter()
            resp: ProviderResponse | None = None
            try:
                resp = self.provider.generate(attempt_req, schema, self.settings)
            except ProviderError as e:
                latency = (time.perf_counter() - t0) * 1000
                partial = getattr(e, "response", None)
                cost = self._cost(partial) if partial is not None else 0.0
                BudgetTracker.add(self.experiment_id, req.run_id, req.day, cost)
                call_id = self._log(req, user, partial, None, False, latency, attempt, e, cost)
                if isinstance(e, UsageLimitReached) or (self.provider.name == "codex" and
                        (isinstance(e, FatalError) or (e.retryable and attempt == self.settings.max_retries))):
                    # Roll the active window back to its checkpoint. Exhausting an account
                    # allowance is an interruption, not an observed missing social decision.
                    raise CircuitOpen(str(e)) from e
                self._breaker.record(False)
                last_err = e
                if not e.retryable:
                    return LLMResult(False, None, call_id, error_category=e.category, error_message=str(e))
                delay = (e.retry_after if isinstance(e, RateLimited) and e.retry_after else
                         min(60.0, (2 ** attempt) + random.uniform(0, 1)))
                self.sleeper(delay)
                attempt += 1
                continue
            latency = (time.perf_counter() - t0) * 1000
            cost = self._cost(resp)
            BudgetTracker.add(self.experiment_id, req.run_id, req.day, cost)
            try:
                data = json.loads(resp.text)
                parsed = model_cls.model_validate(data).model_dump(mode="json")
            except (json.JSONDecodeError, ValidationError, TypeError) as ve:
                call_id = self._log(req, user, resp, None, False, latency, attempt, ve, cost)
                self._breaker.record(True)  # provider is healthy; output is the problem
                last_err = ve
                if repair_used:
                    return LLMResult(False, None, call_id, resp.model_served, "invalid_output", str(ve)[:500])
                repair_used = True
                user = (req.user + "\n\nYour previous answer did not match the required JSON schema "
                        f"({str(ve)[:300]}). Answer again with valid JSON only.")
                attempt += 1
                continue
            call_id = self._log(req, user, resp, parsed, True, latency, attempt, None, cost)
            self._breaker.record(True)
            return LLMResult(True, parsed, call_id, resp.model_served, cost_usd=cost)
        return LLMResult(False, None, call_id, error_category=getattr(last_err, "category", "retries_exhausted"),
                         error_message=str(last_err)[:500] if last_err else "retries exhausted")


def make_provider(llm: LLMSection, *, replay_source: tuple[str, str, str] | None = None, seed: int = 0):
    if llm.provider == "mock":
        from dyad.providers.mock import MockProvider

        return MockProvider(seed=seed)
    if llm.provider == "anthropic":
        from dyad.providers.anthropic_provider import AnthropicProvider

        return AnthropicProvider(timeout_s=llm.timeout_s)
    if llm.provider == "openai":
        from dyad.providers.openai_provider import OpenAIProvider

        return OpenAIProvider(timeout_s=llm.timeout_s)
    if llm.provider == "codex":
        from dyad.providers.codex_provider import CodexProvider

        return CodexProvider()
    if llm.provider == "replay":
        from dyad.providers.replay import ReplayProvider

        if replay_source is None:
            raise ValueError("replay provider requires a source run")
        return ReplayProvider(*replay_source)
    raise ValueError(f"unknown provider {llm.provider}")
