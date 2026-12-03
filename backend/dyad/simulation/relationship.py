"""Subjective relationship representation (one independent model per agent).

Dimensions are deliberately *not* mechanically coupled: each has its own inputs and rule
(R1–R21 in docs/relationship_model.md). Trust ≠ intimacy ≠ affection ≠ commitment; frequency
of interaction does not feed closeness directly. Same bounded update maths as the state engine.

This is the *engine-subjective* channel (a process variable). Subjective outcomes for the
paper come from the non-reactive self-report instruments (Channel B) and the observer.
"""
from __future__ import annotations

import math

from dyad.simulation.attachment import appraisal_gain
from dyad.simulation.state import StateChange, clamp, saturating

REL_DIMS = (
    "trust", "intimacy", "affection", "comfort", "reciprocity", "commitment", "uncertainty", "compatibility",
    "respect", "conflict", "resentment", "dependency", "shared_identity", "importance", "satisfaction",
    "stability", "perceived_availability", "perceived_closeness", "interest",
)
DISCLOSURE_ACTS = {"share_vulnerability", "share_experience"}


def initial_relationship(personality: dict[str, float]) -> dict[str, float]:
    tp = personality.get("trust_propensity", 0.5)
    return {
        "trust": round(clamp(0.25 + 0.2 * (tp - 0.5)), 4), "intimacy": 0.02, "affection": 0.05, "comfort": 0.25,
        "reciprocity": 0.5, "commitment": 0.02, "uncertainty": 0.7, "compatibility": 0.4, "respect": 0.5,
        "conflict": 0.0, "resentment": 0.0, "dependency": 0.0, "shared_identity": 0.0, "importance": 0.05,
        "satisfaction": 0.5, "stability": 0.3, "perceived_availability": 0.5, "perceived_closeness": 0.02,
        "interest": 0.3,
    }


class RelationshipEngine:
    def __init__(self, style: str, params: dict[str, float], *, engine_attachment: bool, gain: float = 0.25):
        self.style = style
        self.params = params
        self.engine_attachment = engine_attachment
        self.gain = gain

    def _g(self, name: str) -> float:
        return appraisal_gain(self.style, self.params, name) if self.engine_attachment else 1.0

    def _sat(self, r, dim, signal, gain, rule, ch, ev, note=""):
        prev = r[dim]
        new = saturating(prev, signal, gain)
        if abs(new - prev) > 1e-6:
            r[dim] = round(new, 4)
            ch.append(StateChange(dim, prev, signal, round(new - prev, 5), r[dim], rule, 1.0, ev, note))

    def _toward(self, r, dim, target, alpha, rule, ch, ev):
        prev = r[dim]
        new = clamp(prev + alpha * (clamp(target) - prev))
        if abs(new - prev) > 1e-6:
            r[dim] = round(new, 4)
            ch.append(StateChange(dim, prev, target, round(new - prev, 5), r[dim], rule, 1.0, ev))

    def apply_episode(self, r: dict[str, float], a: dict, *, own_acts: set[str], partner_acts: set[str],
                      partner_initiation_share: float | None, activity_completed: bool,
                      evidence: list[str]) -> list[StateChange]:
        ch: list[StateChange] = []
        g = self.gain * (0.5 + 0.5 * float(a.get("confidence", 1.0)))
        fu, val, enj = float(a["felt_understood"]), float(a["valence"]), float(a["enjoyment"])
        clo = float(a["closeness_signal"]) * self._g("closeness_signal")
        conf = float(a["conflict_signal"])
        rep = float(a["repair_signal"]) * self._g("repair_signal")
        pres = float(a["pressure_signal"]) * self._g("pressure_signal")
        rej = float(a["rejection_signal"]) * self._g("rejection_signal")
        unc = float(a["uncertainty_signal"]) * self._g("uncertainty_signal")
        note = a.get("summary", "")[:200]
        self._sat(r, "trust", (fu - 0.4) + 0.3 * rep - 0.5 * conf * (1 - rep), g * 0.5, "R1_trust", ch, evidence, note)
        mutual = 1.0 if (own_acts & DISCLOSURE_ACTS and partner_acts & DISCLOSURE_ACTS) else 0.0
        self._sat(r, "intimacy", 0.5 * clo + 0.5 * mutual - 0.2 * pres, g * 0.4, "R2_intimacy_disclosure", ch, evidence)
        self._sat(r, "affection", val * enj + 0.3 * clo - 0.3 * rej, g * 0.4, "R3_affection", ch, evidence)
        self._sat(r, "comfort", (enj - 0.4) - 0.6 * pres - 0.4 * conf, g * 0.5, "R4_comfort", ch, evidence)
        if partner_initiation_share is not None:
            self._toward(r, "reciprocity", 0.5 + (partner_initiation_share - 0.5) + 0.3 * (fu - 0.5), 0.3,
                         "R5_perceived_reciprocity", ch, evidence)
        self._sat(r, "uncertainty", unc + 0.4 * rej - 0.3 * max(0.0, clo), g, "R6_uncertainty", ch, evidence)
        self._toward(r, "conflict", conf * (1 - 0.7 * rep), 0.5, "R7_conflict", ch, evidence)
        self._sat(r, "resentment", 0.6 * conf * (1 - rep) - 0.5 * rep, g * 0.3, "R8_resentment", ch, evidence)
        prev_sat = r["satisfaction"]
        self._toward(r, "satisfaction", 0.6 * enj + 0.4 * (val + 1) / 2 - 0.3 * conf, 0.3, "R9_satisfaction", ch, evidence)
        self._sat(r, "commitment", (r["satisfaction"] - 0.5) + 0.3 * r["importance"] - 0.3 * r["resentment"], g * 0.3,
                  "R10_commitment", ch, evidence)
        self._sat(r, "importance", 0.4 * enj + 0.4 * clo - 0.15, g * 0.3, "R11_importance", ch, evidence)
        self._sat(r, "perceived_closeness", clo - 0.2 * pres, g * 0.5, "R12_perceived_closeness", ch, evidence)
        self._sat(r, "interest", (enj - 0.4) - 0.3 * pres, g * 0.5, "R13_interest", ch, evidence)
        self._sat(r, "respect", (fu - 0.5) - 0.3 * conf, g * 0.3, "R14_respect", ch, evidence)
        self._sat(r, "compatibility", (enj - 0.5), g * 0.3, "R15_compatibility", ch, evidence)
        si = (0.5 if activity_completed else 0.0) + (0.3 if "relationship_talk" in own_acts | partner_acts else 0.0)
        if si:
            self._sat(r, "shared_identity", si, g * 0.3, "R16_shared_identity", ch, evidence)
        self._sat(r, "dependency", 0.3 * clo + 0.3 * (1 if "request_support" in own_acts else 0) - 0.2, g * 0.2,
                  "R17_dependency", ch, evidence)
        self._toward(r, "stability", 1.0 - min(1.0, 4 * abs(r["satisfaction"] - prev_sat)) - 0.5 * conf, 0.2,
                     "R18_stability", ch, evidence)
        return ch

    def observe_latency(self, r: dict[str, float], latency_windows: int, evidence: list[str]) -> list[StateChange]:
        ch: list[StateChange] = []
        self._toward(r, "perceived_availability", math.exp(-latency_windows / 4.0), 0.3, "R19_partner_latency", ch, evidence)
        return ch

    def plan_outcome(self, r: dict[str, float], kept: bool, evidence: list[str]) -> list[StateChange]:
        ch: list[StateChange] = []
        self._sat(r, "trust", 0.4 if kept else -0.5, self.gain * 0.6, "R22_plan_reliability", ch, evidence)
        return ch

    def daily_drift(self, r: dict[str, float], days_since_contact: int, contact_happened: bool,
                    evidence: list[str]) -> list[StateChange]:
        ch: list[StateChange] = []
        if contact_happened or days_since_contact < 2:
            return ch
        absence = min(1.0, (days_since_contact - 1) / 7.0)
        self._sat(r, "uncertainty", 0.25 * absence * self._g("uncertainty_signal"), self.gain, "R20_absence_uncertainty", ch, evidence)
        if days_since_contact >= 3:
            for dim in ("perceived_closeness", "interest", "affection"):
                self._sat(r, dim, -0.1 * absence, self.gain, "R21_absence_decay", ch, evidence)
            self._toward(r, "perceived_availability", 0.5 - 0.4 * absence, 0.2, "R21_absence_availability", ch, evidence)
        self._toward(r, "conflict", 0.0, 0.15, "R21_conflict_cooling", ch, evidence)
        return ch


def describe_relationship(r: dict[str, float], partner_first: str) -> list[str]:
    def lvl(x, lo, mid, hi):
        return lo if x < 0.3 else hi if x > 0.6 else mid

    out = [
        f"How well you feel you know {partner_first}: {lvl(r['intimacy'], 'barely', 'somewhat', 'quite well')}.",
        f"How you feel about {partner_first}: {lvl(r['affection'], 'neutral', 'fond', 'very fond')}.",
        f"How much you trust {partner_first}: {lvl(r['trust'], 'not much yet', 'moderately', 'a lot')}.",
        f"Your interest in talking with {partner_first}: {lvl(r['interest'], 'low', 'moderate', 'high')}.",
        f"Where things stand with {partner_first} feels: {lvl(1 - r['uncertainty'], 'unclear', 'somewhat clear', 'clear')}.",
        f"How responsive {partner_first} seems: {lvl(r['perceived_availability'], 'hard to reach', 'fairly responsive', 'very responsive')}.",
    ]
    if r["conflict"] > 0.3 or r["resentment"] > 0.3:
        out.append(f"There is some unresolved tension with {partner_first}.")
    return out
