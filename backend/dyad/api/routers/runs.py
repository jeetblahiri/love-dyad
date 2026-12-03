"""Runs (control, checkpoints, replay, twins, integrity) and per-run research data."""
from __future__ import annotations

from collections import defaultdict
from typing import Any

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from dyad.api.common import Page, get_db, get_or_404, paginate, to_dict
from dyad.db.models import (Activity, Agent, Checkpoint, Conflict, Conversation, DailyMetric, Dyad, Event,
                            InstrumentResponse, LLMCall, MemoryRetrieval, Message, Milestone, ObserverEvaluation,
                            RelationshipState, Run, RunMetric)
from dyad.eventlog import verify_chain
from dyad.jobs import get_manager
from dyad.rng import derive_seed
from dyad.simulation.checkpoints import restart_run, restore_checkpoint
from dyad.simulation.conditions import CONDITION_LABELS
from dyad.simulation.population import build_manifest, create_replay_run

router = APIRouter(tags=["runs"])


def _run_summary(s: Session, r: Run) -> dict[str, Any]:
    d = s.get(Dyad, r.dyad_id)
    agents = list(s.scalars(select(Agent).where(Agent.dyad_id == d.id).order_by(Agent.role)))
    msgs = s.scalar(select(func.count(Message.id)).where(Message.run_id == r.id)) or 0
    cost = float(s.scalar(select(func.coalesce(func.sum(LLMCall.cost_usd), 0.0)).where(LLMCall.run_id == r.id)) or 0)
    return {**to_dict(r, exclude=("manifest",)), "dyad_code": d.code, "condition": d.condition_code,
            "condition_label": CONDITION_LABELS.get(d.condition_code), "orientation": d.orientation,
            "block": d.block_index, "agents": [{"id": a.id, "role": a.role, "name": a.name, "style": a.attachment_style}
                                               for a in agents],
            "messages": msgs, "cost_usd": cost,
            "progress": min(1.0, max(0.0, (r.current_day - 1 + r.current_window / 4) / r.duration_days)) if r.current_day else 0.0}


@router.get("/runs")
def list_runs(experiment_id: str | None = None, status: str | None = None, condition: str | None = None,
              s: Session = Depends(get_db)) -> list[dict[str, Any]]:
    q = select(Run).join(Dyad, Dyad.id == Run.dyad_id)
    if experiment_id:
        q = q.where(Run.experiment_id == experiment_id)
    if status:
        q = q.where(Run.status == status)
    if condition:
        q = q.where(Dyad.condition_code == condition)
    return [_run_summary(s, r) for r in s.scalars(q.order_by(Dyad.block_index, Dyad.code, Run.twin_index))]


@router.get("/runs/{rid}")
def get_run(rid: str, s: Session = Depends(get_db)) -> dict[str, Any]:
    r = get_or_404(s, Run, rid)
    return {**_run_summary(s, r), "manifest": r.manifest}


@router.post("/runs/{rid}/control/{action}")
def run_control(rid: str, action: str, s: Session = Depends(get_db)) -> dict[str, Any]:
    r = get_or_404(s, Run, rid)
    s.commit()
    mgr = get_manager()
    if action in ("start", "resume"):
        try:
            return {"job_id": mgr.submit(rid)}
        except (RuntimeError, ValueError) as e:
            raise HTTPException(409, str(e)) from e
    if action in ("pause", "stop"):
        if not mgr.request(rid, action):
            if r.status in ("running", "queued"):
                raise HTTPException(409, "run is not managed by this process")
            if action == "stop":
                r.status = "stopped"
                return {"status": "stopped"}
            raise HTTPException(409, f"run is not active (status {r.status})")
        return {"requested": action}
    if action == "restart":
        try:
            return restart_run(rid)
        except RuntimeError as e:
            raise HTTPException(409, str(e)) from e
    raise HTTPException(404, "unknown action")


@router.post("/runs/{rid}/replay")
def replay(rid: str, s: Session = Depends(get_db)) -> dict[str, Any]:
    src = get_or_404(s, Run, rid)
    if src.status != "completed":
        raise HTTPException(409, "only completed runs can be replayed")
    new = create_replay_run(s, src)
    s.commit()
    return {"replay_run_id": new.id, "job_id": get_manager().submit(new.id)}


@router.post("/runs/{rid}/twin")
def twin(rid: str, s: Session = Depends(get_db)) -> dict[str, Any]:
    from dyad.config import ExperimentConfig
    from dyad.db.models import Experiment

    src = get_or_404(s, Run, rid)
    d = s.get(Dyad, src.dyad_id)
    exp = s.get(Experiment, src.experiment_id)
    n = s.scalar(select(func.max(Run.twin_index)).where(Run.dyad_id == d.id)) or 0
    new = Run(dyad_id=d.id, experiment_id=src.experiment_id, twin_index=n + 1, mode=src.mode,
              data_provenance=src.data_provenance, seed=derive_seed(d.seed, "run", n + 1) % (2**31 - 1),
              duration_days=src.duration_days, model_provider=src.model_provider, model_id=src.model_id)
    s.add(new)
    s.flush()
    new.manifest = build_manifest(exp, ExperimentConfig.model_validate(exp.config), d, new)
    return {"twin_run_id": new.id, "twin_index": new.twin_index}


@router.put("/runs/{rid}/budget-override")
def budget_override(rid: str, body: dict[str, Any] = Body(...), s: Session = Depends(get_db)) -> dict[str, Any]:
    r = get_or_404(s, Run, rid)
    r.budget_override_usd = float(body["usd"]) if body.get("usd") is not None else None
    return {"budget_override_usd": r.budget_override_usd, "note": "manual override recorded; resume the run to continue"}


@router.get("/runs/{rid}/checkpoints")
def checkpoints(rid: str, s: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return [to_dict(c, exclude=("state",)) for c in s.scalars(select(Checkpoint).where(Checkpoint.run_id == rid)
                                                             .order_by(Checkpoint.created_at.desc()).limit(500))]


@router.post("/runs/{rid}/checkpoints/{cid}/restore")
def restore(rid: str, cid: str) -> dict[str, Any]:
    try:
        return restore_checkpoint(rid, cid)
    except (ValueError, RuntimeError) as e:
        raise HTTPException(409, str(e)) from e


@router.get("/runs/{rid}/verify")
def verify(rid: str, s: Session = Depends(get_db)) -> dict[str, Any]:
    get_or_404(s, Run, rid)
    return verify_chain(s, rid)


# ---- research data ----------------------------------------------------------------------------
@router.get("/runs/{rid}/events")
def events(rid: str, event_type: str | None = None, agent_id: str | None = None, visibility: str | None = None,
           day_from: int | None = None, day_to: int | None = None, page: Page = Depends(), s: Session = Depends(get_db)):
    q = select(Event).where(Event.run_id == rid)
    if event_type:
        q = q.where(Event.event_type.in_(event_type.split(",")))
    if agent_id:
        q = q.where(Event.agent_id == agent_id)
    if visibility:
        q = q.where(Event.visibility == visibility)
    if day_from is not None:
        q = q.where(Event.sim_day >= day_from)
    if day_to is not None:
        q = q.where(Event.sim_day <= day_to)
    return paginate(s, q.order_by(Event.seq), page)


@router.get("/runs/{rid}/event-types")
def event_types(rid: str, s: Session = Depends(get_db)) -> dict[str, int]:
    return {t: n for t, n in s.execute(select(Event.event_type, func.count(Event.id)).where(Event.run_id == rid)
                                       .group_by(Event.event_type)).all()}


@router.get("/events/{eid}")
def event(eid: str, s: Session = Depends(get_db)) -> dict[str, Any]:
    return to_dict(get_or_404(s, Event, eid))


def _conv_dict(s: Session, c: Conversation, names: dict[str, str]) -> dict[str, Any]:
    return {**to_dict(c), "initiator_name": names.get(c.initiator_agent_id), "responder_name": names.get(c.responder_agent_id)}


def _names(s: Session, run: Run) -> dict[str, str]:
    return {a.id: a.name for a in s.scalars(select(Agent).where(Agent.dyad_id == run.dyad_id))}


@router.get("/conversations")
def conversations(experiment_id: str | None = None, run_id: str | None = None, condition: str | None = None,
                  agent_id: str | None = None, day_from: int | None = None, day_to: int | None = None,
                  has_conflict: bool | None = None, has_milestone: bool | None = None, min_turns: int = 1,
                  activity_only: bool = False, page: Page = Depends(), s: Session = Depends(get_db)):
    q = select(Conversation).join(Run, Run.id == Conversation.run_id).join(Dyad, Dyad.id == Run.dyad_id)
    if experiment_id:
        q = q.where(Run.experiment_id == experiment_id)
    if run_id:
        q = q.where(Conversation.run_id == run_id)
    if condition:
        q = q.where(Dyad.condition_code == condition)
    if agent_id:
        q = q.where((Conversation.initiator_agent_id == agent_id) | (Conversation.responder_agent_id == agent_id))
    if day_from is not None:
        q = q.where(Conversation.sim_day >= day_from)
    if day_to is not None:
        q = q.where(Conversation.sim_day <= day_to)
    if activity_only:
        q = q.where(Conversation.activity_id.is_not(None))
    q = q.where(Conversation.n_turns >= min_turns)
    if has_conflict:
        sub = select(Conflict.run_id, Conflict.opened_day).subquery()
        q = q.where(select(sub.c.run_id).where(sub.c.run_id == Conversation.run_id, sub.c.opened_day == Conversation.sim_day).exists())
    if has_milestone:
        q = q.where(select(Milestone.id).where(Milestone.run_id == Conversation.run_id, Milestone.sim_day == Conversation.sim_day).exists())
    q = q.order_by(Conversation.sim_day, Conversation.sim_window, Conversation.episode_index)
    names_cache: dict[str, dict[str, str]] = {}

    def mapper(c: Conversation):
        if c.run_id not in names_cache:
            names_cache[c.run_id] = _names(s, s.get(Run, c.run_id))
        first = s.scalars(select(Message).where(Message.conversation_id == c.id).order_by(Message.seq_in_conversation)).first()
        d = s.get(Dyad, s.get(Run, c.run_id).dyad_id)
        return {**_conv_dict(s, c, names_cache[c.run_id]), "preview": first.text[:160] if first else "",
                "condition": d.condition_code, "dyad_code": d.code}
    return paginate(s, q, page, mapper=mapper)


@router.get("/conversations/{cid}")
def conversation(cid: str, s: Session = Depends(get_db)) -> dict[str, Any]:
    c = get_or_404(s, Conversation, cid)
    run = s.get(Run, c.run_id)
    names = _names(s, run)
    msgs = list(s.scalars(select(Message).where(Message.conversation_id == cid).order_by(Message.seq_in_conversation)))
    codes = s.scalar(select(ObserverEvaluation).where(ObserverEvaluation.target_id == cid, ObserverEvaluation.channel == "A"))
    code_by_msg = {x.get("message_id"): x for x in ((codes.codes or {}).get("messages", []) if codes else [])}
    retr = list(s.scalars(select(MemoryRetrieval).where(MemoryRetrieval.run_id == c.run_id, MemoryRetrieval.sim_day == c.sim_day,
                                                        MemoryRetrieval.sim_window == c.sim_window,
                                                        MemoryRetrieval.purpose == "conversation")))
    from dyad.db.models import Memory

    mem_ids = {i for r in retr for i in r.retrieved_ids}
    mems = {m.memory_id: m for m in s.scalars(select(Memory).where(Memory.memory_id.in_(mem_ids)))} if mem_ids else {}
    events = list(s.scalars(select(Event).where(Event.run_id == c.run_id, Event.sim_day == c.sim_day,
                                                Event.event_type.in_(("world_event", "life_event", "probe_event",
                                                                      "invitation_proposed", "invitation_response")))))
    return {**_conv_dict(s, c, names), "run_id": c.run_id,
            "messages": [{**to_dict(m), "sender_name": names.get(m.sender_agent_id), "observer_codes": code_by_msg.get(m.id)}
                         for m in msgs],
            "observer": {"summary": codes.conclusion, "conflict_present": (codes.codes or {}).get("conflict_present"),
                         "model": codes.observer_model} if codes else None,
            "retrieved_memories": [{"agent_id": r.agent_id, "agent_name": names.get(r.agent_id), "query": r.query[:200],
                                    "memories": [{"id": i, "type": mems[i].memory_type, "content": mems[i].content,
                                                  "visibility": "agent_private"} for i in r.retrieved_ids if i in mems]}
                                   for r in retr],
            "context_events": [to_dict(e) for e in events if e.visibility == "public" or True]}


@router.get("/runs/{rid}/timeline")
def timeline(rid: str, s: Session = Depends(get_db)) -> dict[str, Any]:
    run = get_or_404(s, Run, rid)
    names = _names(s, run)
    items: list[dict[str, Any]] = []
    for c in s.scalars(select(Conversation).where(Conversation.run_id == rid, Conversation.n_turns > 0)):
        items.append({"kind": "conversation", "day": c.sim_day, "window": c.sim_window, "id": c.id,
                      "label": f"{names.get(c.initiator_agent_id, '?').split()[0]} → {c.n_turns} msg ({c.initiation_type})",
                      "agent_id": c.initiator_agent_id, "synchronous": c.synchronous, "activity": c.activity_id is not None})
    for e in s.scalars(select(Event).where(Event.run_id == rid, Event.event_type.in_(
            ("life_event", "probe_event", "world_event", "independent_activity", "co_attendance", "end_relationship")))):
        p = e.payload
        label = p.get("title") or p.get("detail") or e.event_type
        kind = {"life_event": "life_event", "probe_event": "probe", "world_event": "world_event",
                "independent_activity": "independent", "co_attendance": "world_event", "end_relationship": "termination"}[e.event_type]
        if e.event_type == "world_event" and p.get("category") == "forum_topic":
            continue
        items.append({"kind": kind, "day": e.sim_day, "window": e.sim_window, "id": e.id, "label": str(label)[:120],
                      "agent_id": e.agent_id, "category": p.get("category") or p.get("action")})
    for a in s.scalars(select(Activity).where(Activity.run_id == rid)):
        items.append({"kind": "activity", "day": a.scheduled_day or a.proposed_day, "window": a.scheduled_window or 0,
                      "id": a.id, "label": f"{a.title} [{a.status}]", "agent_id": a.proposer_id, "status": a.status})
    for m in s.scalars(select(Milestone).where(Milestone.run_id == rid)):
        items.append({"kind": "milestone", "day": m.sim_day, "window": m.sim_window, "id": m.id,
                      "label": m.milestone_type.replace("_", " "), "basis": m.basis, "confidence": m.confidence,
                      "event_ids": m.event_ids})
    for c in s.scalars(select(Conflict).where(Conflict.run_id == rid)):
        items.append({"kind": "conflict", "day": c.opened_day, "window": c.opened_window, "id": c.id,
                      "label": f"conflict ({c.category}) → {c.status}", "status": c.status, "end_day": c.closed_day})
        for ra in c.repair_attempts:
            items.append({"kind": "repair", "day": ra["day"], "window": ra["window"], "id": f"{c.id}-r{ra['day']}",
                          "label": f"repair: {', '.join(ra['acts'])}", "agent_id": ra["agent_id"]})
    days_with_msgs = sorted({m for (m,) in s.execute(select(Message.sim_day).where(Message.run_id == rid)).all()})
    for a, b in zip(days_with_msgs, days_with_msgs[1:], strict=False):
        if b - a >= 4:
            items.append({"kind": "gap", "day": a + 1, "window": 0, "id": f"gap-{a}", "label": f"{b - a - 1}-day gap",
                          "end_day": b - 1})
    items.sort(key=lambda x: (x["day"], x["window"]))
    return {"run_id": rid, "duration_days": run.duration_days, "agents": names, "items": items}


@router.get("/runs/{rid}/relationship")
def relationship(rid: str, s: Session = Depends(get_db)) -> dict[str, Any]:
    run = get_or_404(s, Run, rid)
    names = _names(s, run)
    series: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in s.scalars(select(RelationshipState).where(RelationshipState.run_id == rid)
                       .order_by(RelationshipState.sim_day, RelationshipState.sim_window)):
        key = f"{r.channel}:{r.perspective_agent_id or 'observer'}"
        series[key].append({"day": r.sim_day, "window": r.sim_window, **r.dims})
    return {"agents": names, "series": series,
            "channels": {"engine_subjective": "engine-computed process variable (agent's subjective model)",
                         "self_report": "non-reactive questionnaire (Channel B), rescaled 0–1",
                         "observer": "independent observer estimate from observable behaviour (Channel C)"}}


@router.get("/runs/{rid}/activities")
def activities(rid: str, s: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return [to_dict(a) for a in s.scalars(select(Activity).where(Activity.run_id == rid).order_by(Activity.proposed_day))]


@router.get("/runs/{rid}/conflicts")
def conflicts(rid: str, s: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return [to_dict(c) for c in s.scalars(select(Conflict).where(Conflict.run_id == rid).order_by(Conflict.opened_day))]


@router.get("/runs/{rid}/milestones")
def milestones(rid: str, s: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return [to_dict(m) for m in s.scalars(select(Milestone).where(Milestone.run_id == rid).order_by(Milestone.sim_day))]


@router.get("/runs/{rid}/observer")
def observer(rid: str, channel: str | None = None, s: Session = Depends(get_db)) -> list[dict[str, Any]]:
    q = select(ObserverEvaluation).where(ObserverEvaluation.run_id == rid)
    if channel:
        q = q.where(ObserverEvaluation.channel == channel)
    return [to_dict(o) for o in s.scalars(q.order_by(ObserverEvaluation.sim_day))]


@router.get("/runs/{rid}/instruments")
def instruments(rid: str, s: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return [to_dict(i) for i in s.scalars(select(InstrumentResponse).where(InstrumentResponse.run_id == rid)
                                          .order_by(InstrumentResponse.sim_day))]


@router.get("/runs/{rid}/metrics")
def run_metrics(rid: str, s: Session = Depends(get_db)) -> dict[str, Any]:
    out: dict[str, Any] = {"dyad": {}, "agents": defaultdict(dict)}
    for m in s.scalars(select(RunMetric).where(RunMetric.run_id == rid)):
        if m.agent_id:
            out["agents"][m.agent_id][m.metric] = m.value
        else:
            out["dyad"][m.metric] = m.value
    return out


@router.get("/runs/{rid}/daily-metrics")
def daily_metrics(rid: str, metric: str = Query(...), s: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return [{"day": m.sim_day, "agent_id": m.agent_id, "value": m.value, "metric": m.metric}
            for m in s.scalars(select(DailyMetric).where(DailyMetric.run_id == rid, DailyMetric.metric.in_(metric.split(",")))
                               .order_by(DailyMetric.sim_day))]


@router.post("/runs/{rid}/recompute-metrics")
def recompute(rid: str, s: Session = Depends(get_db)) -> dict[str, Any]:
    from dyad.metrics.compute import compute_run_metrics
    from dyad.simulation.milestones import detect_milestones

    get_or_404(s, Run, rid)
    s.commit()
    return {"milestones": detect_milestones(rid), **compute_run_metrics(rid)}
