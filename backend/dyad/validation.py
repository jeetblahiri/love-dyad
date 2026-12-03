"""Pipeline validation with synthetic agents (positive & negative controls).

Positive control: attachment.channel=prompt → the mock agents carry planted effects (see
providers/mock.py). The pipeline must recover them: anxious > secure on baseline self-reported
attachment anxiety; avoidant > secure on avoidance; anxious actors initiate more than avoidant ones.
Negative control: attachment.channel=none → no planted effects; estimates should be compatible with 0.
These are checks of the *measurement and analysis pipeline*, not findings about LLMs.
"""
from __future__ import annotations

import json
from typing import Any

import numpy as np

from dyad.config import ExperimentConfig
from dyad.db.base import session_scope
from dyad.settings import get_settings
from dyad.simulation.population import create_experiment, generate_population
from dyad.simulation.runner import SimulationRunner
from dyad.stats.data import agent_level

CHECKS = [
    ("sr_general_attachment_anxiety_first", "anxious", "secure", +1),
    ("sr_general_attachment_avoidance_first", "avoidant", "secure", +1),
    ("initiations", "anxious", "avoidant", +1),
]


def _cluster_boot_diff(df, metric: str, hi: str, lo: str, rng: np.random.Generator, n: int = 4000
                       ) -> tuple[float, list[float]] | None:
    """Block-level contrast (agents are nested in dyads and blocks; treating agents as independent
    underestimates the variance and inflates false positives)."""
    d = df.dropna(subset=[metric])
    blocks = sorted(d.block.unique())
    per = {b: (d[(d.block == b) & (d.actor_style == hi)][metric].to_numpy(float),
               d[(d.block == b) & (d.actor_style == lo)][metric].to_numpy(float)) for b in blocks}
    per = {b: v for b, v in per.items() if len(v[0]) and len(v[1])}
    if len(per) < 2:
        return None
    keys = list(per)

    def stat(sample):
        h = np.concatenate([per[k][0] for k in sample])
        l = np.concatenate([per[k][1] for k in sample])
        return h.mean() - l.mean()

    est = float(stat(keys))
    # Few clusters: percentile bootstrap is anti-conservative → t-interval on block-level differences.
    diffs = np.array([per[k][0].mean() - per[k][1].mean() for k in keys])
    from scipy import stats as st

    half = float(st.t.ppf(0.975, len(diffs) - 1) * diffs.std(ddof=1) / np.sqrt(len(diffs)))
    return est, [float(diffs.mean() - half), float(diffs.mean() + half)]


def run_arm(channel: str, blocks: int, days: int, seed: int) -> dict[str, Any]:
    cfg = ExperimentConfig.model_validate({
        "experiment": {"name": f"Pipeline validation ({channel})", "duration_days": days, "seed": seed},
        "conditions": ["secure_secure", "anxious_anxious", "avoidant_avoidant", "anxious_avoidant"],
        "assignment": {"blocks": blocks}, "attachment": {"channel": channel},
        "observer": {"weekly_assessment": False}, "instruments": {"schedule_days": [0]},
        "simulation": {"probes": {"separation_reunion": {"enabled": False}}},
    })
    with session_scope() as s:
        exp = create_experiment(s, cfg)
        runs = generate_population(s, exp)
        exp_id, run_ids = exp.id, [r.id for r in runs]
    for rid in run_ids:
        SimulationRunner(rid).run()
    ag = agent_level(exp_id)
    rng = np.random.default_rng(seed)
    out = {"experiment_id": exp_id, "channel": channel, "n_runs": len(run_ids), "checks": []}
    for metric, hi, lo, sign in CHECKS:
        res = _cluster_boot_diff(ag, metric, hi, lo, rng)
        if res is None:
            out["checks"].append({"metric": metric, "available": False})
            continue
        est, ci = res
        out["checks"].append({"metric": metric, "contrast": f"{hi} − {lo}", "estimate": est, "ci95": ci,
                              "interval": "t-interval on block-level paired differences (df = blocks − 1)",
                              "recovered": bool(ci[0] > 0) if sign > 0 else bool(ci[1] < 0),
                              "ci_includes_zero": bool(ci[0] <= 0 <= ci[1])})
    return out


def validate_pipeline(blocks: int = 6, days: int = 14, seed: int = 777) -> dict[str, Any]:
    pos = run_arm("prompt", blocks, days, seed)
    neg = run_arm("none", blocks, days, seed)
    summary = {
        "positive_control_recovered": all(c.get("recovered", False) for c in pos["checks"]),
        "negative_control_evaluable": all(c.get("available", True) for c in neg["checks"]),
        "negative_control_false_positives": sum(1 for c in neg["checks"] if c.get("available", True)
                                                and not c.get("ci_includes_zero")),
        "positive": pos, "negative": neg,
        "note": "Synthetic agents with planted effects; validates measurement & analysis only.",
    }
    out = get_settings().export_dir / "validation"
    out.mkdir(parents=True, exist_ok=True)
    (out / "pipeline_validation.json").write_text(json.dumps(summary, indent=1))
    return summary
