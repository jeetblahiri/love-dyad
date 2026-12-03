"""Exploratory, rule-based trajectory classification (labels are descriptive, never targets).

Input: daily dyad message counts + run metrics. Output: primary label, secondary flags and an
uncertainty score (distance of the deciding statistic from its threshold, scaled to [0,1]; low
values = borderline). Labels never feed back into the simulation.
"""
from __future__ import annotations

from typing import Any

import numpy as np

RULES_VERSION = "1.0.0"
LABELS = ("no_contact", "stable_low", "gradual_increase", "gradual_decrease", "early_spike_decline", "intermittent",
          "stable_high", "termination")


def classify(daily_messages: list[float], run: dict[str, Any]) -> dict[str, Any]:
    x = np.asarray(daily_messages, dtype=float)
    n = len(x)
    flags: list[str] = []
    if n == 0 or x.sum() == 0:
        return {"label": "no_contact", "flags": [], "confidence": 1.0, "rules_version": RULES_VERSION}
    third = max(1, n // 3)
    early, late = x[:third].mean(), x[-third:].mean()
    mean = x.mean()
    slope = float(np.polyfit(np.arange(n), x, 1)[0]) if n >= 3 else 0.0
    rel_slope = slope * n / (mean + 1e-9)          # total change over run relative to mean level
    active_share = float((x > 0).mean())
    peak_day = int(x.argmax())
    if run.get("relationship_termination"):
        label, margin = "termination", 1.0
    elif early > 2.5 * max(late, 0.25) and peak_day < third and early >= 3:
        label, margin = "early_spike_decline", min(1.0, (early / max(late, 0.25) - 2.5) / 2.5)
    elif rel_slope > 0.6:
        label, margin = "gradual_increase", min(1.0, (rel_slope - 0.6) / 0.6)
    elif rel_slope < -0.6:
        label, margin = "gradual_decrease", min(1.0, (-rel_slope - 0.6) / 0.6)
    elif active_share < 0.45:
        label, margin = "intermittent", min(1.0, (0.45 - active_share) / 0.25)
    elif mean >= 4:
        label, margin = "stable_high", min(1.0, (mean - 4) / 4)
    else:
        label, margin = "stable_low", min(1.0, (4 - mean) / 4)
    if (run.get("initiation_asymmetry") or 0) > 0.6 and (run.get("initiations_total") or 0) >= 4:
        flags.append("persistent_asymmetry")
    if (run.get("conflict_count") or 0) >= 3:
        flags.append("conflict_dominated")
    if (run.get("repair_rate") or 0) >= 0.5 and (run.get("conflict_count") or 0) >= 1:
        flags.append("repair_oriented")
    if run.get("reconnected"):
        flags.append("reconnection")
    return {"label": label, "flags": flags, "confidence": round(float(margin), 3), "rules_version": RULES_VERSION,
            "stats": {"early": float(early), "late": float(late), "mean": float(mean), "relative_slope": rel_slope,
                      "active_share": active_share}}
