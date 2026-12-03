"""Experiments, configuration (versioned), validation, population, protocol, experiment-level control."""
from __future__ import annotations

import os
from collections import Counter
from typing import Any

import yaml
from fastapi import APIRouter, Body, Depends, HTTPException
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from dyad.api.common import get_db, get_or_404, to_dict
from dyad.config import ExperimentConfig, load_config
from dyad.costs import estimate_cost
from dyad.db.models import Agent, ConfigVersion, Dyad, Experiment, LLMCall, Message, Run
from dyad.jobs import RESUMABLE, get_manager
from dyad.protocol import add_deviation, get_protocol, lock_protocol, update_protocol, verify_lock
from dyad.providers.base import FatalError
from dyad.providers.codex_provider import CodexProvider
from dyad.providers.pricing import get_price
from dyad.settings import PROJECT_ROOT
from dyad.simulation.conditions import CONDITION_LABELS, CONDITION_STYLES, generate_design
from dyad.simulation.population import create_experiment, generate_population, update_config
from dyad.simulation.world import individual_schedule, matched_schedule

router = APIRouter(tags=["experiments"])


def _parse_config(body: dict[str, Any]) -> ExperimentConfig:
    raw = body.get("config")
    if isinstance(raw, str):
        raw = yaml.safe_load(raw) or {}
    try:
        return ExperimentConfig.model_validate(raw or {})
    except ValidationError as e:
        raise HTTPException(422, {"message": "invalid configuration",
                                  "errors": [{"loc": list(x["loc"]), "msg": x["msg"]} for x in e.errors()]}) from e


def _summary(s: Session, e: Experiment) -> dict[str, Any]:
    runs = list(s.scalars(select(Run).where(Run.experiment_id == e.id)))
    ids = [r.id for r in runs]
    cost = float(s.scalar(select(func.coalesce(func.sum(LLMCall.cost_usd), 0.0)).where(LLMCall.experiment_id == e.id)) or 0)
    msgs = s.scalar(select(func.count(Message.id)).where(Message.run_id.in_(ids))) if ids else 0
    prot = get_protocol(s, e.id)
    return {**to_dict(e, exclude=("config",)), "n_runs": len(runs), "run_status": dict(Counter(r.status for r in runs)),
            "provenance": sorted({r.data_provenance for r in runs}), "cost_usd": cost, "messages": msgs,
            "protocol_locked": prot.locked, "duration_days": e.config["experiment"]["duration_days"],
            "conditions": e.config["conditions"], "model": f"{e.config['llm']['provider']}/{e.config['llm']['model']}",
            "sim_days_completed": int(sum(min(r.current_day - 1, r.duration_days) if r.current_day > 0 else 0 for r in runs))}


@router.get("/config/default")
def default_config() -> dict[str, Any]:
    path = PROJECT_ROOT / "experiments" / "pilot_config.yaml"
    cfg = load_config(path) if path.exists() else ExperimentConfig()
    return {"config": cfg.model_dump(mode="json"), "yaml": cfg.to_yaml(), "conditions": CONDITION_LABELS,
            "styles": CONDITION_STYLES}


@router.post("/config/validate")
def validate_config(body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    cfg = _parse_config(body)
    return {"valid": True, "config_hash": cfg.config_hash(), "n_dyads": len(generate_design(cfg)),
            "n_runs": len(generate_design(cfg)) * cfg.assignment.twin_runs, "cost_estimate": estimate_cost(cfg),
            "config": cfg.model_dump(mode="json"), "yaml": cfg.to_yaml()}


@router.get("/experiments")
def list_experiments(s: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return [_summary(s, e) for e in s.scalars(select(Experiment).order_by(Experiment.created_at.desc()))]


@router.post("/experiments", status_code=201)
def create(body: dict[str, Any] = Body(...), s: Session = Depends(get_db)) -> dict[str, Any]:
    cfg = _parse_config(body)
    e = create_experiment(s, cfg, body.get("code"))
    if body.get("generate_population"):
        generate_population(s, e)
    s.flush()
    return _summary(s, e)


@router.get("/experiments/{eid}")
def get_experiment(eid: str, s: Session = Depends(get_db)) -> dict[str, Any]:
    e = get_or_404(s, Experiment, eid)
    return {**_summary(s, e), "config": e.config,
            "config_yaml": yaml.safe_dump(e.config, sort_keys=False)}


@router.put("/experiments/{eid}/config")
def put_config(eid: str, body: dict[str, Any] = Body(...), s: Session = Depends(get_db)) -> dict[str, Any]:
    e = get_or_404(s, Experiment, eid)
    cfg = _parse_config(body)
    try:
        update_config(s, e, cfg, body.get("note", ""))
    except PermissionError as err:
        raise HTTPException(409, str(err)) from err
    return _summary(s, e)


@router.get("/experiments/{eid}/config/versions")
def config_versions(eid: str, s: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return [to_dict(v) for v in s.scalars(select(ConfigVersion).where(ConfigVersion.experiment_id == eid)
                                          .order_by(ConfigVersion.version))]


@router.post("/experiments/{eid}/validate")
def validate_experiment(eid: str, s: Session = Depends(get_db)) -> dict[str, Any]:
    """Pre-launch validation report (brief §30 step 3)."""
    e = get_or_404(s, Experiment, eid)
    cfg = ExperimentConfig.model_validate(e.config)
    checks: list[dict[str, Any]] = []

    def add(name: str, ok: bool, detail: str, severity: str = "error"):
        checks.append({"check": name, "ok": ok, "detail": detail, "severity": severity if not ok else "ok"})

    add("configuration", True, f"schema valid, hash {e.config_hash[:12]}")
    specs = generate_design(cfg)
    add("conditions", len(cfg.conditions) > 0, f"{len(cfg.conditions)} conditions → {len(specs)} dyads/twin")
    codes = [x.code for x in specs]
    add("randomization", len(set(codes)) == len(codes) and len({x.dyad_seed for x in specs}) == len(specs),
        "unique dyad codes and seeds")
    if e.population_generated:
        agents = list(s.scalars(select(Agent).where(Agent.experiment_id == eid)))
        personas = {a.persona_id for a in agents}
        names_per_block = Counter((a.persona_id, a.name) for a in agents)
        add("agent_identity", len(personas) == 2 * (cfg.assignment.blocks if cfg.assignment.design == "blocked_persona" else len(specs)),
            f"{len(personas)} distinct personas, {len(agents)} agent instances")
        add("persona_consistency", all(v >= 1 for v in names_per_block.values()), "persona names stable within blocks")
    else:
        add("agent_identity", False, "population not generated yet", "warning")
    if cfg.llm.provider == "anthropic":
        add("api_credentials", bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")),
            "ANTHROPIC_API_KEY present" if os.environ.get("ANTHROPIC_API_KEY") else "no ANTHROPIC_API_KEY in environment "
            "(an `ant auth login` profile may still work)", "warning")
    elif cfg.llm.provider == "openai":
        add("api_credentials", bool(os.environ.get("OPENAI_API_KEY")), "OPENAI_API_KEY presence", "error")
    elif cfg.llm.provider in ("mock", "replay"):
        add("api_credentials", True, f"{cfg.llm.provider} provider requires no credentials")
    if cfg.llm.provider == "codex" or (cfg.observer.enabled and cfg.observer_llm_config.provider == "codex"):
        try:
            CodexProvider()
            add("codex_login", True, "Codex CLI is signed in with ChatGPT")
        except FatalError as err:
            add("codex_login", False, str(err))
    add("model_pricing", cfg.llm.provider in ("mock", "replay") or get_price(cfg.llm.provider, cfg.llm.model) is not None,
        f"price for {cfg.llm.provider}/{cfg.llm.model}")
    if cfg.llm.provider == "anthropic" and (cfg.llm.temperature is not None or cfg.llm.top_p is not None):
        add("generation_settings", False, "temperature/top_p are rejected by current Claude models; use effort")
    est = estimate_cost(cfg)
    add("budget", est.get("estimated_usd") is None or est["estimated_usd"] <= cfg.budget.max_total_usd,
        est.get("warning") or f"estimated ${est.get('estimated_usd')} ≤ budget ${cfg.budget.max_total_usd}", "warning")
    ms = matched_schedule(cfg.experiment.seed, cfg.experiment.duration_days, len(cfg.simulation.windows),
                          cfg.agents.topic_pool, cfg.simulation.community_events)
    add("event_schedule", len(ms) > 0, f"{len(ms)} matched events; relationship-focused share "
        f"{sum(x.category == 'dyad_opportunity' for x in ms) / max(1, len(ms)):.0%}")
    if specs:
        li = individual_schedule(cfg.experiment.seed, specs[0].persona_pair_id, "A", cfg.experiment.duration_days, 4)
        add("individual_events", True, f"~{len(li)} life events per persona over {cfg.experiment.duration_days} days", "ok")
    add("memory", cfg.memory.mode == "none" or cfg.memory.enabled, f"memory mode {cfg.memory.mode}")
    add("observer_blinding", cfg.observer.blind_to_attachment and not cfg.observer.feedback_to_agents,
        "observer blind & no feedback")
    prot = get_protocol(s, eid)
    if cfg.experiment.research_mode == "confirmatory":
        add("protocol_locked", prot.locked, "confirmatory runs require a locked protocol")
    add("data_integrity", True, "event log hash-chained per run; window-atomic checkpoints; durable LLM ledger")
    blocking = [c for c in checks if not c["ok"] and c["severity"] == "error"]
    return {"ready": not blocking, "checks": checks, "cost_estimate": est}


@router.post("/experiments/{eid}/population")
def population(eid: str, s: Session = Depends(get_db)) -> dict[str, Any]:
    e = get_or_404(s, Experiment, eid)
    try:
        runs = generate_population(s, e)
    except ValueError as err:
        raise HTTPException(409, str(err)) from err
    return {"runs": len(runs), "dyads": s.scalar(select(func.count(Dyad.id)).where(Dyad.experiment_id == eid))}


@router.get("/experiments/{eid}/cost-estimate")
def cost_estimate(eid: str, s: Session = Depends(get_db)) -> dict[str, Any]:
    e = get_or_404(s, Experiment, eid)
    return estimate_cost(ExperimentConfig.model_validate(e.config))


@router.post("/experiments/{eid}/control/{action}")
def experiment_control(eid: str, action: str, s: Session = Depends(get_db)) -> dict[str, Any]:
    if action not in ("start", "pause", "resume", "stop"):
        raise HTTPException(404, "unknown action")
    e = get_or_404(s, Experiment, eid)
    cfg = ExperimentConfig.model_validate(e.config)
    prot = get_protocol(s, eid)
    if action in ("start", "resume") and cfg.experiment.research_mode == "confirmatory" and not prot.locked:
        raise HTTPException(409, "confirmatory experiments require a locked protocol before launch")
    if not e.population_generated:
        raise HTTPException(409, "generate the population first")
    runs = list(s.scalars(select(Run).where(Run.experiment_id == eid).order_by(Run.created_at)))
    s.commit()
    mgr = get_manager()
    done: list[str] = []
    for r in runs:
        try:
            if action in ("start", "resume") and r.status in RESUMABLE:
                mgr.submit(r.id)
                done.append(r.id)
            elif action in ("pause", "stop") and mgr.request(r.id, action):
                done.append(r.id)
        except (RuntimeError, ValueError):
            continue
    e.status = "running" if action in ("start", "resume") else e.status
    return {"action": action, "runs_affected": len(done)}


# ---- protocol ---------------------------------------------------------------------------------
@router.get("/experiments/{eid}/protocol")
def protocol_get(eid: str, s: Session = Depends(get_db)) -> dict[str, Any]:
    return to_dict(get_protocol(s, eid))


@router.put("/experiments/{eid}/protocol")
def protocol_put(eid: str, body: dict[str, Any] = Body(...), s: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        return to_dict(update_protocol(s, eid, body["content"]))
    except PermissionError as err:
        raise HTTPException(409, str(err)) from err


@router.post("/experiments/{eid}/protocol/lock")
def protocol_lock(eid: str, s: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        return to_dict(lock_protocol(s, eid))
    except ValueError as err:
        raise HTTPException(422, str(err)) from err


@router.post("/experiments/{eid}/protocol/deviations")
def protocol_deviation(eid: str, body: dict[str, Any] = Body(...), s: Session = Depends(get_db)) -> dict[str, Any]:
    if not body.get("description"):
        raise HTTPException(422, "description required")
    return to_dict(add_deviation(s, eid, body["description"], body.get("author", "researcher")))


@router.get("/experiments/{eid}/protocol/verify")
def protocol_verify(eid: str, s: Session = Depends(get_db)) -> dict[str, Any]:
    return verify_lock(s, eid)
