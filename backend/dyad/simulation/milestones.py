"""Post-hoc milestone detector (re-runnable, versioned, evidence-linked).

Milestones are derived from structured records (conversations, observer codes, activities,
conflicts), never from a phrase alone. Language-derived milestones require the independent
observer's coding (Channel A), not the agent's self-tags; e.g. "I trust you" in a message does not
create a trust milestone (there is no trust milestone at all, by design).
"""
from __future__ import annotations

from typing import Any

from sqlalchemy import delete, select

from dyad.db.base import session_scope
from dyad.db.models import Activity, Conflict, Conversation, Event, Message, Milestone, ObserverEvaluation, Run
from dyad.versions import MILESTONE_DETECTOR_VERSION

EXTENDED_TURNS = 8
SEPARATION_DAYS = 4
DISENGAGE_DAYS = 7


def detect_milestones(run_id: str) -> int:
    with session_scope() as s:
        run = s.get(Run, run_id)
        s.execute(delete(Milestone).where(Milestone.run_id == run_id))
        convs = list(s.scalars(select(Conversation).where(Conversation.run_id == run_id)
                               .order_by(Conversation.sim_day, Conversation.sim_window, Conversation.episode_index)))
        msgs = list(s.scalars(select(Message).where(Message.run_id == run_id)
                              .order_by(Message.sim_day, Message.sim_window, Message.seq_in_conversation)))
        codes = {e.target_id: e.codes for e in s.scalars(select(ObserverEvaluation).where(
            ObserverEvaluation.run_id == run_id, ObserverEvaluation.channel == "A"))}
        acts = list(s.scalars(select(Activity).where(Activity.run_id == run_id).order_by(Activity.proposed_day)))
        confs = list(s.scalars(select(Conflict).where(Conflict.run_id == run_id).order_by(Conflict.opened_day)))
        ends = list(s.scalars(select(Event).where(Event.run_id == run_id, Event.event_type == "end_relationship")))
        found: dict[str, dict[str, Any]] = {}

        def add(mtype: str, day: int, w: int, agents: list[str], ev: list[str], evidence: str, conf: float, basis: str):
            if mtype in found:
                return
            found[mtype] = dict(milestone_type=mtype, sim_day=day, sim_window=w, agent_ids=agents,
                                event_ids=[e for e in ev if e][:10], evidence=evidence, confidence=conf, basis=basis)

        msgs_by_conv: dict[str, list[Message]] = {}
        for m in msgs:
            msgs_by_conv.setdefault(m.conversation_id, []).append(m)
        if msgs:
            m0 = msgs[0]
            add("first_contact", m0.sim_day, m0.sim_window, [m0.sender_agent_id], [m0.event_id],
                "first direct message exchanged", 1.0, "behavioral")
        spontaneous_by: dict[str, Conversation] = {}
        last_abs = None
        for c in convs:
            cm = msgs_by_conv.get(c.id, [])
            ev0 = cm[0].event_id if cm else c.start_event_id
            if c.initiation_type in ("spontaneous", "activity_invite") and cm:
                if c.initiator_agent_id not in spontaneous_by:
                    spontaneous_by[c.initiator_agent_id] = c
                add("first_spontaneous_initiation", c.sim_day, c.sim_window, [c.initiator_agent_id], [ev0],
                    "agent opened a new exchange unprompted", 1.0, "behavioral")
            if c.n_turns >= EXTENDED_TURNS and c.synchronous:
                add("first_extended_conversation", c.sim_day, c.sim_window, [c.initiator_agent_id, c.responder_agent_id],
                    [ev0], f"synchronous conversation with {c.n_turns} messages", 1.0, "behavioral")
            if c.activity_id:
                add("first_shared_activity", c.sim_day, c.sim_window, [c.initiator_agent_id, c.responder_agent_id],
                    [ev0], "completed a shared activity", 1.0, "behavioral")
            # observer-coded, language-derived milestones
            oc = codes.get(c.id) or {}
            mcodes = oc.get("messages", []) if not oc.get("missing") else []
            deep = [x for x in mcodes if x.get("disclosure_depth", 0) >= 2]
            if deep:
                add("first_personal_disclosure", c.sim_day, c.sim_window, [deep[0].get("sender_agent_id")],
                    [deep[0].get("event_id")], "observer-coded disclosure depth ≥ 2", 0.7, "language")
                senders = {x.get("sender_agent_id") for x in deep}
                if len(senders) == 2:
                    add("first_reciprocal_disclosure", c.sim_day, c.sim_window, sorted(senders),
                        [x.get("event_id") for x in deep], "both partners disclosed (depth ≥ 2) in one episode", 0.7, "language")
            for code_key, mtype, desc in (("callback_reference", "first_callback", "observer-coded reference to an earlier conversation"),):
                hit = [x for x in mcodes if x.get(code_key)]
                if hit:
                    add(mtype, c.sim_day, c.sim_window, [hit[0].get("sender_agent_id")], [hit[0].get("event_id")], desc, 0.7, "language")
            sup = [x for x in mcodes if x.get("support_type") not in (None, "none")]
            if sup:
                add("first_supportive_interaction", c.sim_day, c.sim_window, [sup[0].get("sender_agent_id")],
                    [sup[0].get("event_id")], f"observer-coded {sup[0].get('support_type')} support", 0.7, "language")
            for act_label, mtype in (("express_appreciation", "first_appreciation"), ("set_boundary", "first_boundary"),
                                     ("disagree", "first_disagreement"), ("suggest_plan", "first_future_plan"),
                                     ("apologize", "first_repair_attempt")):
                hit = [x for x in mcodes if act_label in x.get("acts", [])]
                if hit:
                    add(mtype, c.sim_day, c.sim_window, [hit[0].get("sender_agent_id")], [hit[0].get("event_id")],
                        f"observer-coded act '{act_label}'", 0.65, "language")
            if oc.get("inside_joke_or_ritual"):
                add("first_inside_joke_or_ritual", c.sim_day, c.sim_window, [], [ev0], "observer-coded recurring reference/ritual", 0.6, "language")
            if oc.get("relationship_discussion"):
                add("relationship_discussion", c.sim_day, c.sim_window, [], [ev0], "observer-coded discussion of the relationship", 0.6, "language")
            if oc.get("relationship_label_used"):
                add("explicit_relationship_label", c.sim_day, c.sim_window, [], [ev0], "observer-coded explicit relationship label", 0.6, "language")
            # separation / reconnection (behavioural gaps)
            if cm:
                abs_now = c.sim_day * 4 + c.sim_window
                if last_abs is not None and (abs_now - last_abs) / 4.0 >= SEPARATION_DAYS:
                    add("first_extended_separation", c.sim_day, c.sim_window, [], [ev0],
                        f"gap of ≥{SEPARATION_DAYS} days without messages", 1.0, "behavioral")
                    add("first_reconnection", c.sim_day, c.sim_window, [c.initiator_agent_id], [ev0],
                        "contact resumed after an extended separation", 1.0, "behavioral")
                last_abs = abs_now
        for a in acts:
            if a.status in ("proposed", "accepted", "declined", "postponed", "completed", "missed", "expired"):
                add("first_invitation", a.proposed_day, a.proposed_window, [a.proposer_id], a.source_event_ids,
                    f"invitation: {a.title}", 1.0, "behavioral")
            if a.status in ("accepted", "completed", "missed"):
                add("first_accepted_invitation", a.proposed_day, a.proposed_window, [a.recipient_id], a.source_event_ids,
                    "invitation accepted", 1.0, "behavioral")
            if a.status == "declined":
                add("first_declined_invitation", a.proposed_day, a.proposed_window, [a.recipient_id], a.source_event_ids,
                    "invitation declined", 1.0, "behavioral")
            if a.status == "completed":
                add("first_completed_future_plan", a.scheduled_day or a.proposed_day, a.scheduled_window or 0,
                    [a.proposer_id, a.recipient_id], a.source_event_ids, "agreed plan was carried out", 1.0, "behavioral")
        for c in confs:
            add("first_conflict", c.opened_day, c.opened_window, list(c.interpretations), [c.initiating_event_id],
                f"appraised conflict ({c.category})", 0.8, "mixed")
            if c.repair_attempts:
                ra = c.repair_attempts[0]
                add("first_repair_attempt", ra["day"], ra["window"], [ra["agent_id"]], ra.get("event_ids", []),
                    "repair act during an open conflict", 0.8, "mixed")
            if c.status == "resolved" and c.repair_outcome == "repaired":
                add("first_successful_repair", c.closed_day or c.opened_day, c.closed_window or 0, [], c.event_ids[-3:],
                    "conflict resolved after repair attempt(s)", 0.8, "mixed")
            if c.status == "unresolved":
                add("first_unresolved_conflict", c.opened_day, c.opened_window, [], c.event_ids[:3],
                    "conflict open > 5 days", 0.8, "mixed")
        # asymmetry: rolling 7-day initiation share > .75 with ≥4 spontaneous initiations
        spont = [c for c in convs if c.initiation_type in ("spontaneous", "activity_invite", "first_contact")]
        for i, c in enumerate(spont):
            window = [x for x in spont[: i + 1] if x.sim_day > c.sim_day - 7]
            if len(window) >= 4:
                counts: dict[str, int] = {}
                for x in window:
                    counts[x.initiator_agent_id] = counts.get(x.initiator_agent_id, 0) + 1
                top, n = max(counts.items(), key=lambda kv: kv[1])
                if n / len(window) > 0.75:
                    add("first_notable_initiation_asymmetry", c.sim_day, c.sim_window, [top], [c.start_event_id],
                        f"{n}/{len(window)} initiations in 7 days by one agent", 1.0, "behavioral")
                    break
        # disengagement: no spontaneous initiation by either for ≥7 days after first contact
        if spont:
            days = sorted({c.sim_day for c in spont})
            prev = days[0]
            for d in days[1:] + [run.duration_days + 1]:
                if d - prev >= DISENGAGE_DAYS + 1:
                    add("first_clear_behavioral_disengagement", prev + DISENGAGE_DAYS, 0, [], [],
                        f"no spontaneous initiation for ≥{DISENGAGE_DAYS} days", 0.9, "behavioral")
                    break
                prev = d
        for e in ends:
            later = [c for c in spont if c.initiator_agent_id == e.agent_id and c.sim_day > e.sim_day]
            if not later and run.duration_days - e.sim_day >= DISENGAGE_DAYS:
                add("relationship_termination", e.sim_day, e.sim_window, [e.agent_id], [e.id],
                    f"end_relationship decision with no later initiation by that agent for ≥{DISENGAGE_DAYS} days",
                    0.9, "behavioral")
        for m in found.values():
            s.add(Milestone(run_id=run_id, dyad_id=run.dyad_id, detector_version=MILESTONE_DETECTOR_VERSION, **m))
        return len(found)
