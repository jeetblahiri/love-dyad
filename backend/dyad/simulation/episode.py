"""Conversation episodes, shared activities and independent actions (mixin for SimulationRunner).

Messaging is asynchronous: an initiator's message is answered synchronously only if the partner
is available in the same window *and* chooses to respond now; otherwise it stays pending and
response latency is measured in windows. Conversation length is bounded only by the time
window (max_turns_per_episode); agents end conversations themselves.
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Any

from sqlalchemy import select

from dyad.db.models import Activity, Conversation, Message
from dyad.rng import py_rng
from dyad.simulation.runtime import PendingMessage
from dyad.versions import AGENT_ARCHITECTURE_VERSION

if TYPE_CHECKING:  # pragma: no cover
    from dyad.simulation.runner import SimulationRunner as _Base
else:
    _Base = object

SPONTANEOUS_TYPES = ("spontaneous", "first_contact", "activity_invite")


class EpisodeMixin(_Base):
    # ---- activities ------------------------------------------------------------------------
    def _pending_invitation_for(self, role: str) -> Activity | None:
        aid = self.agent_ids[role]
        return self.s.scalars(select(Activity).where(Activity.run_id == self.run_id, Activity.recipient_id == aid,
                                                     Activity.status == "proposed")
                              .order_by(Activity.proposed_day.desc())).first()

    def _scheduled_activity(self, day: int, w: int) -> Activity | None:
        return self.s.scalars(select(Activity).where(Activity.run_id == self.run_id, Activity.status == "accepted",
                                                     Activity.scheduled_day == day, Activity.scheduled_window == w)).first()

    def _window_index(self, name: str) -> int:
        return self.clock.windows.index(name) if name in self.clock.windows else min(2, self.clock.n_windows - 1)

    def _create_invitation(self, role: str, inv: dict[str, Any], day: int, w: int, ev_id: str) -> None:
        other = self.rt.other(role)
        sd = day + max(0, int(inv["proposed_day_offset"]))
        sw = self._window_index(inv["proposed_window"])
        if (sd, sw) <= (day, w):
            sd = day + 1
        act = Activity(run_id=self.run_id, kind=inv["kind"][:48], title=inv["title"][:255],
                       proposer_id=self.agent_ids[role], recipient_id=self.agent_ids[other], proposed_day=day,
                       proposed_window=w, scheduled_day=sd, scheduled_window=sw, status="proposed",
                       source_event_ids=[ev_id])
        self.s.add(act)
        self.s.flush()
        self.log("invitation_proposed", day, w, agent_role=role, visibility="public", source="agent",
                 payload={"activity_id": act.id, "kind": act.kind, "title": act.title, "scheduled_day": sd,
                          "scheduled_window": sw}, related=[ev_id])

    def _respond_invitation(self, role: str, response: str, day: int, w: int, ev_id: str | None) -> None:
        act = self._pending_invitation_for(role)
        if act is None:
            return
        act.status = {"accept": "accepted", "decline": "declined", "postpone": "postponed"}[response]
        if act.status == "accepted":
            self._trigger_trip(day, w, "accepted_invitation")
        act.source_event_ids = [*act.source_event_ids, *([ev_id] if ev_id else [])]
        if act.status == "accepted" and (act.scheduled_day, act.scheduled_window) <= (day, w):
            act.scheduled_day = day + 1
        self.log("invitation_response", day, w, agent_role=role, visibility="public", source="agent",
                 payload={"activity_id": act.id, "response": act.status}, related=[ev_id] if ev_id else None)

    # ---- messages --------------------------------------------------------------------------
    def _recent_messages(self, k: int, before_day: int | None = None) -> list[Message]:
        rows = list(self.s.scalars(select(Message).join(Conversation, Message.conversation_id == Conversation.id)
                                   .where(Message.run_id == self.run_id, True if before_day is None else Message.sim_day < before_day)
                                   .order_by(Conversation.episode_index.desc(),
                                             Message.seq_in_conversation.desc()).limit(k)))
        return list(reversed(rows))

    def _mark_read(self, reader: str, day: int, w: int, replied: bool) -> list[int]:
        """Mark messages pending for `reader` as read. Replied messages leave the pending queue;
        read-but-unanswered messages stay pending (the reader may still answer later)."""
        now = self.clock.abs_window(day, w)
        latencies: list[int] = []
        remaining = []
        for p in self.rt.pending:
            if p.recipient_role != reader:
                remaining.append(p)
                continue
            msg = self.s.get(Message, p.message_id)
            if msg is not None and msg.read_day is None:
                msg.read_day, msg.read_window = day, w
            if replied:
                if msg is not None:
                    msg.latency_windows = now - p.sent_abs
                latencies.append(now - p.sent_abs)
            else:
                remaining.append(p)
        self.rt.pending = remaining
        me = self.rt.agents[reader]
        me.knows_partner = True
        if latencies or not replied:
            me.last_received_abs = now
        return latencies

    # ---- episode ---------------------------------------------------------------------------
    def _episode(self, initiator: str, day: int, w: int, initiation_type: str, intent: str,
                 activity: Activity | None = None) -> None:
        responder = self.rt.other(initiator)
        self.rt.episode_counter += 1
        conv = Conversation(run_id=self.run_id, episode_index=self.rt.episode_counter,
                            initiator_agent_id=self.agent_ids[initiator], responder_agent_id=self.agent_ids[responder],
                            initiation_type=initiation_type, activity_id=activity.id if activity else None,
                            sim_day=day, sim_window=w, context={"intent": intent})
        self.s.add(conv)
        self.s.flush()
        start = self.log("conversation_started", day, w, agent_role=initiator, visibility="public", source="engine",
                         source_version=AGENT_ARCHITECTURE_VERSION,
                         payload={"conversation_id": conv.id, "initiation_type": initiation_type, "intent": intent,
                                  "activity_id": conv.activity_id})
        conv.start_event_id = start.id
        self._mark_engaged(initiator, day, w)
        if activity is not None:
            self._mark_engaged(responder, day, w)
        reply_latencies: list[int] = []
        if initiation_type == "reply_to_pending":
            reply_latencies = self._mark_read(initiator, day, w, replied=True)
        turns: list[dict[str, Any]] = []
        joined = {initiator} if initiation_type not in ("activity",) else {initiator, responder}
        speaker = initiator
        reason, ended_by = "time_window_elapsed", None
        pf = {r: self.first[self.rt.other(r)] for r in ("A", "B")}
        situations = {
            "first_contact": f"You decided to message {pf[initiator]} for the first time after seeing their forum post.",
            "initiate": f"You decided to reach out to {pf[initiator]}.",
            "invite": f"You decided to message {pf[initiator]} and propose doing something together.",
            "reply": f"You're replying to {pf[initiator]}'s message.",
            "accept": f"You're answering {pf[initiator]}'s invitation; you decided to accept.",
            "decline": f"You're answering {pf[initiator]}'s invitation; you decided to decline.",
            "postpone": f"You're answering {pf[initiator]}'s invitation; you'd like to do it another time.",
            "end": f"You've decided to stop being in contact with {pf[initiator]}. Write whatever final message (if any) you'd send.",
            "activity": "You're doing the activity you agreed on together.",
        }
        activity_text = (f"Shared activity: {activity.title} ({activity.kind})." if activity else "")
        while len(turns) < self.cfg.simulation.max_turns_per_episode:
            if turns:
                situation = f"You're in a conversation with {pf[speaker]}."
                if speaker == responder and len([t for t in turns if t["role"] == responder]) == 0:
                    situation = f"{pf[speaker]} just messaged you and you decided to reply now."
            else:
                situation = situations.get(intent, situations["initiate"])
            extra = {"pending_invitation": self._pending_invitation_for(speaker) is not None}
            if intent in ("accept", "decline", "postpone") and speaker == initiator and not turns:
                extra["pending_invitation"] = True
            out = self._turn(speaker, turns, situation, intent if not turns else "continue", day, w, activity_text, extra)
            if out is None:
                reason, ended_by = "llm_failure", self.agent_ids[speaker]
                self.log("turn_missing", day, w, agent_role=speaker, visibility="research_only",
                         payload={"conversation_id": conv.id})
                break
            text = out["message"].strip()
            ev_id = None
            if text:
                ev = self.log("message", day, w, agent_role=speaker, visibility="public", source="agent",
                              payload={"conversation_id": conv.id, "text": text, "self_tags": out["acts"],
                                       "wants_to_continue": out["wants_to_continue"]}, related=[start.id])
                ev_id = ev.id
                msg = Message(run_id=self.run_id, conversation_id=conv.id, sender_agent_id=self.agent_ids[speaker],
                              recipient_agent_id=self.agent_ids[self.rt.other(speaker)], seq_in_conversation=len(turns),
                              text=text, self_tags=out["acts"], sim_day=day, sim_window=w,
                              sim_timestamp=self.clock.timestamp(day, w), event_id=ev.id)
                self.s.add(msg)
                self.s.flush()
                turns.append({"role": speaker, "speaker": self.first[speaker], "text": text, "acts": out["acts"],
                              "message_id": msg.id, "event_id": ev.id})
                self.rt.agents[speaker].last_sent_abs = self.clock.abs_window(day, w)
                self.rt.agents[speaker].knows_partner = True
            if out.get("invitation") and ev_id:
                self._create_invitation(speaker, out["invitation"], day, w, ev_id)
            resp = out.get("invitation_response")
            if resp is None and speaker == initiator and not turns[:-1] and intent in ("accept", "decline", "postpone"):
                resp = intent  # the agent's own selected window action (engine applies it; logged as such)
            if resp:
                self._respond_invitation(speaker, resp, day, w, ev_id)
            if not out["wants_to_continue"]:
                reason, ended_by = "ended_by_agent", self.agent_ids[speaker]
                break
            other = self.rt.other(speaker)
            if other not in joined:
                if not self._reachable(other, day, w):
                    reason = "no_reply_yet"
                    break
                already_acted = self._has_acted(other, day, w)
                sel = self._deliberate(other, day, w, "incoming_message", self._menu(other, day, w, incoming=True))
                self._mark_acted(other, day, w)
                if sel.action != "respond_to_partner":
                    reason = "no_reply_yet"
                    if not already_acted or sel.action in ("respond_later", "do_not_respond"):
                        self._after_no_reply(other, sel.action, day, w)
                    break
                joined.add(other)
                self._mark_engaged(other, day, w)
                self._mark_read(other, day, w, replied=True)
            speaker = other

        # unanswered messages become pending for the recipient (asynchronous messaging)
        if responder not in joined and turns:
            for t in turns:
                self.rt.pending.append(PendingMessage(t["message_id"], conv.id, t["role"], responder, t["text"],
                                                      t["acts"], self.clock.abs_window(day, w), t["event_id"]))
        if len({t["role"] for t in turns}) == 2:
            self.rt.reciprocal_episodes += 1
            if self.rt.reciprocal_episodes == 3:
                self._trigger_trip(day, w, "third_reciprocal_episode")
        conv.n_turns = len(turns)
        conv.synchronous = len(joined) == 2
        conv.termination_reason = reason
        conv.ended_by_agent_id = ended_by
        end = self.log("conversation_ended", day, w, agent_role=initiator, visibility="public", source="engine",
                       payload={"conversation_id": conv.id, "n_turns": len(turns), "reason": reason,
                                "ended_by": ended_by, "synchronous": conv.synchronous}, related=[start.id])
        conv.end_event_id = end.id
        spontaneous = initiation_type in SPONTANEOUS_TYPES
        self.rt.episodes.append({"day": day, "abs": self.clock.abs_window(day, w), "initiator": initiator,
                                 "spontaneous": spontaneous, "type": initiation_type})
        self.rt.episodes = self.rt.episodes[-60:]
        if turns:
            self.rt.last_contact_abs = self.clock.abs_window(day, w)
            self.rt.contact_today = True
            for t in turns:
                recipient = self.rt.other(t["role"])
                if recipient in joined:
                    self.rt.agents[recipient].last_received_abs = self.clock.abs_window(day, w)
        self._post_episode(conv, turns, joined, initiator, day, w, activity, reply_latencies, start.id)

    def _post_episode(self, conv: Conversation, turns: list[dict[str, Any]], joined: set[str], initiator: str,
                      day: int, w: int, activity: Activity | None, reply_latencies: list[int], start_id: str) -> None:
        ev_ids = [t["event_id"] for t in turns]
        for role in sorted(joined):
            n = sum(t["role"] == role for t in turns)
            if n:
                self._record_state_changes(role, "state", self.state_eng[role].conversation_cost(self.rt.agents[role].state, n, ev_ids[:3]),
                                           day, w, start_id)
        if turns and self.observer is not None:
            ev = self.observer.code_conversation(conv, day, w)
            if ev is not None:
                self.log("observer_coding", day, w, visibility="observer_only", source="observer",
                         payload={"evaluation_id": ev.id, "conversation_id": conv.id}, related=[start_id])
        # replier latency observed by the original sender
        if reply_latencies:
            sender = self.rt.other(initiator)
            ch = self.rel_eng[sender].observe_latency(self.rt.agents[sender].rel, max(reply_latencies), ev_ids[:2])
            self._record_state_changes(sender, "relationship", ch, day, w, start_id)
        pfirst = {r: self.first[self.rt.other(r)] for r in ("A", "B")}
        if activity is not None and turns and activity.status == "accepted":
            # both agents attended (activity episodes start with both joined) → the plan was carried out
            activity.status = "completed"
            activity.conversation_id = conv.id
            self.log("activity_completed", day, w, visibility="public", payload={"activity_id": activity.id}, related=[start_id])
            for role in ("A", "B"):
                self._record_state_changes(role, "relationship", self.rel_eng[role].plan_outcome(self.rt.agents[role].rel, True, [start_id]),
                                           day, w, start_id)
        if len(joined) < 2 or len(turns) < 2:
            if turns:
                self.rt.agents[initiator].day_log.append(f"Sent {pfirst[initiator]} a message; no reply yet: \"{turns[0]['text'][:160]}\"")
                self.rt.agents[initiator].day_event_ids.extend(ev_ids[:3])
            return
        appraisals: dict[str, dict] = {}
        acts = {r: {a for t in turns if t["role"] == r for a in t["acts"]} for r in ("A", "B")}
        recent = [e for e in self.rt.episodes if e["day"] >= day - 7 and e["spontaneous"]]
        for role in ("A", "B"):
            if role not in joined:
                continue
            other = self.rt.other(role)
            share = (sum(e["initiator"] == other for e in recent) / len(recent)) if recent else None
            a = self._appraise(role, turns, day, w, {"partner_latency_windows": max(reply_latencies) if reply_latencies and role != initiator else 0})
            if a is None:
                continue
            appraisals[self.agent_ids[role]] = a
            me = self.rt.agents[role]
            aev = self.log("appraisal", day, w, agent_role=role, visibility="agent_private", source="agent",
                           payload={"conversation_id": conv.id, **{k: v for k, v in a.items()}}, related=[start_id])
            self._record_state_changes(role, "state", self.state_eng[role].apply_appraisal(me.state, a, [aev.id]), day, w, aev.id)
            ch = self.rel_eng[role].apply_episode(me.rel, a, own_acts=acts[role], partner_acts=acts[other],
                                                  partner_initiation_share=share,
                                                  activity_completed=activity is not None, evidence=[aev.id])
            self._record_state_changes(role, "relationship", ch, day, w, aev.id)
            me.last_episode_summary = a["summary"][:400]
            me.day_log.append(f"Conversation with {pfirst[role]} ({len(turns)} messages): {a['summary'][:240]}")
            me.day_event_ids.extend([aev.id, *ev_ids[:3]])
            for fact in a["learned_about_partner"][:3]:
                m, dec = self.mem[role].add_candidate(memory_type="semantic", content=fact, importance=0.55,
                                                      emotional_salience=0.2, relationship_relevance=0.8, tags=["partner_fact"],
                                                      unresolved=False, day=day, timestamp=self.clock.timestamp(day, w),
                                                      source_event_ids=[aev.id], entities=[pfirst[role]])
                self.log("memory_candidate", day, w, agent_role=role, visibility="agent_private",
                         payload={"type": "semantic", "content": fact[:200], **dec})
            for it in a["intentions"][:2]:
                m, dec = self.mem[role].add_candidate(memory_type="prospective", content=it["content"], importance=0.5,
                                                      emotional_salience=0.2, relationship_relevance=0.6, tags=["intention"],
                                                      unresolved=False, day=day, timestamp=self.clock.timestamp(day, w),
                                                      source_event_ids=[aev.id], due_day=day + it["due_in_days"])
                self.log("memory_candidate", day, w, agent_role=role, visibility="agent_private",
                         payload={"type": "prospective", "content": it["content"][:200], **dec})
        if appraisals:
            changes = self.conflicts.process_episode(day=day, window=w, episode_event_ids=ev_ids, first_event_id=ev_ids[0],
                                                     acts_by_agent={self.agent_ids[r]: acts[r] for r in sorted(joined)},
                                                     appraisals=appraisals)
            for c in changes:
                self.log(f"conflict_{c['type']}", day, w, visibility="research_only", source="engine", payload=c,
                         related=ev_ids[:3])
        if activity is not None:
            activity.experience = {aid: {k: a[k] for k in ("enjoyment", "valence", "summary")} for aid, a in appraisals.items()}

    # ---- non-conversational outcomes -------------------------------------------------------
    def _after_no_reply(self, role: str, action: str | None, day: int, w: int) -> None:
        if action in ("respond_later", "do_not_respond"):
            self._mark_read(role, day, w, replied=False)
            self.log("message_deferred", day, w, agent_role=role, visibility="agent_private",
                     payload={"decision": action})
            self.rt.agents[role].day_log.append(
                f"Got a message from {self.first[self.rt.other(role)]} and decided: {action.replace('_', ' ')}.")
        elif action is not None:
            self._execute_independent(role, action, day, w)

    def _execute_independent(self, role: str, action: str, day: int, w: int) -> None:
        me = self.rt.agents[role]
        rng = py_rng(self.run_seed, "outcome", day, w, role, action)
        valence = round(max(-1.0, min(1.0, rng.gauss(0.25 if action != "do_nothing" else 0.0, 0.3))), 3)
        detail = ""
        if action == "pursue_personal_goal":
            goals = self.profiles[role].goals["short_term"] + self.profiles[role].goals["long_term"]
            g = goals[rng.randrange(len(goals))]
            prog = round(me.goal_progress.get(g["id"], 0.0) + rng.uniform(0.05, 0.2), 3)
            me.goal_progress[g["id"]] = prog
            detail = f"worked on your goal \"{g['text']}\" ({'it went well' if valence > 0.2 else 'slow progress' if valence > -0.2 else 'it was frustrating'})"
            if prog >= 1.0 and g["id"] not in me.goal_progress.get("_completed", []):
                self.log("goal_completed", day, w, agent_role=role, visibility="agent_private", payload={"goal": g["text"]})
                detail += " — and you completed it"
        elif action == "pursue_hobby":
            h = self.profiles[role].biography["hobbies"][rng.randrange(3)]
            detail = f"spent time on {h} ({'enjoyable' if valence > 0 else 'meh'})"
        elif action == "socialize_with_others":
            self._mark_engaged(role, day, w)
            npc = self.profiles[role].biography["social_network"][rng.randrange(4)]
            detail = f"spent time with {npc['name']} ({npc['relation']})"
        elif action == "community_participation":
            detail = self._community(role, day, w)
        elif action == "rest":
            detail = "rested"
        elif action == "do_nothing":
            detail = "didn't do anything in particular"
        elif action == "take_space":
            me.taking_space_until = day + 2
            detail = f"decided to keep some distance from {self.first[self.rt.other(role)]} for a couple of days"
        elif action == "skip_shared_activity":
            detail = "skipped the planned activity"
        ev = self.log("independent_activity", day, w, agent_role=role, visibility="agent_private", source="engine",
                      payload={"action": action, "detail": detail, "outcome_valence": valence})
        self._record_state_changes(role, "state", self.state_eng[role].independent_activity(me.state, action, valence, [ev.id]),
                                   day, w, ev.id)
        if action not in ("do_nothing", "rest"):
            me.day_log.append(f"{self.clock.window_name(w).capitalize()}: you {detail}.")
            me.day_event_ids.append(ev.id)

    def _community(self, role: str, day: int, w: int) -> str:
        evs = [e for e in self.schedule.get(day, []) if e.category in ("community", "forum_topic")]
        comm = next((e for e in evs if e.category == "community" and e.window == w), None)
        if comm is not None:
            self._co_attendance.setdefault((day, w, comm.key), set()).add(role)
            return f"attended the community event \"{comm.title}\""
        topic = next((e for e in evs if e.category == "forum_topic"), None)
        if topic is None:
            return "browsed the forum"
        self._forum_post(role, topic.description, day, w)
        return f"posted in the forum about \"{topic.description}\""
