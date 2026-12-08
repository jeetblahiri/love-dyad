"""Component version registry.

Every run manifest records these versions. Bump the relevant version whenever the
behaviour of a component changes in a way that could alter experimental outcomes.
"""
from __future__ import annotations

import hashlib
from functools import lru_cache
from pathlib import Path

PROTOCOL_VERSION = "1.1.0"            # 1.1 = brief + docs/spec_review_and_improvements.md
SIMULATION_ENGINE_VERSION = "1.1.0"
AGENT_ARCHITECTURE_VERSION = "1.0.0"
MEMORY_ARCHITECTURE_VERSION = "1.0.0"
STATE_ENGINE_VERSION = "1.0.0"
RELATIONSHIP_ENGINE_VERSION = "1.0.0"
ATTACHMENT_PARAMETER_VERSION = "1.0.0"
ATTACHMENT_MAPPING_VERSION = "1.0.0"
PERSONALITY_SAMPLER_VERSION = "1.0.0"
BIOGRAPHY_GENERATOR_VERSION = "1.0.0"
EVENT_SCHEDULE_VERSION = "1.1.0"
METRIC_VERSION = "1.2.0"
OBSERVER_VERSION = "1.0.0"
MILESTONE_DETECTOR_VERSION = "1.0.0"
CONFLICT_DETECTOR_VERSION = "1.0.0"
INSTRUMENT_VERSION = "1.1.0"
MOCK_PROVIDER_VERSION = "1.0.0"
BENCHMARK_VERSION = "1.0.0"
STATISTICS_VERSION = "1.1.0"


def all_versions() -> dict[str, str]:
    return {k.lower(): v for k, v in globals().items() if k.endswith("_VERSION") and isinstance(v, str)}


@lru_cache(maxsize=1)
def code_hash() -> str:
    """SHA-256 over all Python source files of the package (stable, order-independent of FS)."""
    root = Path(__file__).resolve().parent
    h = hashlib.sha256()
    for p in sorted(root.rglob("*.py")):
        if "__pycache__" in p.parts:
            continue
        h.update(str(p.relative_to(root)).encode())
        h.update(p.read_bytes())
    for p in sorted(root.rglob("*.yaml")):
        h.update(str(p.relative_to(root)).encode())
        h.update(p.read_bytes())
    return h.hexdigest()
