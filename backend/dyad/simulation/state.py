"""Internal state engine (simulated states; not emotions).

Hybrid: the LLM supplies a qualitative appraisal with numeric *signals*; this deterministic
engine converts signals into bounded state changes with documented rules. Every change is
returned as an auditable StateChange (rule id, previous, signal, delta, new value, evidence).

Bounding: saturating updates  x' = x + g·s·(1−x) for s>0,  x' = x + g·s·x for s<0, so values
never leave [0, 1] and increments shrink near the bounds. Daily homeostasis pulls every
variable toward a personality-derived baseline: x' = x + h·(baseline − x). Together these
prevent unbounded accumulation and permanent drift.

Attachment enters these rules ONLY when attachment.channel ∈ {engine, both} (appraisal_gain).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from dyad.simulation.attachment import appraisal_gain

STATE_VARS = (
    "mood", "stress", "social_energy", "curiosity", "social_connection_need", "confidence", "arousal",
    "frustration", "uncertainty", "interaction_motivation", "reassurance_need", "emotional_regulation",
    "autonomy_need",
)


@dataclass
class StateChange:
    variable: str
    previous: float
    signal: float
    delta: float
    new_value: float
    rule_id: str
    confidence: float = 1.0
    evidence: list[str] = field(default_factory=list)
    interpretation: str = ""


def clamp(x: float) -> float:
    return 0.0 if x < 0.0 else 1.0 if x > 1.0 else x


def saturating(x: float, signal: float, gain: float) -> float:
    s = max(-1.0, min(1.0, signal))
    return clamp(x + gain * s * (1.0 - x) if s >= 0 else x + gain * s * x)


def baselines(personality: dict[str, float]) -> dict[str, float]:
    p = personality
    return {
        "mood": clamp(0.55 + 0.2 * (p["extraversion"] - 0.5) - 0.25 * (p["neuroticism"] - 0.5)),
        "stress": clamp(0.3 + 0.3 * (p["neuroticism"] - 0.5)),
        "social_energy": clamp(0.6 + 0.3 * (p["social_energy"] - 0.5)),
        "curiosity": clamp(0.5 + 0.4 * (p["curiosity"] - 0.5)),
        "social_connection_need": clamp(0.4 + 0.3 * (p["desire_for_social_connection"] - 0.5)),
        "confidence": clamp(0.55 - 0.3 * (p["neuroticism"] - 0.5) + 0.2 * (p["assertiveness"] - 0.5)),
        "arousal": 0.4,
        "frustration": clamp(0.15 + 0.15 * (p["neuroticism"] - 0.5)),
        "uncertainty": 0.4,
        "interaction_motivation": clamp(0.45 + 0.2 * (p["desire_for_social_connection"] - 0.5)),
        "reassurance_need": clamp(0.2 + 0.15 * (p["neuroticism"] - 0.5)),
        "emotional_regulation": clamp(0.6 - 0.3 * (p["neuroticism"] - 0.5)),
        "autonomy_need": clamp(0.45 + 0.3 * (p["independence"] - 0.5)),
    }


class StateEngine:
    def __init__(self, personality: dict[str, float], style: str, params: dict[str, float], *,
                 engine_attachment: bool, gain: float = 0.25, homeostasis: float = 0.15):
        self.personality = personality
        self.style = style
        self.params = params
        self.engine_attachment = engine_attachment
        self.gain = gain
        self.h = homeostasis
        self.baseline = baselines(personality)

    def initial(self) -> dict[str, float]:
        return {k: round(v, 4) for k, v in self.baseline.items()}

    def _g(self, signal_name: str) -> float:
        if not self.engine_attachment:
            return 1.0
        return appraisal_gain(self.style, self.params, signal_name)

    def _apply(self, state: dict[str, float], var: str, signal: float, gain: float, rule: str,
               changes: list[StateChange], evidence: list[str], conf: float = 1.0, note: str = "") -> None:
        prev = state[var]
        new = saturating(prev, signal, gain)
        if abs(new - prev) < 1e-6:
            return
        state[var] = round(new, 4)
        changes.append(StateChange(var, prev, signal, round(new - prev, 5), state[var], rule, conf, evidence, note))

    def apply_appraisal(self, state: dict[str, float], a: dict, evidence: list[str]) -> list[StateChange]:
        """Rules S1–S9 (docs/state_engine.md)."""
        ch: list[StateChange] = []
        g = self.gain * (0.5 + 0.5 * float(a.get("confidence", 1.0)))
        conf = float(a.get("confidence", 1.0))
        note = a.get("summary", "")[:300]
        val = float(a.get("valence", 0.0))
        self._apply(state, "mood", val * (1.2 - state["emotional_regulation"] * 0.4), g, "S1_valence_mood", ch, evidence, conf, note)
        rej = float(a.get("rejection_signal", 0.0)) * self._g("rejection_signal")
        self._apply(state, "reassurance_need", rej - 0.3 * float(a.get("felt_understood", 0.5)), g, "S2_rejection_reassurance", ch, evidence, conf)
        self._apply(state, "confidence", 0.5 * val - 0.6 * rej, g * 0.6, "S3_confidence", ch, evidence, conf)
        conf_sig = float(a.get("conflict_signal", 0.0))
        rep_sig = float(a.get("repair_signal", 0.0)) * self._g("repair_signal")
        self._apply(state, "frustration", conf_sig - 0.8 * rep_sig - 0.2 * max(0.0, val), g, "S4_conflict_frustration", ch, evidence, conf)
        unc = float(a.get("uncertainty_signal", 0.0)) * self._g("uncertainty_signal")
        self._apply(state, "uncertainty", unc, g, "S5_uncertainty", ch, evidence, conf)
        enj = float(a.get("enjoyment", 0.5))
        self._apply(state, "interaction_motivation", (enj - 0.5) * 1.5 - 0.5 * float(a.get("pressure_signal", 0.0)) * self._g("pressure_signal"),
                    g, "S6_enjoyment_motivation", ch, evidence, conf)
        self._apply(state, "stress", 0.6 * conf_sig + 0.4 * rej - 0.4 * max(0.0, val), g * 0.7, "S7_stress", ch, evidence, conf)
        self._apply(state, "social_connection_need", -0.5 * enj, g * 0.6, "S8_connection_satiation", ch, evidence, conf)
        self._apply(state, "arousal", abs(val) * 0.6 + conf_sig * 0.4 - 0.2, g * 0.5, "S9_arousal", ch, evidence, conf)
        return ch

    def conversation_cost(self, state: dict[str, float], turns: int, evidence: list[str]) -> list[StateChange]:
        ch: list[StateChange] = []
        cost = min(1.0, turns * 0.04 * (1.3 - self.personality["social_energy"]))
        self._apply(state, "social_energy", -cost, 1.0, "S10_conversation_energy_cost", ch, evidence)
        return ch

    def life_event(self, state: dict[str, float], valence: float, magnitude: float, stress: float, energy: float,
                   evidence: list[str]) -> list[StateChange]:
        ch: list[StateChange] = []
        self._apply(state, "mood", valence * magnitude, self.gain, "S11_life_event_mood", ch, evidence)
        self._apply(state, "stress", stress * 2.0, self.gain, "S12_life_event_stress", ch, evidence)
        self._apply(state, "social_energy", energy * 2.0, self.gain, "S13_life_event_energy", ch, evidence)
        return ch

    def independent_activity(self, state: dict[str, float], action: str, outcome_valence: float,
                             evidence: list[str]) -> list[StateChange]:
        ch: list[StateChange] = []
        restore = {"rest": 0.35, "pursue_hobby": 0.25, "pursue_personal_goal": 0.1, "do_nothing": 0.15,
                   "take_space": 0.2, "community_participation": -0.05, "socialize_with_others": -0.1}.get(action, 0.0)
        self._apply(state, "social_energy", restore, 1.0, "S14_activity_energy", ch, evidence)
        self._apply(state, "mood", outcome_valence * 0.5, self.gain, "S15_activity_mood", ch, evidence)
        if action == "socialize_with_others":
            self._apply(state, "social_connection_need", -0.5, self.gain, "S16_other_social_satiation", ch, evidence)
        if action in ("pursue_personal_goal", "pursue_hobby"):
            self._apply(state, "confidence", 0.2 * max(0.0, outcome_valence), self.gain, "S17_mastery", ch, evidence)
            self._apply(state, "stress", -0.2, self.gain, "S18_activity_stress_relief", ch, evidence)
        return ch

    def daily_homeostasis(self, state: dict[str, float], days_since_contact: int, evidence: list[str]
                          ) -> list[StateChange]:
        ch: list[StateChange] = []
        for var, base in self.baseline.items():
            prev = state[var]
            target = base
            if var == "social_connection_need":  # need grows with isolation from *anyone*
                target = clamp(base + 0.03 * min(days_since_contact, 7))
            new = clamp(prev + self.h * (target - prev))
            if abs(new - prev) > 1e-6:
                state[var] = round(new, 4)
                ch.append(StateChange(var, prev, target, round(new - prev, 5), state[var], "H1_homeostasis",
                                      1.0, evidence))
        return ch


def describe_state(s: dict[str, float]) -> list[str]:
    def lvl(x: float, lo: str, mid: str, hi: str) -> str:
        return lo if x < 0.35 else hi if x > 0.65 else mid

    return [
        f"Mood: {lvl(s['mood'], 'low', 'okay', 'good')}.",
        f"Energy for socializing: {lvl(s['social_energy'], 'drained', 'moderate', 'plenty')}.",
        f"Stress: {lvl(s['stress'], 'low', 'some', 'high')}.",
        f"Frustration: {lvl(s['frustration'], 'little', 'some', 'a lot')}.",
        f"General sense of uncertainty: {lvl(s['uncertainty'], 'low', 'some', 'high')}.",
        f"Wish for company: {lvl(s['social_connection_need'], 'low', 'moderate', 'strong')}.",
    ]
