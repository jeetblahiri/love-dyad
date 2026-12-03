"""Model price registry (providers/models.yaml)."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import yaml

PRICE_FILE = Path(__file__).with_name("models.yaml")


@lru_cache(maxsize=1)
def price_table() -> dict:
    return yaml.safe_load(PRICE_FILE.read_text()) or {}


def get_price(provider: str, model: str) -> dict[str, float] | None:
    if provider == "codex":
        # ChatGPT-managed usage has no metered API spend in DYAD's USD ledger.
        return {"input": 0.0, "output": 0.0}
    return (price_table().get(provider) or {}).get(model)


def compute_cost(provider: str, model: str, input_tokens: int, output_tokens: int,
                 cache_read: int = 0, cache_write: int = 0) -> float:
    p = get_price(provider, model)
    if p is None:
        raise KeyError(f"No price configured for {provider}/{model} in providers/models.yaml")
    return (input_tokens * p["input"] + output_tokens * p["output"] + cache_read * p.get("cache_read", p["input"])
            + cache_write * p.get("cache_write", p["input"])) / 1_000_000.0
