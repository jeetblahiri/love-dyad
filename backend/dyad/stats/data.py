"""Tidy analysis datasets. The experimental unit is the dyad run; agents are nested in dyads."""
from __future__ import annotations

import pandas as pd
from sqlalchemy import select

from dyad.db.base import session_scope
from dyad.db.models import Agent, DailyMetric, Dyad, Milestone, Run, RunMetric

PERSONALITY_COVARIATES = ("openness", "conscientiousness", "extraversion", "agreeableness", "neuroticism")


def run_frame(experiment_id: str, statuses: tuple[str, ...] = ("completed",)) -> pd.DataFrame:
    with session_scope() as s:
        rows = s.execute(select(Run, Dyad).join(Dyad, Run.dyad_id == Dyad.id)
                         .where(Run.experiment_id == experiment_id, Run.status.in_(statuses))).all()
        return pd.DataFrame([{
            "run_id": r.id, "dyad_id": d.id, "dyad_code": d.code, "condition": d.condition_code, "block": d.block_index,
            "orientation": d.orientation, "twin": r.twin_index, "style_a": d.agent_a_style, "style_b": d.agent_b_style,
            "distinguishable": d.distinguishable, "gender_composition": d.gender_composition,
            "provenance": r.data_provenance, "duration_days": r.duration_days, "status": r.status,
            "probe_target_role": d.probe_target_role,
        } for r, d in rows])


def dyad_level(experiment_id: str) -> pd.DataFrame:
    runs = run_frame(experiment_id)
    if runs.empty:
        return runs
    with session_scope() as s:
        mets = s.execute(select(RunMetric.run_id, RunMetric.metric, RunMetric.value)
                         .where(RunMetric.run_id.in_(runs.run_id.tolist()), RunMetric.agent_id.is_(None))).all()
    m = pd.DataFrame(mets, columns=["run_id", "metric", "value"])
    wide = m.pivot_table(index="run_id", columns="metric", values="value", aggfunc="first").reset_index() if not m.empty \
        else pd.DataFrame({"run_id": runs.run_id})
    return runs.merge(wide, on="run_id", how="left")


def agent_level(experiment_id: str) -> pd.DataFrame:
    """APIM-ready: one row per agent per run with actor and partner configuration."""
    runs = run_frame(experiment_id)
    if runs.empty:
        return runs
    with session_scope() as s:
        agents = list(s.scalars(select(Agent).where(Agent.dyad_id.in_(runs.dyad_id.unique().tolist()))))
        mets = s.execute(select(RunMetric.run_id, RunMetric.agent_id, RunMetric.metric, RunMetric.value)
                         .where(RunMetric.run_id.in_(runs.run_id.tolist()), RunMetric.agent_id.is_not(None))).all()
    by_dyad: dict[str, dict[str, Agent]] = {}
    for a in agents:
        by_dyad.setdefault(a.dyad_id, {})[a.role] = a
    rows = []
    for _, r in runs.iterrows():
        pair = by_dyad.get(r.dyad_id, {})
        for role in ("A", "B"):
            me, other = pair.get(role), pair.get("B" if role == "A" else "A")
            if me is None or other is None:
                continue
            row = {**r.to_dict(), "agent_id": me.id, "role": role, "persona_id": me.persona_id,
                   "actor_style": me.attachment_style, "partner_style": other.attachment_style,
                   "actor_anxiety": me.attachment_latent.get("anxiety"), "actor_avoidance": me.attachment_latent.get("avoidance"),
                   "partner_anxiety": other.attachment_latent.get("anxiety"),
                   "partner_avoidance": other.attachment_latent.get("avoidance"), "gender": me.gender,
                   "probe_target": r.probe_target_role == role}
            for c in PERSONALITY_COVARIATES:
                row[f"p_{c}"] = me.personality.get(c)
            rows.append(row)
    df = pd.DataFrame(rows)
    m = pd.DataFrame(mets, columns=["run_id", "agent_id", "metric", "value"])
    if not m.empty:
        wide = m.pivot_table(index=["run_id", "agent_id"], columns="metric", values="value", aggfunc="first").reset_index()
        df = df.merge(wide, on=["run_id", "agent_id"], how="left")
    return df


def daily_long(experiment_id: str, metrics: list[str] | None = None) -> pd.DataFrame:
    runs = run_frame(experiment_id)
    if runs.empty:
        return runs
    with session_scope() as s:
        q = select(DailyMetric.run_id, DailyMetric.agent_id, DailyMetric.sim_day, DailyMetric.metric, DailyMetric.value
                   ).where(DailyMetric.run_id.in_(runs.run_id.tolist()))
        if metrics:
            q = q.where(DailyMetric.metric.in_(metrics))
        rows = s.execute(q).all()
    d = pd.DataFrame(rows, columns=["run_id", "agent_id", "day", "metric", "value"])
    return d.merge(runs, on="run_id", how="left")


def milestone_frame(experiment_id: str) -> pd.DataFrame:
    runs = run_frame(experiment_id)
    if runs.empty:
        return runs
    with session_scope() as s:
        rows = s.execute(select(Milestone.run_id, Milestone.milestone_type, Milestone.sim_day)
                         .where(Milestone.run_id.in_(runs.run_id.tolist()))).all()
    return pd.DataFrame(rows, columns=["run_id", "milestone_type", "day"])
