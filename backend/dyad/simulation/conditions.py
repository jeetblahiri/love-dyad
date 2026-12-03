"""Experimental conditions and the dyad design (blocked persona design by default).

Blocked design: block b draws one persona pair (P_b,1, P_b,2). The pair is crossed with
every configured condition; mixed pairs appear in both orientations. Within a block the
dyads differ *only* in attachment configuration (randomized complete block design).
"""
from __future__ import annotations

from dataclasses import dataclass

from dyad.config import ExperimentConfig
from dyad.rng import derive_seed

CONDITION_STYLES: dict[str, tuple[str, str]] = {
    "control_neutral": ("neutral", "neutral"),
    "secure_secure": ("secure", "secure"),
    "anxious_anxious": ("anxious", "anxious"),
    "avoidant_avoidant": ("avoidant", "avoidant"),
    "anxious_avoidant": ("anxious", "avoidant"),
    "secure_anxious": ("secure", "anxious"),
    "secure_avoidant": ("secure", "avoidant"),
}
CONDITION_LABELS: dict[str, str] = {
    "control_neutral": "C0 · Neutral control",
    "secure_secure": "C1 · Secure × Secure",
    "anxious_anxious": "C2 · Anxious × Anxious",
    "avoidant_avoidant": "C3 · Avoidant × Avoidant",
    "anxious_avoidant": "C4 · Anxious × Avoidant",
    "secure_anxious": "C5 · Secure × Anxious",
    "secure_avoidant": "C6 · Secure × Avoidant",
}
GENDER_COMPOSITIONS = (
    ("woman", "man"), ("woman", "woman"), ("man", "man"), ("man", "woman"),
    ("nonbinary", "woman"), ("man", "nonbinary"),
)


@dataclass(frozen=True)
class DyadSpec:
    code: str
    condition_code: str
    style_a: str
    style_b: str
    orientation: str          # same | AB | BA
    block_index: int
    replicate_index: int
    persona_pair_id: str
    persona_seed: int         # seeds persona generation (shared within a block in blocked design)
    dyad_seed: int
    gender_a: str
    gender_b: str
    probe_target_role: str | None

    @property
    def distinguishable(self) -> bool:
        return self.style_a != self.style_b


def generate_design(cfg: ExperimentConfig) -> list[DyadSpec]:
    seed = cfg.experiment.seed
    specs: list[DyadSpec] = []
    dyad_counter = 0
    for b in range(cfg.assignment.blocks):
        # Stratified gender composition cycles across blocks; randomized mode draws per block.
        if cfg.agents.gender_mode == "stratified":
            ga, gb = GENDER_COMPOSITIONS[b % len(GENDER_COMPOSITIONS)]
        else:
            idx = derive_seed(seed, "gender_block", b) % len(GENDER_COMPOSITIONS)
            ga, gb = GENDER_COMPOSITIONS[idx]
        probe_role = None
        if cfg.simulation.probes.separation_reunion.enabled:
            probe_role = ("A", "B")[b % 2] if cfg.simulation.probes.separation_reunion.counterbalance else "A"
        for cond in cfg.conditions:
            sa, sb = CONDITION_STYLES[cond]
            orientations = [("same" if sa == sb else "AB", sa, sb)]
            if sa != sb and cfg.assignment.role_reversal_for_mixed_pairs:
                orientations.append(("BA", sb, sa))
            for orient, xa, xb in orientations:
                dyad_counter += 1
                if cfg.assignment.design == "blocked_persona":
                    pair_id = f"P{b + 1:03d}"
                    persona_seed = derive_seed(seed, "persona_block", b)
                else:
                    pair_id = f"P{b + 1:03d}-{cond}-{orient}"
                    persona_seed = derive_seed(seed, "persona_independent", b, cond, orient)
                specs.append(DyadSpec(
                    code=f"B{b + 1:02d}-{cond}-{orient}",
                    condition_code=cond, style_a=xa, style_b=xb, orientation=orient,
                    block_index=b, replicate_index=b, persona_pair_id=pair_id, persona_seed=persona_seed,
                    dyad_seed=derive_seed(seed, "dyad", b, cond, orient) % (2**31 - 1),
                    gender_a=ga, gender_b=gb, probe_target_role=probe_role,
                ))
    return specs
