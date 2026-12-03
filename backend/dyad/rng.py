"""Deterministic, order-independent randomness.

All random streams are derived from a master seed plus a *path* of keys via SHA-256,
so adding a new random draw in one component never shifts the draws of another.
"""
from __future__ import annotations

import hashlib
import json
import random
from typing import Any

import numpy as np


def derive_seed(master_seed: int, *path: Any) -> int:
    payload = json.dumps([int(master_seed), *[str(p) for p in path]], separators=(",", ":"))
    return int.from_bytes(hashlib.sha256(payload.encode()).digest()[:8], "big") & ((1 << 63) - 1)


def py_rng(master_seed: int, *path: Any) -> random.Random:
    return random.Random(derive_seed(master_seed, *path))


def np_rng(master_seed: int, *path: Any) -> np.random.Generator:
    return np.random.default_rng(derive_seed(master_seed, *path))


def stable_hash(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str, separators=(",", ":")).encode()).hexdigest()
