"""Dyads and agents (profiles, states, memory, decisions). Private data is labelled as such."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from dyad.api.common import Page, get_db, get_or_404, paginate, to_dict
from dyad.db.models import (Agent, AgentStateSnapshot, DecisionLog, Dyad, Event, Memory, MemoryRetrieval, Run,
                            StateUpdate)
from dyad.simulation.attachment import render_tendencies
from dyad.simulation.biography import biography_text
from dyad.simulation.conditions import CONDITION_LABELS
from dyad.simulation.personality import describe_personality

router = APIRouter(tags=["entities"])


@router.get("/dyads")
def dyads(experiment_id: str | None = None, condition: str | None = None, s: Session = Depends(get_db)):
    q = select(Dyad)
    if experiment_id:
        q = q.where(Dyad.experiment_id == experiment_id)
    if condition:
        q = q.where(Dyad.condition_code == condition)
    out = []
    for d in s.scalars(q.order_by(Dyad.block_index, Dyad.code)):
        agents = list(s.scalars(select(Agent).where(Agent.dyad_id == d.id).order_by(Agent.role)))
        runs = list(s.scalars(select(Run).where(Run.dyad_id == d.id).order_by(Run.twin_index)))
        out.append({**to_dict(d), "condition_label": CONDITION_LABELS.get(d.condition_code),
                    "agents": [{"id": a.id, "role": a.role, "name": a.name, "style": a.attachment_style} for a in agents],
                    "runs": [{"id": r.id, "status": r.status, "twin_index": r.twin_index, "provenance": r.data_provenance,
                              "mode": r.mode} for r in runs]})
    return out


@router.get("/dyads/{did}")
def dyad(did: str, s: Session = Depends(get_db)) -> dict[str, Any]:
    d = get_or_404(s, Dyad, did)
    agents = list(s.scalars(select(Agent).where(Agent.dyad_id == did).order_by(Agent.role)))
    runs = list(s.scalars(select(Run).where(Run.dyad_id == did).order_by(Run.twin_index)))
    return {**to_dict(d), "condition_label": CONDITION_LABELS.get(d.condition_code),
            "agents": [_agent_public(a) for a in agents],
            "runs": [to_dict(r, exclude=("manifest",)) for r in runs]}


def _agent_public(a: Agent) -> dict[str, Any]:
    return {"id": a.id, "role": a.role, "name": a.name, "age": a.age, "gender": a.gender, "persona_id": a.persona_id,
            "attachment_style": a.attachment_style, "attachment_latent": a.attachment_latent,
            "attachment_params": a.attachment_params, "personality": a.personality,
            "occupation": a.biography.get("occupation")}


@router.get("/agents/{aid}")
def agent(aid: str, s: Session = Depends(get_db)) -> dict[str, Any]:
    a = get_or_404(s, Agent, aid)
    from dyad.config import ExperimentConfig
    from dyad.db.models import Experiment

    exp = s.get(Experiment, a.experiment_id)
    cfg = ExperimentConfig.model_validate(exp.config)
    tendencies = (render_tendencies(a.attachment_style, a.attachment_params, prompt_style=cfg.attachment.prompt_style,
                                    variant=a.attachment_prompt_variant)
                  if cfg.attachment.channel in ("prompt", "both") else [])
    d = s.get(Dyad, a.dyad_id)
    partner = s.scalar(select(Agent).where(Agent.dyad_id == a.dyad_id, Agent.id != a.id))
    return {**to_dict(a), "dyad_code": d.code, "condition": d.condition_code,
            "condition_label": CONDITION_LABELS.get(d.condition_code),
            "partner": {"id": partner.id, "name": partner.name} if partner else None,
            "biography_text": biography_text(a.biography), "personality_descriptors": describe_personality(a.personality),
            "prompt_tendency_lines": tendencies, "attachment_channel": cfg.attachment.channel,
            "visibility_note": "Research view. The agent never sees its condition label or numeric parameters; it sees only "
                               "the biography, personality descriptors and (in the prompt channel) the tendency lines."}


@router.get("/agents/{aid}/states")
def states(aid: str, run_id: str, s: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return [{"day": x.sim_day, "window": x.sim_window, **x.state}
            for x in s.scalars(select(AgentStateSnapshot).where(AgentStateSnapshot.agent_id == aid, AgentStateSnapshot.run_id == run_id)
                               .order_by(AgentStateSnapshot.sim_day, AgentStateSnapshot.sim_window))]


@router.get("/agents/{aid}/state-updates")
def state_updates(aid: str, run_id: str, variable: str | None = None, day: int | None = None, target: str | None = None,
                  page: Page = Depends(), s: Session = Depends(get_db)):
    q = select(StateUpdate).where(StateUpdate.agent_id == aid, StateUpdate.run_id == run_id)
    if variable:
        q = q.where(StateUpdate.variable == variable)
    if day is not None:
        q = q.where(StateUpdate.sim_day == day)
    if target:
        q = q.where(StateUpdate.target == target)
    return paginate(s, q.order_by(StateUpdate.sim_day, StateUpdate.sim_window), page)


@router.get("/agents/{aid}/memories")
def memories(aid: str, run_id: str, memory_type: str | None = None, accessible: bool | None = None,
             page: Page = Depends(), s: Session = Depends(get_db)):
    q = select(Memory).where(Memory.agent_id == aid, Memory.run_id == run_id)
    if memory_type:
        q = q.where(Memory.memory_type == memory_type)
    if accessible is not None:
        q = q.where(Memory.accessible.is_(accessible))
    return paginate(s, q.order_by(Memory.sim_day.desc()), page, exclude=("embedding",))


@router.get("/agents/{aid}/retrievals")
def retrievals(aid: str, run_id: str, page: Page = Depends(), s: Session = Depends(get_db)):
    q = select(MemoryRetrieval).where(MemoryRetrieval.agent_id == aid, MemoryRetrieval.run_id == run_id)
    return paginate(s, q.order_by(MemoryRetrieval.sim_day.desc(), MemoryRetrieval.sim_window.desc()), page)


@router.get("/agents/{aid}/decisions")
def decisions(aid: str, run_id: str, page: Page = Depends(), s: Session = Depends(get_db)):
    q = select(DecisionLog).where(DecisionLog.agent_id == aid, DecisionLog.run_id == run_id)
    return paginate(s, q.order_by(DecisionLog.sim_day, DecisionLog.sim_window), page)


@router.get("/agents/{aid}/activities")
def independent(aid: str, run_id: str, page: Page = Depends(), s: Session = Depends(get_db)):
    q = select(Event).where(Event.agent_id == aid, Event.run_id == run_id,
                            Event.event_type.in_(("independent_activity", "life_event", "unavailable_window", "goal_completed",
                                                  "daily_plan", "consolidation")))
    return paginate(s, q.order_by(Event.seq), page)
