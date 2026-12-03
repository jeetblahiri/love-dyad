"""Personality sampling (independent of attachment).

Big Five: z ~ MVN(0, R) with R an approximate meta-analytic inter-trait correlation matrix
(van der Linden, te Nijenhuis & Bakker, 2010; used as a sampling prior, not as a claim).
Trait score = clip(0.5 + 0.15·z, 0.05, 0.95): ~95% of agents fall in [0.2, 0.8], so
extreme profiles are rare. Draws with Mahalanobis D² above the χ²(5) 99th percentile are
rejected (validation rule against implausible combinations).

Additional behavioural traits are linear composites of Big-Five z-scores plus a unique
component (loadings in TRAIT_LOADINGS), scaled so each composite has unit variance before
transformation. Loadings are documented assumptions (docs/personality_model.md).
"""
from __future__ import annotations

import numpy as np
from scipy import stats

BIG_FIVE = ("openness", "conscientiousness", "extraversion", "agreeableness", "neuroticism")

# order O, C, E, A, N
BIG_FIVE_CORR = np.array([
    [1.00, 0.14, 0.31, 0.14, -0.12],
    [0.14, 1.00, 0.21, 0.31, -0.32],
    [0.31, 0.21, 1.00, 0.18, -0.26],
    [0.14, 0.31, 0.18, 1.00, -0.25],
    [-0.12, -0.32, -0.26, -0.25, 1.00],
])

TRAIT_LOADINGS: dict[str, dict[str, float]] = {
    "assertiveness": {"extraversion": 0.5, "agreeableness": -0.2, "neuroticism": -0.15},
    "social_energy": {"extraversion": 0.65},
    "independence": {"extraversion": -0.1, "conscientiousness": 0.2, "agreeableness": -0.15},
    "novelty_seeking": {"openness": 0.5, "extraversion": 0.2},
    "conflict_tolerance": {"agreeableness": -0.3, "neuroticism": -0.25, "extraversion": 0.15},
    "emotional_expressiveness": {"extraversion": 0.45, "neuroticism": 0.15},
    "self_reflection": {"openness": 0.45, "neuroticism": 0.15},
    "curiosity": {"openness": 0.6},
    "humor": {"extraversion": 0.35, "openness": 0.2},
    "empathy": {"agreeableness": 0.55, "neuroticism": 0.1},
    "patience": {"agreeableness": 0.35, "neuroticism": -0.3, "conscientiousness": 0.15},
    "spontaneity": {"conscientiousness": -0.4, "extraversion": 0.25},
    "structure_preference": {"conscientiousness": 0.6, "openness": -0.15},
    "risk_tolerance": {"openness": 0.3, "neuroticism": -0.3, "conscientiousness": -0.15},
    "trust_propensity": {"agreeableness": 0.45, "neuroticism": -0.2},
    "disclosure_tendency": {"extraversion": 0.35, "openness": 0.2, "neuroticism": 0.1},
    "sensitivity_to_rejection": {"neuroticism": 0.55, "agreeableness": 0.1},
    "sensitivity_to_criticism": {"neuroticism": 0.5},
    "ambiguity_tolerance": {"openness": 0.35, "neuroticism": -0.4},
    "persistence": {"conscientiousness": 0.55, "neuroticism": -0.1},
    "desire_for_social_connection": {"extraversion": 0.4, "agreeableness": 0.25},
}
ALL_TRAITS = BIG_FIVE + tuple(TRAIT_LOADINGS)
TRAIT_SD = 0.15
REJECT_D2 = float(stats.chi2(5).ppf(0.99))


def _to_unit(z: float) -> float:
    return float(np.clip(0.5 + TRAIT_SD * z, 0.05, 0.95))


def sample_personality(rng: np.random.Generator) -> dict[str, float]:
    inv = np.linalg.inv(BIG_FIVE_CORR)
    z = None
    for _ in range(200):
        cand = rng.multivariate_normal(np.zeros(5), BIG_FIVE_CORR)
        if float(cand @ inv @ cand) <= REJECT_D2:
            z = cand
            break
    if z is None:  # pragma: no cover - probability ~ 0.01**200
        z = np.zeros(5)
    zmap = dict(zip(BIG_FIVE, z, strict=True))
    out = {k: round(_to_unit(v), 4) for k, v in zmap.items()}
    for trait, loads in TRAIT_LOADINGS.items():
        w = np.array([loads.get(b, 0.0) for b in BIG_FIVE])
        common = float(w @ z)
        common_var = float(w @ BIG_FIVE_CORR @ w)
        unique_sd = float(np.sqrt(max(1e-6, 1.0 - common_var)))
        composite = common + unique_sd * float(rng.standard_normal())
        out[trait] = round(_to_unit(composite), 4)
    return out


def validate_personality(p: dict[str, float]) -> list[str]:
    issues = []
    for t in ALL_TRAITS:
        if t not in p:
            issues.append(f"missing trait {t}")
        elif not 0.0 <= p[t] <= 1.0:
            issues.append(f"{t} out of bounds")
    extremes = sum(1 for t in BIG_FIVE if p.get(t, 0.5) < 0.12 or p.get(t, 0.5) > 0.88)
    if extremes >= 3:
        issues.append("three or more extreme Big-Five scores")
    return issues


_DESCRIPTORS: dict[str, tuple[str, str, str]] = {
    "openness": ("prefer the familiar and practical", "are open to new ideas in moderation",
                 "are imaginative and drawn to new ideas, art and abstract questions"),
    "conscientiousness": ("are fairly relaxed about plans and order", "are reasonably organized",
                          "are organized, reliable and like to follow through on plans"),
    "extraversion": ("are reserved and recharge alone", "enjoy company but also need quiet time",
                     "are outgoing and energized by people"),
    "agreeableness": ("are blunt and comfortable being critical", "are generally cooperative but hold your ground",
                      "are warm, considerate and cooperative"),
    "neuroticism": ("are emotionally even-keeled and rarely rattled", "feel stress at ordinary levels",
                    "feel stress and worry more easily than most"),
    "humor": ("are rather serious", "enjoy a joke now and then", "use humor a lot"),
    "curiosity": ("are not especially curious about others' inner lives", "are moderately curious",
                  "are intensely curious about people and ideas"),
    "assertiveness": ("tend to go along rather than push your view", "can state your view when needed",
                      "state your opinions directly"),
    "patience": ("get impatient quickly", "are reasonably patient", "are very patient"),
    "spontaneity": ("prefer planning ahead", "are flexible about plans", "love doing things on a whim"),
}


def describe_personality(p: dict[str, float]) -> list[str]:
    """Qualitative descriptors (agents never see raw numbers)."""
    lines = []
    for trait, (lo, mid, hi) in _DESCRIPTORS.items():
        v = p.get(trait, 0.5)
        lines.append(f"You {lo if v < 0.38 else hi if v > 0.62 else mid}.")
    return lines
