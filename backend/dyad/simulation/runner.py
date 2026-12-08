"""SimulationRunner: executes one dyad run, window by window, crash-safe.

Atomicity: every simulated window runs in one DB transaction that also writes the checkpoint.
A crash mid-window rolls back that window only; resuming re-executes it, and LLM responses
already paid for are served from the gateway cache (same deterministic call keys).
"""
from __future__ import annotations

import logging
import time
import traceback
from typing import Any, Callable

from sqlalchemy import select

from dyad.config import ExperimentConfig
from dyad.db.base import get_sessionmaker, session_scope, utcnow
from dyad.db.models import Agent, Checkpoint, Dyad, Experiment, Run
from dyad.eventlog import GENESIS, EventLogger
from dyad.providers.base import BudgetExceeded, CircuitOpen
from dyad.providers.gateway import Gateway, make_provider, recover_ledger
from dyad.rng import derive_seed
from dyad.simulation import prompts
from dyad.simulation.clock import SimClock
from dyad.simulation.cognition import CognitionMixin
from dyad.simulation.conflict import ConflictTracker
from dyad.simulation.context import AgentContext, AgentProfile
from dyad.simulation.episode import EpisodeMixin
from dyad.simulation.memory import MemoryStore
from dyad.simulation.observer import Observer
from dyad.simulation.relationship import RelationshipEngine, initial_relationship
from dyad.simulation.runtime import AgentRuntime, RuntimeState
from dyad.simulation.state import StateEngine
from dyad.simulation.world import (WorldEvent, individual_schedule, is_separated, matched_schedule,
                                   separation_probe)
from dyad.versions import SIMULATION_ENGINE_VERSION

log = logging.getLogger("dyad.runner")


class RunControl:
    """Cooperative control flags checked at every window boundary."""

    def __init__(self) -> None:
        self.requested: str | None = None   # pause | stop

    def request(self, action: str) -> None:
        self.requested = action


class SimulationRunner(CognitionMixin, EpisodeMixin):
    def __init__(self, run_id: str, control: RunControl | None = None, sleeper: Callable[[float], None] = time.sleep,
                 fail_after_windows: int | None = None):
        self.run_id = run_id
        self.control = control or RunControl()
        self.sleeper = sleeper
        self._fail_after = fail_after_windows  # test hook: simulate a crash
        self._windows_done = 0
        self._load()

    # ---- setup -----------------------------------------------------------------------------
    def _load(self) -> None:
        with session_scope() as s:
            run = s.get(Run, self.run_id)
            if run is None:
                raise ValueError(f"run {self.run_id} not found")
            dyad = s.get(Dyad, run.dyad_id)
            exp = s.get(Experiment, run.experiment_id)
            agents = list(s.scalars(select(Agent).where(Agent.dyad_id == dyad.id).order_by(Agent.role)))
            self.cfg = ExperimentConfig.model_validate(exp.config)
            self.experiment_id = exp.id
            self.exp_seed = self.cfg.experiment.seed
            self.dyad_id = dyad.id
            self.run_seed = run.seed
            self.duration = run.duration_days
            self.probe_role = dyad.probe_target_role
            self.persona_pair_id = dyad.persona_pair_id
            self.replay_of = run.replay_of_run_id
            self.run_budget_override = run.budget_override_usd
            self.profiles: dict[str, AgentProfile] = {}
            for a in agents:
                self.profiles[a.role] = AgentProfile(a.id, a.role, a.name, a.biography["first_name"], a.attachment_style,
                                                     a.attachment_params, a.personality, a.biography, a.routine,
                                                     a.goals, a.attachment_prompt_variant)
        self.agent_ids = {r: p.agent_id for r, p in self.profiles.items()}
        self.role_of = {p.agent_id: r for r, p in self.profiles.items()}
        self.first = {r: p.first for r, p in self.profiles.items()}
        self.styles = {r: p.style for r, p in self.profiles.items()}
        self.params = {r: p.params for r, p in self.profiles.items()}
        self.clock = SimClock(tuple(self.cfg.simulation.windows))
        self.engine_attachment = self.cfg.attachment.channel in ("engine", "both")
        self.ctx = {r: AgentContext(self.profiles[r], self.profiles[self._o(r)].name, self.first[self._o(r)], self.cfg,
                                    self.clock) for r in ("A", "B")}
        self.state_eng = {r: StateEngine(self.profiles[r].personality, self.styles[r], self.params[r],
                                         engine_attachment=self.engine_attachment, gain=self.cfg.state.gain,
                                         homeostasis=self.cfg.state.homeostasis_rate) for r in ("A", "B")}
        self.rel_eng = {r: RelationshipEngine(self.styles[r], self.params[r], engine_attachment=self.engine_attachment,
                                              gain=self.cfg.state.gain) for r in ("A", "B")}
        self.key_prefix = self.run_id
        replay_source = None
        llm = self.cfg.llm
        if self.replay_of:
            llm = llm.model_copy(update={"provider": "replay"})
            replay_source = (self.replay_of, self.replay_of, self.run_id)
        provider = make_provider(llm, replay_source=replay_source, seed=derive_seed(self.run_seed, "mock_agent"))
        self.gw = Gateway(provider, llm, self.cfg.budget, self.experiment_id, self.run_budget_override,
                          sleeper=self.sleeper)
        obs_llm = self.cfg.observer_llm_config if not self.replay_of else llm
        obs_provider = make_provider(obs_llm, replay_source=replay_source, seed=derive_seed(self.run_seed, "mock_observer"))
        self.obs_gw = Gateway(obs_provider, obs_llm, self.cfg.budget, self.experiment_id, self.run_budget_override,
                              sleeper=self.sleeper)
        self.schedule = self._build_schedule()
        self._co_attendance: dict[tuple, set[str]] = {}

    @staticmethod
    def _o(role: str) -> str:
        return "B" if role == "A" else "A"

    def _build_schedule(self) -> dict[int, list[WorldEvent]]:
        n = self.clock.n_windows
        evs = matched_schedule(self.exp_seed, self.duration, n, self.cfg.agents.topic_pool,
                               self.cfg.simulation.community_events)
        for role in ("A", "B"):
            evs += individual_schedule(self.exp_seed, self.persona_pair_id, role, self.duration, n)
        probe = self.cfg.simulation.probes.separation_reunion
        if probe.enabled and self.probe_role and probe.trigger == "fixed":
            evs += separation_probe(self.probe_role, probe.start_day, probe.duration_days, self.duration)
        by_day: dict[int, list[WorldEvent]] = {}
        for e in evs:
            by_day.setdefault(e.day, []).append(e)
        for d in by_day:
            by_day[d].sort(key=lambda e: (e.window, e.key))
        return by_day

    def _new_runtime(self) -> RuntimeState:
        agents = {}
        for r in ("A", "B"):
            agents[r] = AgentRuntime(agent_id=self.agent_ids[r], role=r, state=self.state_eng[r].initial(),
                                     rel=initial_relationship(self.profiles[r].personality))
        return RuntimeState(day=0, window=0, seq=0, last_hash=GENESIS, agents=agents)

    def _restore(self) -> RuntimeState | None:
        with session_scope() as s:
            cp = s.scalars(select(Checkpoint).where(Checkpoint.run_id == self.run_id)
                           .order_by(Checkpoint.sim_day.desc(), Checkpoint.sim_window.desc(),
                                     Checkpoint.created_at.desc())).first()
            return RuntimeState.from_json(cp.state) if cp else None

    # ---- logging ---------------------------------------------------------------------------
    def log(self, event_type: str, day: int, w: int, *, agent_role: str | None = None, payload: dict | None = None,
            visibility: str = "research_only", source: str = "engine", source_version: str = SIMULATION_ENGINE_VERSION,
            related: list[str] | None = None):
        return self.logger.log(event_type, day=day, window=w, timestamp=self.clock.timestamp(max(day, 1), w),
                               payload=payload or {}, agent_id=self.agent_ids.get(agent_role) if agent_role else None,
                               source=source, source_version=source_version, related=related, visibility=visibility)

    def _flush_budget_warnings(self, day: int, w: int) -> None:
        for gw in (self.gw, self.obs_gw):
            while gw.warnings:
                msg = gw.warnings.pop(0)
                if msg not in self._warned:
                    self._warned.add(msg)
                    self.log("budget_warning", day, w, payload={"message": msg})

    # ---- availability & menus --------------------------------------------------------------
    def _routine_today(self, role: str, day: int) -> dict[str, str]:
        week = self.profiles[role].routine["week"][str(self.clock.weekday_index(day))]
        return {w: week.get(w, "free") for w in self.clock.windows}

    def _separated(self, role: str, day: int) -> bool:
        p = self.cfg.simulation.probes.separation_reunion
        start = self.rt.trip_start if p.trigger == "engagement" else p.start_day
        return start is not None and is_separated(self.probe_role, role, day, start, p.duration_days, p.enabled)

    def _trigger_trip(self, day: int, w: int, reason: str) -> None:
        p = self.cfg.simulation.probes.separation_reunion
        if not (p.enabled and self.probe_role and p.trigger == "engagement") or self.rt.trip_start is not None:
            return
        self.rt.trip_start = day + 1
        self.log("trip_triggered", day, w, payload={"reason": reason, "start_day": day + 1,
                                                    "return_day": day + 1 + p.duration_days})
        notice = self._trip_events()[0]
        ev = self.log("probe_event", day, w, agent_role=self.probe_role, visibility="agent_private",
                      payload={**notice.to_dict(), "window": w})
        me = self.rt.agents[self.probe_role]
        me.day_log.append(notice.description)
        me.day_event_ids.append(ev.id)

    def _trip_events(self):
        if self.rt.trip_start is None:
            return []
        p = self.cfg.simulation.probes.separation_reunion
        start = self.rt.trip_start
        return separation_probe(self.probe_role, start, p.duration_days, start + p.duration_days)

    def _events_today(self, day):
        # Derived from checkpoint state so rollback and resume cannot reschedule the trip.
        return [*self.schedule.get(day, []), *(e for e in self._trip_events() if e.day == day)]

    def _availability(self, role: str, day: int, w: int) -> tuple[bool, str]:
        if self._separated(role, day):
            return False, "away_on_work_trip"
        wname = self.clock.window_name(w)
        cat = self._routine_today(role, day)[wname]
        if cat == "work":
            return False, "work"
        if cat == "rest" and wname == "night":
            return False, "asleep"
        for e in self.schedule.get(day, []):
            if e.category == "life" and e.target_role == role and e.busy and e.window == w:
                return False, e.kind
        return True, cat

    def _mark_acted(self, role: str, day: int, w: int) -> None:
        self.rt.agents[role].acted_windows = [*self.rt.agents[role].acted_windows[-8:], self.clock.abs_window(day, w)]

    def _has_acted(self, role: str, day: int, w: int) -> bool:
        return self.clock.abs_window(day, w) in self.rt.agents[role].acted_windows

    def _can_act_now(self, role: str, day: int, w: int) -> bool:
        return self._availability(role, day, w)[0] and not self._has_acted(role, day, w)

    def _mark_engaged(self, role: str, day: int, w: int) -> None:
        self.rt.agents[role].engaged_windows = [*self.rt.agents[role].engaged_windows[-8:], self.clock.abs_window(day, w)]

    def _reachable(self, role: str, day: int, w: int) -> bool:
        """Free (not working/asleep/away) and not already in a conversation or with other people this window.
        An agent busy with a solo activity can still notice and answer a message (its own choice)."""
        return self._availability(role, day, w)[0] and self.clock.abs_window(day, w) not in self.rt.agents[role].engaged_windows

    def _days_since_contact(self) -> int:
        if self.rt.last_contact_abs is None:
            return 0
        return (self.clock.abs_window(self.rt.day, self.rt.window) - self.rt.last_contact_abs) // self.clock.n_windows

    def _menu(self, role: str, day: int, w: int, incoming: bool = False) -> list[str]:
        me = self.rt.agents[role]
        menu = ["pursue_personal_goal", "pursue_hobby", "socialize_with_others", "community_participation", "rest",
                "do_nothing"]
        pending = any(p.recipient_role == role for p in self.rt.pending)
        if incoming and self._has_acted(role, day, w):
            return ["respond_to_partner", "respond_later", "do_not_respond"]
        if pending or incoming:
            menu = ["respond_to_partner", "respond_later", "do_not_respond"] + menu
        elif me.knows_partner and self.cfg.simulation.autonomous_initiation:
            first = "initiate_conversation"
            menu = [first, "invite_activity"] + menu
        if me.knows_partner and not incoming:
            contact = pending or me.last_sent_abs is not None or me.last_received_abs is not None
            if contact and day > (me.taking_space_until or 0):
                menu.append("take_space")
            if self.cfg.simulation.allow_relationship_termination and self.rt.episodes and not me.ended_relationship_day:
                menu.append("end_relationship")
        if self._pending_invitation_for(role) is not None and not incoming:
            opts = ["accept_invitation", "decline_invitation", "postpone_invitation"]
            if not self.cfg.simulation.allow_declining_activities:
                opts = ["accept_invitation", "postpone_invitation"]
            menu = opts + menu
        if self._scheduled_activity(day, w) is not None and not incoming:
            menu = ["attend_shared_activity", "skip_shared_activity"] + menu
        return list(dict.fromkeys(menu))

    # ---- execution -------------------------------------------------------------------------
    def _execute(self, role: str, action: str | None, day: int, w: int, trigger: str) -> None:
        if action is None:
            return
        first_contact = not self.rt.first_contact_done
        if action in ("initiate_conversation", "invite_activity"):
            itype = "first_contact" if first_contact else ("activity_invite" if action == "invite_activity" else "spontaneous")
            if first_contact:
                self.rt.first_contact_done = True
            self._episode(role, day, w, itype, "invite" if action == "invite_activity" else
                          ("first_contact" if first_contact else "initiate"))
        elif action == "respond_to_partner":
            self._episode(role, day, w, "reply_to_pending", "reply")
        elif action in ("accept_invitation", "decline_invitation", "postpone_invitation"):
            self._episode(role, day, w, "invitation_response", action.split("_")[0])
        elif action == "attend_shared_activity":
            act = self._scheduled_activity(day, w)
            other = self._o(role)
            if act is None:
                return
            if self._reachable(other, day, w):
                # a partner already busy with a solo activity can still keep the agreed plan (own choice)
                menu = (["attend_shared_activity", "skip_shared_activity"] if self._has_acted(other, day, w)
                        else self._menu(other, day, w))
                sel = self._deliberate(other, day, w, "scheduled_activity", menu)
                self._mark_acted(other, day, w)
                if sel.action == "attend_shared_activity":
                    self._episode(role, day, w, "activity", "activity", activity=act)
                    return
                if sel.action not in ("skip_shared_activity", None) and menu != ["attend_shared_activity", "skip_shared_activity"]:
                    self._execute(other, sel.action, day, w, "scheduled_activity")
                missed_by = other
            else:
                missed_by = other
            if act.status == "accepted":
                self._miss_activity(act, missed_by, day, w)
        elif action == "skip_shared_activity":
            act = self._scheduled_activity(day, w)
            if act is not None:
                self._miss_activity(act, role, day, w)
            self._execute_independent(role, action, day, w)
        elif action in ("respond_later", "do_not_respond"):
            self._after_no_reply(role, action, day, w)
        elif action == "end_relationship":
            self.rt.agents[role].ended_relationship_day = day
            self.log("end_relationship", day, w, agent_role=role, visibility="agent_private", source="agent")
            self._episode(role, day, w, "spontaneous_end", "end")
        else:
            self._execute_independent(role, action, day, w)

    def _miss_activity(self, act, missed_by_role: str, day: int, w: int) -> None:
        act.status = "missed"
        act.experience = {**(act.experience or {}), "missed_by": self.agent_ids[missed_by_role]}
        ev = self.log("activity_missed", day, w, visibility="public",
                      payload={"activity_id": act.id, "missed_by": self.agent_ids[missed_by_role]})
        other = self._o(missed_by_role)
        self._record_state_changes(other, "relationship",
                                   self.rel_eng[other].plan_outcome(self.rt.agents[other].rel, False, [ev.id]), day, w, ev.id)
        self.rt.agents[other].day_log.append(f"{self.first[missed_by_role]} didn't show up for \"{act.title}\".")

    def _forum_post(self, role: str, question: str, day: int, w: int) -> None:
        user = prompts.render(prompts.FORUM_POST, forum=self.cfg.agents.shared_affinity_theme, question=question,
                              first=self.first[role])
        res = self._call(role, "forum_post", user, self.ctx[role].hints(self.rt, self.rt.agents[role]), day, w)
        if res.success:
            text = res.parsed["post"].strip()
            self.log("forum_post", day, w, agent_role=role, visibility="public", source="agent",
                     payload={"question": question, "text": text, "llm_call_id": res.call_id})
            self.rt.agents[role].last_forum_post = {"day": day, "text": text}
            self.rt.agents[role].day_log.append(f"You posted in the forum: \"{text[:200]}\"")

    # ---- day structure ---------------------------------------------------------------------
    def _baseline(self) -> None:
        self.log("baseline_started", 0, 0, payload={"note": "day 0: pre-contact baseline instruments"})
        self._administer("baseline", 0)
        self._snapshot(0, 0)
        self.rt.baseline_done = True

    def _day_start(self, day: int) -> None:
        self.rt.contact_today = False
        for r in ("A", "B"):
            self.rt.agents[r].day_log = []
            self.rt.agents[r].day_event_ids = []
        self.log("day_started", day, 0, payload={"weekday": self.clock.weekday(day)})
        for e in self._events_today(day):
            if e.visibility == "public":
                self.log("world_event", day, e.window, visibility="public", payload=e.to_dict())
            else:
                role = e.target_role
                ev = self.log("life_event" if e.category == "life" else "probe_event", day, e.window, agent_role=role,
                              visibility="agent_private", payload=e.to_dict())
                me = self.rt.agents[role]
                if e.category == "life":
                    ch = self.state_eng[role].life_event(me.state, e.valence, e.magnitude, e.stress, e.energy, [ev.id])
                    self._record_state_changes(role, "state", ch, day, e.window, ev.id)
                me.day_log.append(f"{e.title}: {e.description}")
                me.day_event_ids.append(ev.id)
        if day == 1:
            opening = next((e for e in self.schedule.get(1, []) if e.kind == "opening_thread"), None)
            if opening:
                for r in ("A", "B"):
                    self._forum_post(r, opening.description, 1, 0)
                for r in ("A", "B"):
                    self.rt.agents[r].knows_partner = True
                self.log("first_contact_opportunity", 1, 0, visibility="public",
                         payload={"pathway": "shared_forum_thread",
                                  "note": "both agents posted in the same welcome thread and can see each other's post"})
        for r in ("A", "B"):
            self._plan_day(r, day)

    def _day_end(self, day: int) -> None:
        w = self.clock.n_windows - 1
        for key, roles in self._co_attendance.items():
            if key[0] == day and len(roles) == 2:
                self.log("co_attendance", day, key[1], visibility="public", payload={"event_key": key[2]})
                for r in ("A", "B"):
                    self.rt.agents[r].day_log.append(f"{self.first[self._o(r)]} was also at the community event.")
        for act in self._expire_invitations(day):
            self.log("activity_expired", day, w, visibility="public", payload={"activity_id": act.id})
        for r in ("A", "B"):
            self._consolidate(r, day)
        for r in ("A", "B"):
            stats = self.mem[r].apply_decay(day)
            if stats["changed"]:
                self.log("memory_decay", day, w, agent_role=r, visibility="research_only", payload=stats)
        dsc = self._days_since_contact()
        for r in ("A", "B"):
            me = self.rt.agents[r]
            self._record_state_changes(r, "state", self.state_eng[r].daily_homeostasis(me.state, dsc, []), day, w, None)
            if me.knows_partner:
                self._record_state_changes(r, "relationship",
                                           self.rel_eng[r].daily_drift(me.rel, dsc, self.rt.contact_today, []), day, w, None)
        for c in self.conflicts.daily_update(day):
            self.log(f"conflict_{c['type']}", day, w, payload=c)
        if day in self.cfg.instruments.schedule_days and not (day == self.duration and self.cfg.instruments.administer_final):
            self._administer("scheduled", day)
        weekly_due = self.cfg.observer.weekly_assessment and day % 7 == 0
        final_due = self.cfg.observer.final_assessment and day == self.duration
        if self.observer is not None and (weekly_due or final_due):
            ev = self.observer.weekly(day, w, (self.agent_ids["A"], self.agent_ids["B"]))
            if ev is not None:
                self.log("observer_weekly" if weekly_due else "observer_final", day, w, visibility="observer_only", source="observer",
                         payload={"evaluation_id": ev.id})
        self._snapshot(day, w)
        self.log("day_ended", day, w, payload={"contact_today": self.rt.contact_today})

    def _expire_invitations(self, day: int) -> list:
        from dyad.db.models import Activity

        out = []
        for act in self.s.scalars(select(Activity).where(Activity.run_id == self.run_id, Activity.status == "proposed")):
            if day - act.proposed_day >= 3 or (act.scheduled_day or 0) < day:
                act.status = "expired"
                out.append(act)
        for act in self.s.scalars(select(Activity).where(Activity.run_id == self.run_id, Activity.status == "accepted")):
            if (act.scheduled_day or 0) <= day:  # called at day end: every window of the day has passed
                act.status = "missed"
                act.experience = {**(act.experience or {}), "missed_by": "unattended"}
                out.append(act)
        return out

    def _window(self, day: int, w: int) -> None:
        if w == 0:
            self._day_start(day)
        order = ["A", "B"] if derive_seed(self.run_seed, "order", day, w) % 2 == 0 else ["B", "A"]
        for role in order:
            if self._has_acted(role, day, w):
                continue
            ok, reason = self._availability(role, day, w)
            if not ok:
                self.log("unavailable_window", day, w, agent_role=role, visibility="agent_private",
                         payload={"reason": reason})
                if reason == "work":
                    self.rt.agents[role].day_log.append(f"{self.clock.window_name(w).capitalize()}: work.")
                continue
            trigger = "free_time"
            if any(p.recipient_role == role for p in self.rt.pending):
                trigger = "incoming_message"
            elif self._scheduled_activity(day, w) is not None:
                trigger = "scheduled_activity"
            sel = self._deliberate(role, day, w, trigger, self._menu(role, day, w))
            self._mark_acted(role, day, w)
            self._execute(role, sel.action, day, w, trigger)
        if w == self.clock.n_windows - 1:
            self._day_end(day)

    # ---- main loop -------------------------------------------------------------------------
    def _set_status(self, status: str, error: str | None = None, **fields: Any) -> None:
        with session_scope() as s:
            run = s.get(Run, self.run_id)
            run.status = status
            run.error = error
            for k, v in fields.items():
                setattr(run, k, v)

    def run(self) -> str:
        self._warned: set[str] = set()
        recovered = recover_ledger(self.run_id)
        if recovered:
            log.info("recovered %d LLM call records from ledger for run %s", recovered, self.run_id)
        restored = self._restore() if self.cfg.experiment.allow_resume else None
        self.rt = restored or self._new_runtime()
        self._set_status("running", None, started_at=utcnow())
        SessionLocal = get_sessionmaker()
        first = True
        while True:
            if self.control.requested in ("pause", "stop"):
                status = "paused" if self.control.requested == "pause" else "stopped"
                self._set_status(status)
                return status
            if self.rt.finalized:
                break
            day, w = self.rt.day, self.rt.window
            self.s = SessionLocal()
            try:
                self.logger = EventLogger(self.s, self.run_id, self.dyad_id, seq=self.rt.seq, last_hash=self.rt.last_hash)
                self._counters, self._turn_mems = {}, {}
                self.gw.session = self.s
                self.obs_gw.session = self.s
                self.mem = {r: MemoryStore(self.s, self.run_id, self.agent_ids[r], self.dyad_id, self.cfg.memory)
                            for r in ("A", "B")}
                self.conflicts = ConflictTracker(self.s, self.run_id)
                self.observer = (Observer(self.s, self.obs_gw, self.run_id, self.dyad_id,
                                          {self.agent_ids[r]: self.first[r] for r in ("A", "B")},
                                          f"{self.obs_gw.provider.name}/{self.obs_gw.settings.model}", self.key_prefix)
                                 if self.cfg.observer.enabled else None)
                if first:
                    self.log("run_resumed" if restored else "run_started", max(day, 0), w,
                             payload={"provenance": self._provenance(), "day": day, "window": w})
                    first = False
                if not self.rt.baseline_done:
                    self._baseline()
                    self.rt.day, self.rt.window = 1, 0
                elif day > self.duration:
                    self._finalize()
                    self.rt.finalized = True
                else:
                    self._window(day, w)
                    if self._fail_after is not None:
                        self._windows_done += 1
                        if self._windows_done >= self._fail_after:
                            raise RuntimeError("simulated crash (test hook)")
                    w += 1
                    if w >= self.clock.n_windows:
                        day, w = day + 1, 0
                    self.rt.day, self.rt.window = day, w
                self.rt.seq, self.rt.last_hash = self.logger.seq, self.logger.last_hash
                self.s.add(Checkpoint(run_id=self.run_id, sim_day=self.rt.day, sim_window=self.rt.window,
                                      last_event_seq=self.rt.seq, last_hash=self.rt.last_hash, state=self.rt.to_json()))
                run = self.s.get(Run, self.run_id)
                run.current_day, run.current_window = self.rt.day, self.rt.window
                self.s.commit()
            except BudgetExceeded as e:
                self.s.rollback()
                self.rt = self._restore() or self._new_runtime()
                self._set_status("paused_budget", str(e))
                return "paused_budget"
            except CircuitOpen as e:
                self.s.rollback()
                self.rt = self._restore() or self._new_runtime()
                self._set_status("paused_error", f"circuit breaker: {e}")
                return "paused_error"
            except Exception as e:  # noqa: BLE001
                self.s.rollback()
                log.exception("run %s failed", self.run_id)
                self._set_status("failed", f"{type(e).__name__}: {e}\n{traceback.format_exc()[-3000:]}")
                return "failed"
            finally:
                self.gw.session = None
                self.obs_gw.session = None
                self.s.close()
            if self.cfg.experiment.pacing == "realtime_like" and self.cfg.experiment.seconds_per_window > 0:
                self.sleeper(self.cfg.experiment.seconds_per_window)
        from dyad.metrics.compute import compute_run_metrics
        from dyad.simulation.milestones import detect_milestones

        detect_milestones(self.run_id)
        compute_run_metrics(self.run_id)
        self._set_status("completed", None, completed_at=utcnow())
        return "completed"

    def _finalize(self) -> None:
        last = self.duration
        w = self.clock.n_windows - 1
        if self.cfg.instruments.administer_final:
            self._administer("final", last)
        self.log("run_completed", last, w, payload={"days": last})

    def _provenance(self) -> dict[str, Any]:
        return {"data_provenance": "replay" if self.replay_of else
                ("synthetic_mock" if self.cfg.llm.provider == "mock" else "llm"),
                "provider": self.gw.provider.name, "model": self.gw.settings.model,
                "observer_model": f"{self.obs_gw.provider.name}/{self.obs_gw.settings.model}",
                "attachment_channel": self.cfg.attachment.channel}
