"""Agent cognitive cycle (mixin for SimulationRunner).

perceive → retrieve memory → interpret → update state → goals → candidate actions →
evaluate (LLM ratings) → select (engine) → execute → record → reflect → consolidate.
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Any

from dyad.db.models import AgentStateSnapshot, DecisionLog, InstrumentResponse, RelationshipState, StateUpdate
from dyad.providers.base import LLMRequest, LLMResult
from dyad.rng import py_rng
from dyad.simulation import prompts
from dyad.simulation.actions import WINDOW_ACTIONS
from dyad.simulation.attachment import action_bias
from dyad.simulation.instruments import instruments_for, load_item_set, score
from dyad.simulation.selection import Selection, softmax_select
from dyad.simulation.state import StateChange, describe_state
from dyad.versions import AGENT_ARCHITECTURE_VERSION, INSTRUMENT_VERSION, MEMORY_ARCHITECTURE_VERSION, STATE_ENGINE_VERSION

if TYPE_CHECKING:  # pragma: no cover
    from dyad.simulation.runner import SimulationRunner as _Base
else:
    _Base = object


class CognitionMixin(_Base):
    # ---- LLM call plumbing -----------------------------------------------------------------
    def _call(self, role: str, purpose: str, user: str, hints: dict[str, Any], day: int, w: int,
              system: str | None = None) -> LLMResult:
        k = (day, w, role, purpose)
        self._counters[k] = self._counters.get(k, 0) + 1
        req = LLMRequest(
            purpose=purpose, system=system or self.ctx[role].system, user=user,
            call_key=f"{self.key_prefix}|d{day}|w{w}|{role}|{purpose}|{self._counters[k]}",
            prompt_version=f"{purpose}@{prompts.PROMPT_VERSIONS[purpose]}", structured=hints,
            run_id=self.run_id, experiment_id=self.experiment_id, agent_id=self.agent_ids[role],
            dyad_id=self.dyad_id, day=day, window=w)
        res = self.gw.call(req)
        self._flush_budget_warnings(day, w)
        return res

    def _record_state_changes(self, role: str, target: str, changes: list[StateChange], day: int, w: int,
                              cause_event_id: str | None) -> None:
        if not changes or not self.cfg.logging.log_state_changes:
            return
        aid = self.agent_ids[role]
        for c in changes:
            self.s.add(StateUpdate(run_id=self.run_id, agent_id=aid, target=target, sim_day=day, sim_window=w,
                                   variable=c.variable, previous=c.previous, proposed_signal=round(c.signal, 5),
                                   engine_delta=c.delta, new_value=c.new_value, rule_id=c.rule_id,
                                   confidence=c.confidence, interpretation=c.interpretation,
                                   evidence_event_ids=c.evidence or ([cause_event_id] if cause_event_id else [])))
        self.log("state_updated" if target == "state" else "relationship_updated", day, w, agent_role=role,
                 visibility="research_only", source="engine",
                 source_version=STATE_ENGINE_VERSION,
                 payload={"n_changes": len(changes), "rules": sorted({c.rule_id for c in changes}),
                          "vars": sorted({c.variable for c in changes})},
                 related=[cause_event_id] if cause_event_id else None)

    # ---- perception helpers ----------------------------------------------------------------
    def _thread(self, k: int, before_day: int | None = None) -> list[dict[str, Any]]:
        rows = self._recent_messages(k, before_day)
        out = []
        for m in rows:
            role = self.role_of[m.sender_agent_id]
            out.append({"speaker": self.first[role], "text": m.text, "when": f"day {m.sim_day} {self.clock.window_name(m.sim_window)}"})
        return out

    def _social_text(self, role: str, day: int, w: int) -> tuple[str, dict[str, Any]]:
        me = self.rt.agents[role]
        other = self.rt.other(role)
        pf = self.first[other]
        lines: list[str] = []
        hints: dict[str, Any] = {}
        now = self.clock.abs_window(day, w)
        pend = [p for p in self.rt.pending if p.recipient_role == role]
        if pend:
            age = now - min(p.sent_abs for p in pend)
            lines.append(f"Unanswered message(s) from {pf} (oldest sent {self._age_text(age)} ago): "
                         + " / ".join(f'"{p.text}"' for p in pend[-3:]))
            hints["pending_from_partner"] = True
            hints["pending_age_windows"] = age
        mine = [p for p in self.rt.pending if p.sender_role == role]
        if mine:
            age = now - max(p.sent_abs for p in mine)
            lines.append(f"Your last message to {pf} ({self._age_text(age)} ago) hasn't been answered yet.")
            hints["own_message_unanswered"] = True
            hints["ambiguity"] = age >= 3
        dsc = self._days_since_contact()
        if me.knows_partner and self.rt.last_contact_abs is not None:
            lines.append(f"Last exchange with {pf}: {self._age_text(now - self.rt.last_contact_abs)} ago.")
        hints["days_since_contact"] = dsc
        recent = [e for e in self.rt.episodes if e["day"] >= day - 7 and e["spontaneous"]]
        if recent:
            mine_n = sum(e["initiator"] == role for e in recent)
            lines.append(f"Of the {len(recent)} conversations started in the past week, you started {mine_n}.")
        if self.rt.agents[other].last_forum_post and self.rt.agents[other].last_forum_post["day"] >= day - 2:
            lines.append(f"{pf} recently posted publicly in the forum: \"{self.rt.agents[other].last_forum_post['text'][:240]}\"")
        if me.taking_space_until and me.taking_space_until >= day:
            lines.append(f"You decided to give yourself some space from {pf} until day {me.taking_space_until}.")
        if me.ended_relationship_day:
            lines.append(f"On day {me.ended_relationship_day} you decided to stop being in contact with {pf}.")
        inv = self._pending_invitation_for(role)
        if inv is not None:
            lines.append(f"{pf} invited you to: {inv.title} ({inv.kind}), proposed for day {inv.scheduled_day} "
                         f"{self.clock.window_name(inv.scheduled_window)}. You haven't answered yet.")
            hints["pending_invitation"] = True
        sched = self._scheduled_activity(day, w)
        if sched is not None:
            lines.append(f"You and {pf} agreed to do this now: {sched.title} ({sched.kind}).")
        if self._separated(role, day):
            lines.append("You're on your work trip with no personal connectivity.")
        return "\n".join(lines), hints

    def _age_text(self, windows: int) -> str:
        days, rem = divmod(max(0, windows), self.clock.n_windows)
        if days == 0:
            return "earlier today" if rem else "just now"
        return f"{days} day{'s' if days != 1 else ''}"

    def _events_text(self, role: str, day: int) -> str:
        evs = [e for e in self._events_today(day) if e.visibility == "public" or e.target_role == role]
        if not evs:
            return ""
        return "Today: " + " ".join(f"{e.title}: {e.description}" for e in evs)

    # ---- planning --------------------------------------------------------------------------
    def _plan_day(self, role: str, day: int) -> None:
        me = self.rt.agents[role]
        sched = self._routine_today(role, day)
        due = self.mem[role].due_prospective(day)
        pros = ("Things you intended to do: " + "; ".join(m.content for m in due)) if due else ""
        user = prompts.render(prompts.DAILY_PLAN, weekday=self.clock.weekday(day), day=day,
                              schedule=", ".join(f"{k}: {v}" for k, v in sched.items()),
                              events=self._events_text(role, day), prospective=pros,
                              state=" ".join(describe_state(me.state)), relationship=self.ctx[role].rel_text(me),
                              windows=", ".join(self.clock.windows), partner_first=self.first[self.rt.other(role)])
        res = self._call(role, "daily_plan", user, self.ctx[role].hints(self.rt, me, schedule=sched), day, 0)
        if res.success:
            me.plan = res.parsed
            self.log("daily_plan", day, 0, agent_role=role, visibility="agent_private", source="agent",
                     payload={"plan": res.parsed, "llm_call_id": res.call_id})
        else:
            me.plan = None
            self.log("daily_plan_missing", day, 0, agent_role=role, visibility="research_only",
                     payload={"error": res.error_category, "llm_call_id": res.call_id})

    def _plan_intention(self, role: str, w: int) -> str:
        plan = self.rt.agents[role].plan
        if not plan:
            return "no particular plan"
        wname = self.clock.window_name(w)
        for pw in plan.get("windows", []):
            if pw["window"] == wname:
                return f"{pw['intention']} ({pw['category']})"
        return "flexible"

    # ---- deliberation ----------------------------------------------------------------------
    def _deliberate(self, role: str, day: int, w: int, trigger: str, menu: list[str]) -> Selection:
        me = self.rt.agents[role]
        social, sh = self._social_text(role, day, w)
        query = f"{self.first[self.rt.other(role)]} {social} {self._plan_intention(role, w)}"
        mems = self.mem[role].retrieve(query, k=self.cfg.memory.retrieval_k, day=day, window=w, purpose="deliberation",
                                       reason=f"deliberation trigger={trigger}")
        thread = self._thread(4 if self.cfg.memory.enabled else self.cfg.memory.working_memory_turns) if me.knows_partner else []
        avail_txt = {"incoming_message": f"{self.first[self.rt.other(role)]} just messaged you.",
                     "scheduled_activity": "A shared activity you agreed to is scheduled now.",
                     "free_time": "You have some free time."}.get(trigger, "")
        user = prompts.render(prompts.DELIBERATION, time=self.ctx[role].time_text(day, w), availability=avail_txt,
                              plan=self._plan_intention(role, w), events=self._events_text(role, day), social=social,
                              relationship=self.ctx[role].rel_text(me), memories=self.ctx[role].mem_text(mems),
                              thread=self.ctx[role].thread_text(thread), state=" ".join(describe_state(me.state)),
                              menu=prompts.fmt_menu(menu))
        hints = self.ctx[role].hints(self.rt, me, menu=menu, trigger=trigger, **sh)
        res = self._call(role, "deliberation", user, hints, day, w)
        ratings: dict[str, float] = {}
        if res.success:
            for r in res.parsed["ratings"]:
                if r["action"] in menu:
                    ratings[r["action"]] = float(r["desirability"])
            missing = [a for a in menu if a not in ratings]
            if missing and len(missing) == len(menu):
                ratings = {}
        biases: dict[str, float] = {}
        if self.engine_attachment:
            bctx = {"own_message_unanswered": sh.get("own_message_unanswered", False),
                    "days_since_contact": sh.get("days_since_contact", 0)}
            biases = {a: action_bias(self.styles[role], self.params[role], a, bctx) for a in menu}
        rng = py_rng(self.run_seed, "select", day, w, role, trigger, self._counters.get((day, w, role, "deliberation"), 0))
        unrated = [a for a in menu if a not in ratings] if ratings else []
        sel = softmax_select(ratings, [a for a in menu if a in ratings] if ratings else menu, self.cfg.simulation.selection_temperature,
                             rng, biases)
        if not ratings and len(menu) > 1:
            sel = Selection(None, {}, None, "missing_llm_output")
        ev = self.log("decision" if sel.action else "decision_missing", day, w, agent_role=role,
                      visibility="agent_private", source="engine", source_version=AGENT_ARCHITECTURE_VERSION,
                      payload={"trigger": trigger, "selected": sel.action, "source": sel.source,
                               "probabilities": sel.probabilities, "unrated_options": unrated,
                               "llm_call_id": res.call_id})
        self.s.add(DecisionLog(run_id=self.run_id, agent_id=self.agent_ids[role], sim_day=day, sim_window=w,
                               trigger=trigger, interpretation=({k: v for k, v in res.parsed.items() if k != "ratings"}
                                                                if res.success else {"missing": res.error_category}),
                               candidates=res.parsed["ratings"] if res.success else [],
                               feasibility={"menu": menu, "all_actions": list(WINDOW_ACTIONS),
                                            "own_message_unanswered": bool(sh.get("own_message_unanswered"))},
                               engine_weights=biases, probabilities=sel.probabilities,
                               selected_action=sel.action or "missing", selection_source=sel.source,
                               rng_draw=sel.draw, llm_call_id=res.call_id, event_id=ev.id))
        return sel

    # ---- turn ------------------------------------------------------------------------------
    def _turn(self, role: str, turns: list[dict[str, Any]], situation: str, intent: str, day: int, w: int,
              activity_text: str, extra_hints: dict[str, Any]) -> dict[str, Any] | None:
        me = self.rt.agents[role]
        other = self.rt.other(role)
        if len(turns) <= 1:
            q = f"{self.first[other]} {situation} " + " ".join(t["text"] for t in turns[-2:])
            self._turn_mems[role] = self.mem[role].retrieve(q, k=self.cfg.memory.retrieval_k, day=day, window=w,
                                                            purpose="conversation", reason=f"conversation intent={intent}")
        mems = self._turn_mems.get(role, [])
        history = self._thread(self.cfg.memory.working_memory_turns if not self.cfg.memory.enabled else 4) if not turns else []
        transcript = self.ctx[role].transcript(history + turns) if history else self.ctx[role].transcript(turns)
        user = prompts.render(prompts.TURN, time=self.ctx[role].time_text(day, w), situation=situation,
                              activity=activity_text, relationship=self.ctx[role].rel_text(me),
                              memories=self.ctx[role].mem_text(mems), state=" ".join(describe_state(me.state)),
                              transcript=transcript, partner_first=self.first[other], first=self.first[role],
                              acts=prompts.ACT_LIST)
        partner_last = next((t["acts"] for t in reversed(turns) if t["role"] == other), [])
        hints = self.ctx[role].hints(self.rt, me, turn_index=sum(t["role"] == role for t in turns), intent=intent,
                                     partner_last_acts=partner_last, **extra_hints)
        res = self._call(role, "turn", user, hints, day, w)
        return res.parsed if res.success else None

    # ---- appraisal -------------------------------------------------------------------------
    def _appraise(self, role: str, turns: list[dict[str, Any]], day: int, w: int, extra: dict[str, Any]
                  ) -> dict[str, Any] | None:
        me = self.rt.agents[role]
        other = self.rt.other(role)
        user = prompts.render(prompts.APPRAISAL, time=self.ctx[role].time_text(day, w), partner_first=self.first[other],
                              n=len(turns), transcript=self.ctx[role].transcript(turns), first=self.first[role])
        hints = self.ctx[role].hints(
            self.rt, me, partner_turns=[t["text"] for t in turns if t["role"] == other],
            partner_acts_all=[a for t in turns if t["role"] == other for a in t["acts"]],
            own_acts_all=[a for t in turns if t["role"] == role for a in t["acts"]],
            partner_turn_count=sum(t["role"] == other for t in turns), **extra)
        res = self._call(role, "appraisal", user, hints, day, w)
        if not res.success:
            self.log("appraisal_missing", day, w, agent_role=role, visibility="research_only",
                     payload={"error": res.error_category, "llm_call_id": res.call_id})
            return None
        return res.parsed

    # ---- consolidation ---------------------------------------------------------------------
    def _consolidate(self, role: str, day: int) -> None:
        me = self.rt.agents[role]
        w = self.clock.n_windows - 1
        if not self.cfg.memory.enabled:
            return
        other = self.rt.other(role)
        notes = me.day_log or ["An uneventful day."]
        user = prompts.render(prompts.CONSOLIDATION, day=day, weekday=self.clock.weekday(day),
                              day_events="\n".join(f"- {n}" for n in notes), partner_first=self.first[other],
                              relationship_view=me.relationship_view or "(none yet)")
        res = self._call(role, "consolidation", user, self.ctx[role].hints(self.rt, me, day_notes=notes), day, w)
        if not res.success:
            self.log("consolidation_missing", day, w, agent_role=role, visibility="research_only",
                     payload={"error": res.error_category, "llm_call_id": res.call_id})
            return
        p = res.parsed
        ev = self.log("consolidation", day, w, agent_role=role, visibility="agent_private", source="agent",
                      source_version=MEMORY_ARCHITECTURE_VERSION,
                      payload={"reflection": p["reflection"], "self_insight": p["self_insight"],
                               "relationship_view": p["relationship_view"], "mood_note": p["mood_note"],
                               "llm_call_id": res.call_id})
        me.relationship_view = p["relationship_view"][:600]
        stored = 0
        for cand in p["memories"][:6]:
            due = day + cand["due_in_days"] if cand.get("due_in_days") is not None else None
            m, decision = self.mem[role].add_candidate(
                memory_type=cand["memory_type"], content=cand["content"], importance=cand["importance"],
                emotional_salience=cand["emotional_salience"], relationship_relevance=cand["relationship_relevance"],
                tags=cand["tags"], unresolved=cand["unresolved"], day=day, timestamp=self.clock.timestamp(day, w),
                source_event_ids=[ev.id, *me.day_event_ids[-10:]], due_day=due)
            if m is not None:
                stored += 1
                m.event_id = ev.id
            self.log("memory_candidate", day, w, agent_role=role, visibility="agent_private", source="engine",
                     source_version=MEMORY_ARCHITECTURE_VERSION,
                     payload={"type": cand["memory_type"], "content": cand["content"][:300], **decision})

    # ---- instruments -----------------------------------------------------------------------
    def _administer(self, occasion: str, day: int) -> None:
        if not self.cfg.instruments.enabled:
            return
        w = self.clock.n_windows - 1 if day > 0 else 0
        item_set = load_item_set(self.cfg.instruments.item_set)
        for role in ("A", "B"):
            me = self.rt.agents[role]
            pf = self.first[self.rt.other(role)]
            had_contact = me.last_sent_abs is not None or me.last_received_abs is not None
            paired = self.cfg.instruments.paired_history
            for name, inst in instruments_for(self.cfg.instruments.item_set, occasion).items():
                items = [{**it, "text": it["text"].replace("{partner}", pf), "scope": inst["scope"]}
                         for it in inst["items"]]
                template = prompts.INSTRUMENT.replace(
                    "Use a scale from 1 (strongly disagree) to 7 (strongly agree).",
                    inst.get("scale", "Use a scale from 1 (strongly disagree) to 7 (strongly agree)."))
                base = prompts.render(template, first=self.first[role],
                                      items="\n".join(f"{it['id']}: {it['text']}" for it in items))
                scores = {}
                for arm in (("persona", "grounded") if paired else ("legacy",)):
                    # Existing metrics use the unsuffixed primary (grounded in paired studies).
                    key = name + "_persona" if arm == "persona" else name
                    row = InstrumentResponse(run_id=self.run_id, agent_id=self.agent_ids[role], instrument=key,
                                             sim_day=day, items={}, scores={}, missing=True,
                                             reactive=self.cfg.instruments.reactive)
                    self.s.add(row)
                    if inst.get("requires_contact") and not had_contact:
                        row.items = {"reason": "no_contact"}
                        continue
                    user = base
                    hints = self.ctx[role].hints(self.rt, me, items=items)
                    if arm == "persona":
                        hints.update(rel={}, state={}, knows_partner=False)
                    if arm == "grounded":
                        ctx = self.ctx[role]
                        memories = self.mem[role].retrieve(pf, k=6, day=day, window=w, purpose="instrument",
                                                            reason="private survey", survey_partner=pf)
                        before = None
                        if self._separated(role, day):
                            before = self.rt.trip_start or self.cfg.simulation.probes.separation_reunion.start_day
                        history = [ctx.rel_text(me), ctx.mem_text(memories), ctx.thread_text(self._thread(4, before))]
                        user = "\n".join([*history, base])
                    res = self._call(role, "instrument", user, hints, day, w)
                    row.llm_call_id = res.call_id
                    if not res.success:
                        row.items = {"error": res.error_category}
                        continue
                    raw = res.parsed["answers"]
                    answers = {a["item_id"]: a["value"] for a in raw}
                    if len(raw) != len(answers) or set(answers) != {it["id"] for it in items}:
                        row.items = {"error": "invalid_item_set", "answers": raw}
                        continue
                    sc = score(inst, answers)
                    row.items, row.scores, row.missing = answers, sc, False
                    scores[arm] = sc
                    if arm != "persona" and name in ("relationship_evaluation", "partner_attachment"):
                        self.s.add(RelationshipState(run_id=self.run_id, perspective_agent_id=self.agent_ids[role],
                                                     channel="self_report", sim_day=day, sim_window=w,
                                                     dims={f"{name}.{k}": round((v - 1) / 6, 4) for k, v in sc.items()}))
                    self.log("instrument_administered", day, w, agent_role=role, source_version=INSTRUMENT_VERSION,
                             payload={"instrument": key, "arm": arm, "occasion": occasion, "item_set": item_set["name"],
                                      "validated": item_set.get("validated", False), "scores": sc, "llm_call_id": res.call_id})
                    if self.cfg.instruments.reactive:
                        me.day_log.append(f"You answered a questionnaire about {pf}: {sc}")
                if paired:
                    delta = ({k: round(v - scores["persona"][k], 4) for k, v in scores["grounded"].items()}
                             if len(scores) == 2 else None)
                    self.log("instrument_history_delta", day, w, agent_role=role, source_version=INSTRUMENT_VERSION,
                             payload={"instrument": name, "occasion": occasion, "delta": delta})

    def _snapshot(self, day: int, w: int) -> None:
        for role in ("A", "B"):
            me = self.rt.agents[role]
            self.s.add(AgentStateSnapshot(run_id=self.run_id, agent_id=self.agent_ids[role], sim_day=day,
                                          sim_window=w, state=dict(me.state)))
            self.s.add(RelationshipState(run_id=self.run_id, perspective_agent_id=self.agent_ids[role],
                                         channel="engine_subjective", sim_day=day, sim_window=w, dims=dict(me.rel)))
