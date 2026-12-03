"""Independent observer. Never influences agents (no agent-facing code path reads its tables).

Channel A — observable behaviour: per-episode message coding against a written codebook.
Channel B — agent self-reports: aggregated from non-reactive instruments (no LLM; see runner).
Channel C — independent inference: weekly relationship estimate from observable behaviour only,
            with evidence event ids, alternatives and uncertainty.
Blinding: the observer never receives condition codes, attachment labels/parameters, hypotheses,
private states, appraisals or memories.
"""
from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from dyad.db.base import new_id
from dyad.db.models import Activity, Conflict, Conversation, Message, ObserverEvaluation, RelationshipState
from dyad.providers.base import LLMRequest
from dyad.providers.gateway import Gateway
from dyad.simulation import prompts
from dyad.versions import OBSERVER_VERSION

FORBIDDEN_OBSERVER_TERMS = ("anxious", "avoidant", "secure", "attachment", "condition")


class Observer:
    def __init__(self, session: Session, gateway: Gateway, run_id: str, dyad_id: str, names: dict[str, str],
                 model_label: str, key_prefix: str):
        self.s = session
        self.gw = gateway
        self.run_id = run_id
        self.dyad_id = dyad_id
        self.names = names          # agent_id -> first name
        self.model_label = model_label
        self.key_prefix = key_prefix

    def code_conversation(self, conv: Conversation, day: int, window: int) -> ObserverEvaluation | None:
        msgs = list(self.s.scalars(select(Message).where(Message.conversation_id == conv.id)
                                   .order_by(Message.seq_in_conversation)))
        if not msgs:
            return None
        transcript = "\n".join(f"{i}: {self.names[m.sender_agent_id]}: {m.text}" for i, m in enumerate(msgs))
        req = LLMRequest(
            purpose="observer_coding", system=prompts.OBSERVER_SYSTEM,
            user=prompts.render(prompts.OBSERVER_CODING, transcript=transcript),
            call_key=f"{self.key_prefix}|d{day}|w{window}|OBS|coding|ep{conv.episode_index}",
            prompt_version=prompts.PROMPT_VERSIONS["observer_coding"], run_id=self.run_id, dyad_id=self.dyad_id,
            day=day, window=window,
            structured={"messages": [{"acts": m.self_tags, "text": m.text} for m in msgs]})
        res = self.gw.call(req)
        ev = ObserverEvaluation(id=new_id(), run_id=self.run_id, channel="A", target_type="conversation", target_id=conv.id,
                                sim_day=day, rubric_version=OBSERVER_VERSION, observer_model=self.model_label,
                                llm_call_id=res.call_id, evidence_event_ids=[m.event_id for m in msgs])
        if res.success and res.parsed:
            codes = res.parsed
            # map message_index -> message/event ids for evidence-linking
            for c in codes["messages"]:
                idx = c["message_index"]
                if 0 <= idx < len(msgs):
                    c["message_id"] = msgs[idx].id
                    c["event_id"] = msgs[idx].event_id
                    c["sender_agent_id"] = msgs[idx].sender_agent_id
            ev.codes = codes
            ev.conclusion = codes.get("episode_summary", "")
            ev.confidence = float(codes.get("confidence", 0.0))
        else:
            ev.codes = {"missing": True, "error": res.error_category}
            ev.conclusion = "MISSING: observer output unavailable"
        self.s.add(ev)
        return ev

    def weekly(self, day: int, window: int, agent_ids: tuple[str, str]) -> ObserverEvaluation | None:
        d0, d1 = max(1, day - 6), day
        convs = list(self.s.scalars(select(Conversation).where(Conversation.run_id == self.run_id,
                                                               Conversation.sim_day >= d0, Conversation.sim_day <= d1)))
        msgs = list(self.s.scalars(select(Message).where(Message.run_id == self.run_id, Message.sim_day >= d0,
                                                         Message.sim_day <= d1).order_by(Message.sim_day, Message.sim_window,
                                                                                         Message.seq_in_conversation)))
        a, b = agent_ids
        init = {a: 0, b: 0}
        for c in convs:
            if c.initiation_type in ("spontaneous", "first_contact", "activity_invite"):
                init[c.initiator_agent_id] = init.get(c.initiator_agent_id, 0) + 1
        sent = {a: sum(m.sender_agent_id == a for m in msgs), b: sum(m.sender_agent_id == b for m in msgs)}
        acts = list(self.s.scalars(select(Activity).where(Activity.run_id == self.run_id, Activity.proposed_day >= d0,
                                                          Activity.proposed_day <= d1)))
        confs = list(self.s.scalars(select(Conflict).where(Conflict.run_id == self.run_id, Conflict.opened_day >= d0,
                                                           Conflict.opened_day <= d1)))
        na, nb = self.names[a], self.names[b]
        lines = [f"Conversation episodes: {len(convs)}; messages sent: {na} {sent[a]}, {nb} {sent[b]}.",
                 f"Spontaneous initiations: {na} {init[a]}, {nb} {init[b]}.",
                 f"Activity proposals: {len(acts)} (completed {sum(x.status == 'completed' for x in acts)}, "
                 f"declined {sum(x.status == 'declined' for x in acts)}).",
                 f"Episodes with an appraised conflict opening: {len(confs)}."]
        step = max(1, len(msgs) // 8)
        excerpt = msgs[::step][:8]
        for m in excerpt:
            lines.append(f"[{m.event_id}] day {m.sim_day} {self.names[m.sender_agent_id]}: {m.text[:220]}")
        req = LLMRequest(
            purpose="observer_weekly", system=prompts.OBSERVER_SYSTEM,
            user=prompts.render(prompts.OBSERVER_WEEKLY, a=na, b=nb, d0=d0, d1=d1, summary="\n".join(lines)),
            call_key=f"{self.key_prefix}|d{day}|w{window}|OBS|weekly",
            prompt_version=prompts.PROMPT_VERSIONS["observer_weekly"], run_id=self.run_id, dyad_id=self.dyad_id,
            day=day, window=window,
            structured={"counts": {"messages": len(msgs), "init_a": init[a], "init_b": init[b],
                                   "conflicts": len(confs)}, "event_ids": [m.event_id for m in excerpt]})
        res = self.gw.call(req)
        allowed = {m.event_id for m in excerpt}
        ev = ObserverEvaluation(id=new_id(), run_id=self.run_id, channel="C", target_type="week", target_id=f"d{d0}-d{d1}",
                                sim_day=day, rubric_version=OBSERVER_VERSION, observer_model=self.model_label,
                                llm_call_id=res.call_id)
        if res.success and res.parsed:
            p = res.parsed
            cited = [e for e in p["evidence_event_ids"] if e in allowed]
            ev.codes = {"estimate": p["estimate"], "uncited_ids_dropped": len(p["evidence_event_ids"]) - len(cited),
                        "counts": {"episodes": len(convs), "messages": len(msgs)}}
            ev.conclusion = p["conclusion"] if cited or not msgs else p["conclusion"] + " [no valid evidence ids cited]"
            ev.evidence_event_ids = cited
            ev.confidence = float(p["confidence"])
            ev.alternatives = p["alternative_interpretations"]
            self.s.add(RelationshipState(run_id=self.run_id, perspective_agent_id=None, channel="observer",
                                         sim_day=day, sim_window=window, dims=p["estimate"],
                                         source_event_ids=cited))
        else:
            ev.codes = {"missing": True, "error": res.error_category}
            ev.conclusion = "MISSING: observer output unavailable"
        self.s.add(ev)
        return ev


def observer_prompt_is_blind(text: str) -> list[str]:
    low = text.lower()
    return [t for t in FORBIDDEN_OBSERVER_TERMS if t in low]
