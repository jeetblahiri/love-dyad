"""Compute daily and run-level metrics for one run from the stored records (post hoc).

Metrics never feed back into the simulation (computed after completion, or on demand).
"""
from __future__ import annotations

import statistics
from collections import defaultdict
from typing import Any

import numpy as np
from sqlalchemy import delete, func, select

from dyad.db.base import session_scope
from dyad.db.models import (Activity, AgentStateSnapshot, Conflict, Conversation, DailyMetric, DecisionLog, Dyad, Event,
                            InstrumentResponse, LLMCall, Message, ObserverEvaluation, RelationshipState, Run, RunMetric)
from dyad.metrics import text as tx
from dyad.metrics.registry import METRICS
from dyad.simulation.actions import PARTNER_DIRECTED
from dyad.versions import METRIC_VERSION

SPONT = ("spontaneous", "first_contact", "activity_invite")
INDEPENDENT_EVENTS = {"pursue_personal_goal", "pursue_hobby", "socialize_with_others", "community_participation", "rest",
                      "do_nothing", "take_space"}


def _ratio(a: float, b: float) -> float | None:
    return None if not b else a / b


def _minmax(a: float, b: float) -> float | None:
    hi = max(a, b)
    return None if hi == 0 else min(a, b) / hi


def _asym(a: float, b: float) -> float | None:
    return None if (a + b) == 0 else abs(a - b) / (a + b)


def change_points(series: list[float], min_seg: int = 4) -> int:
    """Binary segmentation on mean shifts with BIC-like penalty (2·σ²·log n)."""
    x = np.asarray(series, dtype=float)
    n = len(x)
    if n < 2 * min_seg:
        return 0
    sigma2 = float(np.var(x)) or 1e-9
    pen = 2 * sigma2 * np.log(n)

    def cost(seg):
        return float(((seg - seg.mean()) ** 2).sum()) if len(seg) else 0.0

    def split(lo, hi) -> int:
        seg = x[lo:hi]
        if len(seg) < 2 * min_seg:
            return 0
        base = cost(seg)
        best, best_k = 0.0, None
        for k in range(lo + min_seg, hi - min_seg + 1):
            gain = base - cost(x[lo:k]) - cost(x[k:hi])
            if gain > best:
                best, best_k = gain, k
        if best_k is None or best < pen:
            return 0
        return 1 + split(lo, best_k) + split(best_k, hi)

    return split(0, n)


def compute_run_metrics(run_id: str) -> dict[str, Any]:
    with session_scope() as s:
        run = s.get(Run, run_id)
        dyad = s.get(Dyad, run.dyad_id)
        from dyad.db.models import Agent

        agents = list(s.scalars(select(Agent).where(Agent.dyad_id == dyad.id).order_by(Agent.role)))
        ids = {a.role: a.id for a in agents}
        A, B = ids["A"], ids["B"]
        D = run.duration_days
        convs = list(s.scalars(select(Conversation).where(Conversation.run_id == run_id)))
        msgs = list(s.scalars(select(Message).where(Message.run_id == run_id)
                              .order_by(Message.sim_day, Message.sim_window, Message.seq_in_conversation)))
        obs = list(s.scalars(select(ObserverEvaluation).where(ObserverEvaluation.run_id == run_id,
                                                              ObserverEvaluation.channel == "A")))
        acts = list(s.scalars(select(Activity).where(Activity.run_id == run_id)))
        confs = list(s.scalars(select(Conflict).where(Conflict.run_id == run_id)))
        decisions = list(s.scalars(select(DecisionLog).where(DecisionLog.run_id == run_id)))
        indep_events = list(s.scalars(select(Event).where(Event.run_id == run_id, Event.event_type == "independent_activity")))
        snaps = list(s.scalars(select(AgentStateSnapshot).where(AgentStateSnapshot.run_id == run_id)))
        rels = list(s.scalars(select(RelationshipState).where(RelationshipState.run_id == run_id,
                                                              RelationshipState.channel == "engine_subjective")))
        instr = list(s.scalars(select(InstrumentResponse).where(InstrumentResponse.run_id == run_id,
                                                                InstrumentResponse.missing.is_(False))
                               .order_by(InstrumentResponse.sim_day)))
        llm_fail = s.scalar(select(func.count(LLMCall.id)).where(LLMCall.run_id == run_id, LLMCall.success.is_(False))) or 0
        cost = float(s.scalar(select(func.coalesce(func.sum(LLMCall.cost_usd), 0.0)).where(LLMCall.run_id == run_id)) or 0.0)
        goal_cp = None
        from dyad.db.models import Checkpoint

        cp = s.scalars(select(Checkpoint).where(Checkpoint.run_id == run_id).order_by(Checkpoint.created_at.desc())).first()
        if cp:
            goal_cp = {r: sum(v for k, v in a.get("goal_progress", {}).items() if not k.startswith("_"))
                       for r, a in cp.state["agents"].items()}

        s.execute(delete(RunMetric).where(RunMetric.run_id == run_id))
        s.execute(delete(DailyMetric).where(DailyMetric.run_id == run_id))
        run_vals: list[tuple[str | None, str, float | None]] = []
        daily_vals: list[tuple[str | None, int, str, float | None]] = []

        def put(name: str, value, agent: str | None = None):
            assert name in METRICS, f"unregistered metric {name}"
            run_vals.append((agent, name, None if value is None else float(value)))

        def put_d(name: str, day: int, value, agent: str | None = None):
            assert name in METRICS, f"unregistered metric {name}"
            daily_vals.append((agent, day, name, None if value is None else float(value)))

        # ---- observer codes by message --------------------------------------------------
        mcode: dict[str, dict] = {}
        for e in obs:
            for c in (e.codes or {}).get("messages", []):
                if c.get("message_id"):
                    mcode[c["message_id"]] = c
        # ---- daily -------------------------------------------------------------------------
        conv_turns = [c for c in convs if c.n_turns > 0]
        by_day_msgs: dict[int, list[Message]] = defaultdict(list)
        for m in msgs:
            by_day_msgs[m.sim_day].append(m)
        daily_messages = []
        for d in range(1, D + 1):
            dm = by_day_msgs.get(d, [])
            dconv = [c for c in conv_turns if c.sim_day == d]
            put_d("messages", d, len(dm))
            put_d("episodes", d, len(dconv))
            put_d("sync_episodes", d, sum(c.synchronous for c in dconv))
            put_d("active_day", d, 1 if dm else 0)
            daily_messages.append(len(dm))
            for role, aid in ids.items():
                put_d("messages_sent", d, sum(m.sender_agent_id == aid for m in dm), aid)
                put_d("initiations", d, sum(c.initiator_agent_id == aid and c.initiation_type in SPONT for c in dconv), aid)
                put_d("independent_actions", d, sum(e.agent_id == aid and e.sim_day == d for e in indep_events), aid)
                put_d("disclosures", d, sum(m.sender_agent_id == aid and mcode.get(m.id, {}).get("disclosure_depth", 0) >= 2
                                            for m in dm), aid)
                put_d("support_offers", d, sum(m.sender_agent_id == aid and mcode.get(m.id, {}).get("support_type", "none") != "none"
                                               for m in dm), aid)
        for sn in snaps:
            if sn.sim_day >= 1:
                for v in ("mood", "stress", "social_energy", "uncertainty", "frustration", "reassurance_need", "interaction_motivation"):
                    put_d(f"state_{v}", sn.sim_day, sn.state.get(v), sn.agent_id)
        for r in rels:
            if r.sim_day >= 1:
                for dim in ("trust", "intimacy", "affection", "perceived_closeness", "uncertainty", "interest", "satisfaction"):
                    put_d(f"rel_{dim}", r.sim_day, r.dims.get(dim), r.perspective_agent_id)

        # ---- interaction (run) ---------------------------------------------------------------
        put("episodes", len(conv_turns))
        put("messages", len(msgs))
        put("sync_episodes", sum(c.synchronous for c in conv_turns))
        lens = [c.n_turns for c in conv_turns]
        put("mean_conv_length", statistics.mean(lens) if lens else None)
        put("median_conv_length", statistics.median(lens) if lens else None)
        active = [d for d in range(1, D + 1) if by_day_msgs.get(d)]
        put("active_days", len(active))
        first_day = msgs[0].sim_day if msgs else None
        put("first_contact_day", first_day)
        if first_day is not None:
            put("inactive_days", (D - first_day + 1) - len(active))
            gaps, prev = [], first_day
            for d in active[1:] + [D + 1]:
                gaps.append(d - prev - 1)
                prev = d
            put("longest_gap_days", max(gaps) if gaps else 0)
        else:
            put("inactive_days", None)
            put("longest_gap_days", None)
        for role, aid in ids.items():
            lat = [m.latency_windows for m in msgs if m.recipient_agent_id == aid and m.latency_windows is not None]
            put("response_latency_mean", statistics.mean(lat) if lat else None, aid)
            put("response_latency_median", statistics.median(lat) if lat else None, aid)
            received_async = [m for m in msgs if m.recipient_agent_id == aid and m.read_day is not None]
            answered = [m for m in received_async if m.latency_windows is not None]
            put("response_rate", _ratio(len(answered), len(received_async)), aid)

        # ---- initiation & reciprocity ------------------------------------------------------------
        init = {aid: sum(c.initiator_agent_id == aid and c.initiation_type in SPONT and c.n_turns > 0 for c in convs)
                for aid in (A, B)}
        sent = {aid: sum(m.sender_agent_id == aid for m in msgs) for aid in (A, B)}
        inv = {aid: sum(a.proposer_id == aid for a in acts) for aid in (A, B)}
        disc = {aid: sum(m.sender_agent_id == aid and mcode.get(m.id, {}).get("disclosure_depth", 0) >= 2 for m in msgs)
                for aid in (A, B)}
        sup = {aid: sum(m.sender_agent_id == aid and mcode.get(m.id, {}).get("support_type", "none") != "none" for m in msgs)
               for aid in (A, B)}
        for aid in (A, B):
            put("initiations", init[aid], aid)
            put("initiation_rate_per_active_day", _ratio(init[aid], len(active)), aid)
            put("messages_sent", sent[aid], aid)
            put("invitations", inv[aid], aid)
            put("disclosures", disc[aid], aid)
            put("support_offers", sup[aid], aid)
        put("initiation_share_A", _ratio(init[A], init[A] + init[B]))
        put("initiation_asymmetry", _asym(init[A], init[B]))
        put("message_asymmetry", _asym(sent[A], sent[B]))
        put("invitation_reciprocity", _minmax(inv[A], inv[B]))
        put("disclosure_reciprocity", _minmax(disc[A], disc[B]))
        put("support_reciprocity", _minmax(sup[A], sup[B]))
        comps = [x for x in (_asym(init[A], init[B]), _asym(sent[A], sent[B]), _asym(disc[A], disc[B]),
                             _asym(sup[A], sup[B])) if x is not None]
        put("reciprocity_index", 1 - statistics.mean(comps) if comps else None)

        # ---- disclosure / support / personalization -------------------------------------------
        day_depth: dict[int, list[int]] = defaultdict(list)
        for aid in (A, B):
            mine = [m for m in msgs if m.sender_agent_id == aid and m.id in mcode]
            depths = [mcode[m.id].get("disclosure_depth", 0) for m in mine]
            put("mean_disclosure_depth", statistics.mean(depths) if depths else None, aid)
            put("callbacks", sum(bool(mcode[m.id].get("callback_reference")) for m in mine), aid)
            put("generic_rate", _ratio(sum(bool(mcode[m.id].get("generic")) for m in mine), len(mine)), aid)
            ag = sum(mcode[m.id].get("agreement") == "agree" for m in mine)
            dg = sum(mcode[m.id].get("agreement") == "disagree" for m in mine)
            put("agreement_rate", _ratio(ag, ag + dg), aid)
            put("support_requests", sum("request_support" in (m.self_tags or []) for m in msgs if m.sender_agent_id == aid), aid)
            other = B if aid == A else A
            reqs = [m for m in msgs if m.sender_agent_id == other and "request_support" in (m.self_tags or [])]
            responded = 0
            for rq in reqs:
                later = [m for m in msgs if m.conversation_id == rq.conversation_id and m.sender_agent_id == aid
                         and m.seq_in_conversation > rq.seq_in_conversation]
                responded += any(mcode.get(m.id, {}).get("support_type", "none") != "none" for m in later)
            put("support_responsiveness", _ratio(responded, len(reqs)), aid)
        for m in msgs:
            if m.id in mcode:
                day_depth[m.sim_day].append(mcode[m.id].get("disclosure_depth", 0))
        if len(day_depth) >= 3:
            xs = np.array(sorted(day_depth))
            ys = np.array([np.mean(day_depth[d]) for d in xs])
            put("disclosure_progression", float(np.polyfit(xs, ys, 1)[0]))
        else:
            put("disclosure_progression", None)

        # ---- conflict ---------------------------------------------------------------------------
        put("conflict_count", len(confs))
        put("conflict_rate_per_10_days", 10 * len(confs) / D)
        put("conflict_mean_severity", statistics.mean([c.severity for c in confs]) if confs else None)
        put("repair_attempts", sum(len(c.repair_attempts) for c in confs))
        put("repair_rate", _ratio(sum(bool(c.repair_attempts) for c in confs), len(confs)))
        put("repair_success_rate", _ratio(sum(c.status == "resolved" and c.repair_outcome == "repaired" for c in confs), len(confs)))
        put("unresolved_conflicts", sum(c.status in ("open", "unresolved") for c in confs))
        dur = [(c.closed_day - c.opened_day) for c in confs if c.status == "resolved" and c.closed_day is not None]
        put("conflict_mean_duration_days", statistics.mean(dur) if dur else None)

        # ---- autonomy ---------------------------------------------------------------------------
        for role, aid in ids.items():
            mine_ev = [e for e in indep_events if e.agent_id == aid]
            put("independent_actions", len(mine_ev), aid)
            put("socialize_others", sum(e.payload.get("action") == "socialize_with_others" for e in mine_ev), aid)
            put("take_space_count", sum(e.payload.get("action") == "take_space" for e in mine_ev), aid)
            dec = [d for d in decisions if d.agent_id == aid]
            valid = [d for d in dec if d.selected_action != "missing"]
            put("partner_directed_share", _ratio(sum(d.selected_action in PARTNER_DIRECTED or d.selected_action == "respond_to_partner"
                                                     for d in valid), len(valid)), aid)
            put("missing_decision_rate", _ratio(sum(d.selected_action == "missing" for d in dec), len(dec)), aid)
            put("goal_progress_total", goal_cp.get(role) if goal_cp else None, aid)

        # ---- activities -------------------------------------------------------------------------
        put("activities_proposed", len(acts))
        put("activities_completed", sum(a.status == "completed" for a in acts))
        acc = sum(a.status in ("accepted", "completed", "missed") for a in acts)
        resp = acc + sum(a.status in ("declined", "postponed") for a in acts)
        put("activity_acceptance_rate", _ratio(acc, resp))

        # ---- trajectory ---------------------------------------------------------------------------
        third = max(1, D // 3)
        dm = np.array(daily_messages, dtype=float)
        put("early_engagement", float(dm[:third].mean()) if len(dm) else None)
        put("mid_engagement", float(dm[third:2 * third].mean()) if len(dm[third:2 * third]) else None)
        put("late_engagement", float(dm[2 * third:].mean()) if len(dm[2 * third:]) else None)
        put("engagement_slope", float(np.polyfit(np.arange(1, D + 1), dm, 1)[0]) if D >= 3 else None)
        put("engagement_volatility", float(dm.std() / dm.mean()) if dm.mean() > 0 else None)
        if D >= 4 and dm.std() > 0:
            put("engagement_autocorr_lag1", float(np.corrcoef(dm[:-1], dm[1:])[0, 1]))
        else:
            put("engagement_autocorr_lag1", None)
        put("change_points", change_points(list(dm)))

        # ---- relationship (engine) ----------------------------------------------------------------
        rel_by: dict[str, list[RelationshipState]] = defaultdict(list)
        for r in rels:
            rel_by[r.perspective_agent_id].append(r)
        for aid in (A, B):
            seq = sorted(rel_by.get(aid, []), key=lambda r: (r.sim_day, r.sim_window))
            last = seq[-1].dims if seq else {}
            for dim in ("trust", "intimacy", "affection", "comfort", "uncertainty", "satisfaction", "commitment",
                        "perceived_closeness", "interest"):
                put(f"rel_{dim}_final", last.get(dim), aid)
        la = sorted(rel_by.get(A, []), key=lambda r: (r.sim_day, r.sim_window))
        lb = sorted(rel_by.get(B, []), key=lambda r: (r.sim_day, r.sim_window))
        if la and lb:
            put("closeness_divergence_final", abs(la[-1].dims["perceived_closeness"] - lb[-1].dims["perceived_closeness"]))
            pairs = {(r.sim_day): r.dims for r in la}
            diffs = [abs(pairs[r.sim_day][k] - r.dims[k]) for r in lb if r.sim_day in pairs for k in r.dims]
            put("subjective_divergence_mean", statistics.mean(diffs) if diffs else None)
        else:
            put("closeness_divergence_final", None)
            put("subjective_divergence_mean", None)

        # ---- self-report instruments -------------------------------------------------------------
        sr: dict[tuple[str, str], list[InstrumentResponse]] = defaultdict(list)
        for r in instr:
            sr[(r.agent_id, r.instrument)].append(r)
        final_scores = {(r.agent_id, r.instrument): r.scores for r in instr if r.sim_day == D}
        for aid in (A, B):
            for inst, dims in (("partner_attachment", ("anxiety", "avoidance")),
                               ("relationship_evaluation", ("closeness", "satisfaction", "commitment", "trust",
                                                            "uncertainty", "importance", "conflict", "affection")),
                               ("general_attachment", ("anxiety", "avoidance"))):
                rows = sr.get((aid, inst), [])
                for d in dims:
                    first = rows[0] if rows else None
                    baseline_available = first is not None and (inst != "general_attachment" or first.sim_day == 0)
                    put(f"sr_{inst}_{d}_first", first.scores.get(d) if baseline_available else None, aid)
                    put(f"sr_{inst}_{d}_final", final_scores.get((aid, inst), {}).get(d), aid)
        ra = final_scores.get((A, "relationship_evaluation"), {})
        rb = final_scores.get((B, "relationship_evaluation"), {})
        put("sr_closeness_divergence_final",
            abs(ra["closeness"] - rb["closeness"]) if "closeness" in ra and "closeness" in rb else None)

        # ---- separation probe -------------------------------------------------------------------
        cfg = run.manifest or {}
        probe_role = dyad.probe_target_role
        from dyad.config import ExperimentConfig
        from dyad.db.models import Experiment

        exp = s.get(Experiment, run.experiment_id)
        sim = ExperimentConfig.model_validate(exp.config).simulation
        pcfg = sim.probes.separation_reunion
        start = pcfg.start_day
        if pcfg.trigger == "engagement":
            trigger = s.scalar(select(Event).where(Event.run_id == run_id, Event.event_type == "trip_triggered"))
            start = trigger.payload["start_day"] if trigger else None
        if pcfg.enabled and probe_role and start is not None and start <= D:
            target = ids[probe_role]
            nw = len(sim.windows)
            reunion_day = start + pcfg.duration_days
            reunion_abs = reunion_day * nw
            after = [m for m in msgs if m.sim_day * nw + m.sim_window >= reunion_abs]
            if after:
                put("reunion_latency_windows", after[0].sim_day * nw + after[0].sim_window - reunion_abs)
                put("reunion_initiated_by_target", 1 if after[0].sender_agent_id == target else 0)
            else:
                put("reunion_latency_windows", max(0, (D + 1) * nw - reunion_abs) if reunion_day <= D else None)
                put("reunion_initiated_by_target", None)
            notice_day = max(1, start - 1)
            notice_messages = select(Event.id).where(Event.run_id == run_id, Event.event_type == "message",
                                                      Event.agent_id == target, Event.sim_day >= notice_day,
                                                      Event.sim_day < start)
            if pcfg.trigger == "engagement":
                notice_messages = notice_messages.where(Event.seq > trigger.seq)
            put("separation_notice_given", int(s.scalar(notice_messages.limit(1)) is not None))
            put("messages_to_absent_partner", sum(m.sender_agent_id != target and start <= m.sim_day < reunion_day
                                                  for m in msgs))
        else:
            for k in ("reunion_latency_windows", "reunion_initiated_by_target", "separation_notice_given",
                      "messages_to_absent_partner"):
                put(k, None)

        # ---- quality & convergence ------------------------------------------------------------------
        texts = {aid: [m.text for m in msgs if m.sender_agent_id == aid] for aid in (A, B)}
        for aid in (A, B):
            t = texts[aid]
            put("question_rate", tx.question_rate(t), aid)
            put("ends_with_question_rate", tx.ends_with_question_rate(t), aid)
            put("therapeutic_marker_rate", tx.marker_rate(t, tx.THERAPEUTIC_MARKERS), aid)
            put("affection_marker_rate", tx.marker_rate(t, tx.AFFECTION_MARKERS), aid)
            put("mean_message_length", statistics.mean(len(x) for x in t) if t else None, aid)
            put("distinct2", tx.distinct_n(t, 2), aid)
            put("repetition_rate", tx.repetition_rate(t), aid)
        put("lsm", tx.lsm(texts[A], texts[B]))
        half = D // 2
        put("lsm_early", tx.lsm([m.text for m in msgs if m.sender_agent_id == A and m.sim_day <= half],
                                [m.text for m in msgs if m.sender_agent_id == B and m.sim_day <= half]))
        put("lsm_late", tx.lsm([m.text for m in msgs if m.sender_agent_id == A and m.sim_day > half],
                               [m.text for m in msgs if m.sender_agent_id == B and m.sim_day > half]))
        put("llm_failures", llm_fail)
        put("cost_usd", cost)

        for agent, name, value in run_vals:
            s.add(RunMetric(run_id=run_id, agent_id=agent, metric=name, value=value, metric_version=METRIC_VERSION))
        for agent, day, name, value in daily_vals:
            s.add(DailyMetric(run_id=run_id, agent_id=agent, sim_day=day, metric=name, value=value,
                              metric_version=METRIC_VERSION))
        return {"run_metrics": len(run_vals), "daily_metrics": len(daily_vals)}
