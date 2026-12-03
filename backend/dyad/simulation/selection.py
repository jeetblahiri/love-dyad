"""Engine-side action selection: LLM proposes (rates), engine disposes.

P(action) = softmax( desirability/τ + engine_bias ) over the feasible menu, sampled with a
seeded RNG. engine_bias is non-zero only when attachment.channel ∈ {engine, both}. If the LLM
output is missing/invalid no action is fabricated: the decision is recorded as missing.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass


@dataclass
class Selection:
    action: str | None
    probabilities: dict[str, float]
    draw: float | None
    source: str      # engine_softmax | missing_llm_output | single_option


def softmax_select(ratings: dict[str, float], menu: list[str], temperature: float, rng: random.Random,
                   biases: dict[str, float] | None = None) -> Selection:
    biases = biases or {}
    if not menu:
        return Selection(None, {}, None, "missing_llm_output")
    if len(menu) == 1:
        return Selection(menu[0], {menu[0]: 1.0}, None, "single_option")
    if not ratings:
        return Selection(None, {}, None, "missing_llm_output")
    logits = {a: ratings.get(a, 0.0) / temperature + biases.get(a, 0.0) for a in menu}
    mx = max(logits.values())
    exps = {a: math.exp(v - mx) for a, v in logits.items()}
    z = sum(exps.values())
    probs = {a: exps[a] / z for a in menu}
    u = rng.random()
    cum = 0.0
    chosen = menu[-1]
    for a in menu:
        cum += probs[a]
        if u <= cum:
            chosen = a
            break
    return Selection(chosen, {a: round(p, 5) for a, p in probs.items()}, round(u, 6), "engine_softmax")
