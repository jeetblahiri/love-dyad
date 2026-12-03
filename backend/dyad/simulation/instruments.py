"""Non-reactive self-report instruments.

Administered as forked calls: the agent answers with its full context, but responses are
stored only in `instrument_responses` (research_only) and NEVER enter memory, state or any
later prompt (measurement reactivity control). Set instruments.reactive=true only for an
explicit reactivity ablation (responses are then appended to the agent's day log).
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

DIR = Path(__file__).with_name("instruments")


@lru_cache(maxsize=8)
def load_item_set(name: str) -> dict[str, Any]:
    path = DIR / f"{name}.yaml"
    if not path.exists():
        raise FileNotFoundError(f"instrument set {name} not found in {DIR}")
    return yaml.safe_load(path.read_text())


def instruments_for(item_set: str, occasion: str) -> dict[str, dict[str, Any]]:
    data = load_item_set(item_set)
    return {k: v for k, v in data["instruments"].items() if occasion in v["when"]}


def score(instrument: dict[str, Any], answers: dict[str, int]) -> dict[str, float]:
    by_dim: dict[str, list[float]] = {}
    for item in instrument["items"]:
        v = answers.get(item["id"])
        if v is None:
            continue
        val = 8 - v if item.get("reverse") else v
        by_dim.setdefault(item["dimension"], []).append(float(val))
    return {d: round(sum(vs) / len(vs), 4) for d, vs in by_dim.items()}
