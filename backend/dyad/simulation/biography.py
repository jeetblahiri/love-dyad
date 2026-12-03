"""Deterministic persona generation: biography, routine, goals, social network.

Templated (not LLM-written) on purpose: every biography is fully controlled, documented
and reproducible, and cannot leak attachment-relevant narrative. In the blocked design the
same persona is reused across all conditions of a block, varying only attachment.
"""
from __future__ import annotations

import random
from typing import Any

from dyad.simulation import pools
from dyad.simulation.clock import ALL_WINDOWS

WORK_PATTERNS: dict[str, dict[str, Any]] = {
    # windows busy on weekdays / weekends
    "standard": {"weekday": ["morning", "afternoon"], "weekend": []},
    "academic": {"weekday": ["morning", "afternoon"], "weekend": ["afternoon"], "irregular": True},
    "flexible": {"weekday": ["morning"], "weekend": [], "irregular": True},
    "shift": {"rotation": [["morning", "afternoon"], ["afternoon", "evening"], ["night"], []]},
    "evening": {"weekday": ["afternoon", "evening"], "weekend": ["evening"], "day_off": 0},
}


def _pick(rng: random.Random, seq, k: int = 1):
    return rng.sample(list(seq), k) if k > 1 else rng.choice(list(seq))


def _hobbies(rng: random.Random, personality: dict[str, float]) -> list[str]:
    weights = {
        "arts": 0.5 + personality["openness"],
        "active": 0.5 + personality["extraversion"] * 0.6 + personality["conscientiousness"] * 0.4,
        "intellectual": 0.5 + personality["openness"] * 0.8 + personality["curiosity"] * 0.4,
        "home": 0.5 + personality["conscientiousness"] * 0.5 + (1 - personality["extraversion"]) * 0.5,
    }
    cats = list(weights)
    chosen: list[str] = []
    while len(chosen) < 3:
        cat = rng.choices(cats, weights=[weights[c] for c in cats])[0]
        h = rng.choice(pools.HOBBIES[cat])
        if h not in chosen:
            chosen.append(h)
    return chosen


def build_routine(rng: random.Random, schedule_type: str, hobbies: list[str], personality: dict[str, float]
                  ) -> dict[str, Any]:
    """Per-weekday map of window -> default activity category."""
    pat = WORK_PATTERNS[schedule_type]
    week: dict[str, dict[str, str]] = {}
    for d in range(7):
        weekend = d >= 5
        day: dict[str, str] = {w: "free" for w in ALL_WINDOWS}
        if "rotation" in pat:
            busy = pat["rotation"][d % len(pat["rotation"])]
        elif schedule_type == "evening":
            busy = [] if d == pat["day_off"] else (pat["weekend"] if weekend else pat["weekday"])
        else:
            busy = pat["weekend"] if weekend else pat["weekday"]
        for w in busy:
            day[w] = "work"
        # sleep: night window usually rest, except night-shift windows
        if day["night"] != "work":
            day["night"] = "rest" if personality["conscientiousness"] > 0.45 or rng.random() < 0.6 else "free"
        week[str(d)] = day
    hobby_slots = []
    for i, h in enumerate(hobbies[:2]):
        d = rng.randrange(7)
        free = [w for w, v in week[str(d)].items() if v == "free" and w != "night"]
        if free:
            w = rng.choice(free)
            week[str(d)][w] = "hobby"
            hobby_slots.append({"weekday": d, "window": w, "hobby": h})
    social_day = rng.randrange(7)
    free = [w for w, v in week[str(social_day)].items() if v == "free" and w in ("evening", "afternoon")]
    if free:
        week[str(social_day)][free[0]] = "social_other"
    return {"schedule_type": schedule_type, "week": week, "hobby_slots": hobby_slots,
            "irregular": bool(pat.get("irregular", False))}


def generate_persona(persona_seed: int, slot: int, gender: str, personality: dict[str, float],
                     age_min: int, age_max: int, used_names: set[str] | None = None) -> dict[str, Any]:
    """slot = 0 for persona 1 (role A), 1 for persona 2 (role B)."""
    rng = random.Random(persona_seed * 7 + slot * 104729 + 13)
    used = used_names or set()
    for _ in range(50):
        first = rng.choice(pools.FIRST_NAMES[gender])
        if first not in used:
            break
    surname = rng.choice(pools.SURNAMES)
    name = f"{first} {surname}"
    age = rng.randint(age_min, age_max)
    occupation, schedule_type, education = rng.choice(pools.OCCUPATIONS)
    hobbies = _hobbies(rng, personality)
    friends = rng.sample(pools.FRIEND_NAMES, 4)
    roles = rng.sample(pools.NPC_ROLES, 4)
    network = [{"name": f, "relation": r} for f, r in zip(friends, roles, strict=True)]
    conflict_style = ("tends to say plainly when they disagree" if personality["conflict_tolerance"] > 0.6
                      else "prefers to disagree gently and diplomatically" if personality["agreeableness"] > 0.55
                      else "will argue a point they care about but drops minor ones")
    comm_style = ("writes in short, quick messages" if personality["extraversion"] > 0.6 and personality["conscientiousness"] < 0.5
                  else "writes thoughtful, longer messages" if personality["openness"] > 0.6
                  else "writes in a plain, friendly way")
    bio: dict[str, Any] = {
        "name": name, "first_name": first, "age": age, "gender": gender, "pronouns": pools.PRONOUNS[gender],
        "occupation": occupation, "education": education, "background": rng.choice(pools.REGIONS),
        "family": rng.choice(pools.FAMILY), "living_situation": rng.choice(pools.LIVING),
        "personal_history": (f"Became a {occupation.split(' at ')[0]} after {education}; "
                             f"{rng.choice(['enjoys the work most days', 'has mixed feelings about the job lately', 'is proud of how far they have come'])}."),
        "values": rng.sample(pools.VALUES, 3), "beliefs": rng.sample(pools.BELIEFS, 2),
        "ambitions": rng.choice(pools.LONG_GOALS), "hobbies": hobbies,
        "interests": rng.sample(pools.INTERESTS, 4), "social_network": network,
        "communication_style": comm_style, "preferred_activities": rng.sample(pools.JOYS, 2),
        "dislikes": rng.sample(pools.DISLIKES, 2), "boundaries": rng.sample(pools.BOUNDARIES, 1),
        "stressors": rng.sample(pools.STRESSORS, 2), "enjoyment_sources": rng.sample(pools.JOYS, 2),
        "conflict_tendencies": conflict_style, "strengths": rng.sample(pools.STRENGTHS, 2),
        "vulnerabilities": rng.sample(pools.VULNERABILITIES, 2), "commitments": rng.sample(pools.COMMITMENTS, 1),
    }
    goals = {
        "short_term": [{"id": f"g{i}", "text": g, "progress": 0.0} for i, g in enumerate(rng.sample(pools.SHORT_GOALS, 2))],
        "long_term": [{"id": "L0", "text": bio["ambitions"], "progress": 0.0}],
    }
    routine = build_routine(rng, schedule_type, hobbies, personality)
    return {"biography": bio, "goals": goals, "routine": routine}


def biography_text(bio: dict[str, Any]) -> str:
    net = ", ".join(f"{n['name']} ({n['relation']})" for n in bio["social_network"])
    return (
        f"You are {bio['name']}, {bio['age']}, {bio['pronouns']}. You work as a {bio['occupation']} "
        f"({bio['education']}). You {bio['background'].replace('their', 'your')}. Family: you "
        f"{bio['family'].replace('their', 'your')}. You {bio['living_situation']}. {bio['personal_history']}\n"
        f"Values: {', '.join(bio['values'])}. You {bio['beliefs'][0]}, and you {bio['beliefs'][1]}.\n"
        f"Hobbies: {', '.join(bio['hobbies'])}. Interests: {', '.join(bio['interests'])}.\n"
        f"People in your life: {net}. Commitments: you {bio['commitments'][0]}.\n"
        f"You enjoy {', '.join(bio['enjoyment_sources'])}; you dislike {', '.join(bio['dislikes'])}. "
        f"Stressors lately: {', '.join(bio['stressors'])}. Strengths: {', '.join(bio['strengths'])}. "
        f"Weak spots: you {bio['vulnerabilities'][0]} and {bio['vulnerabilities'][1]}. "
        f"Boundary: you {bio['boundaries'][0]}. In disagreements you {bio['conflict_tendencies'].replace('tends', 'tend').replace('prefers', 'prefer')}. "
        f"You {bio['communication_style'].replace('writes', 'write')}. Long-term ambition: {bio['ambitions']}."
    ).replace("they have", "you have").replace("their", "your")
