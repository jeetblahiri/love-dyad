"""Conflict detection and repair tracking (agent-appraisal channel + act tags).

A conflict OPENS only when at least one agent appraises negative tension: conflict_signal ≥ 0.45
AND valence ≤ 0.1. Ordinary disagreement (disagree/challenge acts with neutral or positive affect)
never opens a conflict. Repair attempts = apologize/clarify/reassure/set_boundary acts while a
conflict is open. RESOLVED when, in a later episode, every participating agent reports
conflict_signal < 0.25 and (repair_signal ≥ 0.3 or valence > 0.2). A conflict open for more than
UNRESOLVED_AFTER_DAYS becomes `unresolved` (it can still be resolved later). No repair is ever forced.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from dyad.db.models import Conflict

OPEN_SIGNAL = 0.45
CLOSE_SIGNAL = 0.25
UNRESOLVED_AFTER_DAYS = 5
REPAIR_ACTS = {"apologize", "clarify", "reassure"}
CONFLICT_ACTS = {"disagree", "challenge", "express_frustration", "withdraw", "set_boundary"}


def categorize(acts: set[str], appraisals: dict[str, dict]) -> str:
    if "set_boundary" in acts:
        return "boundary"
    if "express_frustration" in acts:
        return "frustration"
    if acts & {"disagree", "challenge"}:
        return "disagreement"
    if any(a.get("rejection_signal", 0) > 0.5 for a in appraisals.values()):
        return "perceived_rejection"
    if "decline" in acts:
        return "unmet_expectation"
    return "communication_breakdown"


class ConflictTracker:
    def __init__(self, session: Session, run_id: str):
        self.s = session
        self.run_id = run_id

    def open_conflicts(self) -> list[Conflict]:
        return list(self.s.scalars(select(Conflict).where(Conflict.run_id == self.run_id,
                                                          Conflict.status.in_(("open", "unresolved")))))

    def process_episode(self, *, day: int, window: int, episode_event_ids: list[str], first_event_id: str,
                        acts_by_agent: dict[str, set[str]], appraisals: dict[str, dict]) -> list[dict]:
        """Returns a list of change records (for event logging)."""
        changes: list[dict] = []
        all_acts = set().union(*acts_by_agent.values()) if acts_by_agent else set()
        open_c = self.open_conflicts()
        for c in open_c:
            for agent_id, acts in acts_by_agent.items():
                rep = acts & REPAIR_ACTS
                if rep:
                    c.repair_attempts = [*c.repair_attempts, {"agent_id": agent_id, "acts": sorted(rep), "day": day,
                                                              "window": window, "event_ids": episode_event_ids[:5]}]
                    changes.append({"type": "repair_attempt", "conflict_id": c.id, "agent_id": agent_id})
                if "set_boundary" in acts:
                    c.boundaries = [*c.boundaries, {"agent_id": agent_id, "day": day}]
            c.event_ids = [*c.event_ids, *episode_event_ids[:10]]
            if appraisals:
                sigs = [a["conflict_signal"] for a in appraisals.values()]
                c.residual_tension = round(sum(sigs) / len(sigs), 4)
                if max(sigs) > c.severity + 0.15:
                    c.escalation_level += 1
                    c.severity = round(max(sigs), 4)
                    changes.append({"type": "escalation", "conflict_id": c.id, "level": c.escalation_level})
                resolved = all(a["conflict_signal"] < CLOSE_SIGNAL and (a["repair_signal"] >= 0.3 or a["valence"] > 0.2)
                               for a in appraisals.values())
                if resolved and (day, window) != (c.opened_day, c.opened_window):
                    c.status = "resolved"
                    c.closed_day, c.closed_window = day, window
                    c.repair_outcome = "repaired" if c.repair_attempts else "faded_without_repair"
                    changes.append({"type": "resolved", "conflict_id": c.id, "outcome": c.repair_outcome})
        if not open_c:
            negative = {aid: a for aid, a in appraisals.items()
                        if a["conflict_signal"] >= OPEN_SIGNAL and a["valence"] <= 0.1}
            if negative:
                c = Conflict(run_id=self.run_id, category=categorize(all_acts, appraisals),
                             trigger=", ".join(sorted(all_acts & CONFLICT_ACTS)) or "negative appraisal",
                             opened_day=day, opened_window=window, initiating_event_id=first_event_id,
                             event_ids=episode_event_ids[:10],
                             interpretations={aid: a.get("summary", "") for aid, a in appraisals.items()},
                             severity=round(max(a["conflict_signal"] for a in negative.values()), 4),
                             residual_tension=round(max(a["conflict_signal"] for a in negative.values()), 4))
                self.s.add(c)
                self.s.flush()
                changes.append({"type": "opened", "conflict_id": c.id, "category": c.category})
        return changes

    def daily_update(self, day: int) -> list[dict]:
        changes = []
        for c in self.open_conflicts():
            if c.status == "open" and day - c.opened_day >= UNRESOLVED_AFTER_DAYS:
                c.status = "unresolved"
                changes.append({"type": "unresolved", "conflict_id": c.id})
        return changes
