"""Context builder: the ONLY path by which information reaches an agent's prompt.

Isolation rules enforced here (and asserted in tests/test_isolation.py):
* An agent sees its own profile, own state, own relationship model, own memories, own private
  events, public events, and messages exchanged with its partner.
* It never sees: the partner's private state/memories/plans/appraisals, condition codes, its own or
  the partner's attachment *label*, observer outputs, metrics or statistics.
* `structured` hints for the mock agent contain the same information the prompt does (attachment
  parameters appear only when the prompt itself carries the tendency description).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from dyad.config import ExperimentConfig
from dyad.simulation import prompts
from dyad.simulation.attachment import render_tendencies
from dyad.simulation.biography import biography_text
from dyad.simulation.clock import SimClock
from dyad.simulation.memory import RetrievedMemory
from dyad.simulation.personality import describe_personality
from dyad.simulation.relationship import describe_relationship
from dyad.simulation.runtime import AgentRuntime, RuntimeState
from dyad.simulation.state import describe_state


@dataclass
class AgentProfile:
    agent_id: str
    role: str
    name: str
    first: str
    style: str
    params: dict[str, float]
    personality: dict[str, float]
    biography: dict[str, Any]
    routine: dict[str, Any]
    goals: dict[str, Any]
    prompt_variant: int


def _routine_text(routine: dict[str, Any]) -> str:
    st = routine["schedule_type"]
    desc = {"standard": "You work regular weekday hours (mornings and afternoons).",
            "academic": "You work weekdays with irregular extra hours, sometimes on weekends.",
            "flexible": "Your work hours are flexible; you usually work in the mornings.",
            "shift": "You work rotating shifts, so your free time changes from day to day.",
            "evening": "You work afternoons and evenings, with one day off a week."}[st]
    slots = "; ".join(f"{s['hobby']} on {('Mon','Tue','Wed','Thu','Fri','Sat','Sun')[s['weekday']]} {s['window']}"
                      for s in routine.get("hobby_slots", []))
    return desc + (f" Regular slots: {slots}." if slots else "")


class AgentContext:
    def __init__(self, me: AgentProfile, partner_name: str, partner_first: str, cfg: ExperimentConfig,
                 clock: SimClock):
        self.me = me
        self.partner_name = partner_name
        self.partner_first = partner_first
        self.cfg = cfg
        self.clock = clock
        channel = cfg.attachment.channel
        self.tendencies_visible = channel in ("prompt", "both") and me.style != "neutral"
        lines = (render_tendencies(me.style, me.params, prompt_style=cfg.attachment.prompt_style,
                                   variant=me.prompt_variant) if self.tendencies_visible else [])
        block = prompts.render(prompts.TENDENCIES_BLOCK, lines="\n".join(f"- {x}" for x in lines)) if lines else ""
        goals = "; ".join(g["text"] for g in me.goals["short_term"] + me.goals["long_term"])
        self.system = prompts.render(
            prompts.AGENT_SYSTEM, name=me.name, first=me.first, biography=biography_text(me.biography),
            personality="\n".join(describe_personality(me.personality)),
            tendencies_block=("\n" + block + "\n") if block else "\n", routine=_routine_text(me.routine), goals=goals)

        if cfg.agents.forum_framing:
            self.system += "\n" + cfg.agents.forum_framing

    # ---- structured hints (mock agent) -----------------------------------------------------
    def hints(self, rt: RuntimeState, me_rt: AgentRuntime, **extra: Any) -> dict[str, Any]:
        h = {
            "role": self.me.role, "first": self.me.first, "partner_first": self.partner_first,
            "personality": self.me.personality, "state": dict(me_rt.state), "rel": dict(me_rt.rel),
            "knows_partner": me_rt.knows_partner, "interests": self.me.biography["interests"],
            "hobbies": self.me.biography["hobbies"], "stressors": self.me.biography["stressors"],
            "beliefs": self.me.biography["beliefs"], "network": [n["name"] for n in self.me.biography["social_network"]],
            "attachment": dict(self.me.params) if self.tendencies_visible else None,
            "label_only": self.cfg.attachment.prompt_style == "explicit_label" and self.tendencies_visible,
        }
        h.update(extra)
        return h

    # ---- shared rendering helpers ----------------------------------------------------------
    def time_text(self, day: int, w: int) -> str:
        return f"It is {self.clock.describe(day, w)}"

    def rel_text(self, me_rt: AgentRuntime) -> str:
        if not me_rt.knows_partner:
            return f"You haven't interacted with {self.partner_first} yet."
        lines = describe_relationship(me_rt.rel, self.partner_first)
        view = f"\nYour private view: {me_rt.relationship_view}" if me_rt.relationship_view else ""
        return "About " + self.partner_first + ":\n" + "\n".join(f"- {x}" for x in lines) + view

    @staticmethod
    def mem_text(mems: list[RetrievedMemory]) -> str:
        if not mems:
            return ""
        return "Things you remember:\n" + "\n".join(f"- (day {m.sim_day}) {m.content}" for m in mems)

    def thread_text(self, thread: list[dict[str, Any]], header: str = "Recent messages between you:") -> str:
        if not thread:
            return ""
        return header + "\n" + "\n".join(f"[{t['when']}] {t['speaker']}: {t['text']}" for t in thread)

    def transcript(self, turns: list[dict[str, Any]]) -> str:
        return "\n".join(f"{t['speaker']}: {t['text']}" for t in turns) or "(no messages yet)"
