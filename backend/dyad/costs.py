"""Pre-launch cost estimation. Uses measured usage from completed runs with the same model when
available, otherwise documented heuristics (docs/cost_estimation.md)."""
from __future__ import annotations

from typing import Any

from sqlalchemy import func, select

from dyad.config import ExperimentConfig
from dyad.db.base import session_scope
from dyad.db.models import LLMCall, Run
from dyad.providers.pricing import get_price
from dyad.simulation.conditions import generate_design

# Heuristic per dyad-day (both agents + observer), from the architecture's call structure.
HEURISTIC = {"calls": 26, "input_tokens": 72_000, "output_tokens": 11_000}


def measured_per_dyad_day(provider: str, model: str) -> dict[str, float] | None:
    with session_scope() as s:
        rows = s.execute(select(Run.id, Run.duration_days).where(Run.model_provider == provider, Run.model_id == model,
                                                                 Run.status == "completed")).all()
        if not rows:
            return None
        ids = [r[0] for r in rows]
        days = sum(r[1] for r in rows)
        agg = s.execute(select(func.count(LLMCall.id), func.sum(LLMCall.input_tokens + LLMCall.cache_read_tokens + LLMCall.cache_write_tokens),
                               func.sum(LLMCall.output_tokens)).where(LLMCall.run_id.in_(ids))).one()
    return {"calls": agg[0] / days, "input_tokens": (agg[1] or 0) / days, "output_tokens": (agg[2] or 0) / days,
            "basis_runs": len(ids)}


def estimate_cost(cfg: ExperimentConfig) -> dict[str, Any]:
    n_dyads = len(generate_design(cfg))
    n_runs = n_dyads * cfg.assignment.twin_runs
    dyad_days = n_runs * cfg.experiment.duration_days
    per = measured_per_dyad_day(cfg.llm.provider, cfg.llm.model)
    basis = "measured" if per else "heuristic"
    per = per or dict(HEURISTIC)
    price = get_price(cfg.llm.provider, cfg.llm.model)
    out: dict[str, Any] = {"n_dyads": n_dyads, "n_runs": n_runs, "dyad_days": dyad_days, "basis": basis,
                           "per_dyad_day": per, "model": f"{cfg.llm.provider}/{cfg.llm.model}",
                           "budget_usd": cfg.budget.max_total_usd}
    if cfg.observer.enabled and "codex" in (cfg.llm.provider, cfg.observer_llm_config.provider):
        out["estimated_calls"] = int(dyad_days * per["calls"])
        if {cfg.llm.provider, cfg.observer_llm_config.provider} & {"anthropic", "openai"}:
            out.update(estimated_usd=None, warning="Mixed Codex and API models require separate usage estimates.")
            return out
    if cfg.llm.provider == "codex":
        out["billing"] = "ChatGPT Codex allowance. USD tracks metered API spending only."
    if price is None:
        out.update(estimated_usd=None, warning="no price configured for this model (providers/models.yaml)")
        return out
    usd = dyad_days * (per["input_tokens"] * price["input"] + per["output_tokens"] * price["output"]) / 1e6
    out["estimated_usd"] = round(usd, 2)
    out["estimated_calls"] = int(dyad_days * per["calls"])
    if usd > cfg.budget.max_total_usd:
        out["warning"] = (f"Estimated cost ${usd:.2f} exceeds the budget ceiling ${cfg.budget.max_total_usd:.2f}; "
                          "the run will auto-pause at the limit.")
    return out
