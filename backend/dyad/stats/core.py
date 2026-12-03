"""Core statistics: descriptives, dyad-level bootstrap, effect sizes, multiplicity, survival, power.

Resampling unit is always the dyad run (or the persona block in the blocked design) — never
individual messages or days.
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats


# ---- descriptives ------------------------------------------------------------------------------
def describe(values: pd.Series) -> dict[str, Any]:
    v = pd.to_numeric(values, errors="coerce").dropna().to_numpy(dtype=float)
    n = len(v)
    if n == 0:
        return {"n": 0}
    out: dict[str, Any] = {"n": n, "mean": float(v.mean()), "median": float(np.median(v)), "min": float(v.min()),
                           "max": float(v.max()), "q1": float(np.percentile(v, 25)), "q3": float(np.percentile(v, 75))}
    out["iqr"] = out["q3"] - out["q1"]
    if n > 1:
        sd = float(v.std(ddof=1))
        out["sd"] = sd
        h = stats.t.ppf(0.975, n - 1) * sd / math.sqrt(n)
        out["ci95_t"] = [out["mean"] - h, out["mean"] + h]
    else:
        out["sd"] = None
        out["ci95_t"] = None
    return out


def describe_by(df: pd.DataFrame, outcome: str, group: str = "condition") -> dict[str, Any]:
    if outcome not in df:
        return {}
    return {str(k): describe(g[outcome]) for k, g in df.groupby(group)}


# ---- bootstrap ---------------------------------------------------------------------------------
def bootstrap_mean_ci(values: np.ndarray, n_boot: int, rng: np.random.Generator, alpha: float = 0.05
                      ) -> list[float] | None:
    v = values[~np.isnan(values)]
    if len(v) < 2:
        return None
    idx = rng.integers(0, len(v), size=(n_boot, len(v)))
    means = v[idx].mean(axis=1)
    return [float(np.quantile(means, alpha / 2)), float(np.quantile(means, 1 - alpha / 2))]


def bootstrap_diff(df: pd.DataFrame, outcome: str, cond_a: str, cond_b: str, n_boot: int, seed: int,
                   paired_by: str | None = None) -> dict[str, Any]:
    """Difference in means (b − a). If paired_by (e.g. 'block') is given, resample blocks with replacement
    and compute mean within-block differences (blocked design); otherwise resample dyads within condition."""
    rng = np.random.default_rng(seed)
    d = df[[c for c in {outcome, "condition", paired_by} if c]].copy()
    d[outcome] = pd.to_numeric(d[outcome], errors="coerce")
    if paired_by:
        piv = d[d.condition.isin([cond_a, cond_b])].groupby([paired_by, "condition"])[outcome].mean().unstack()
        if cond_a not in piv or cond_b not in piv:
            return {"available": False}
        diffs = (piv[cond_b] - piv[cond_a]).dropna().to_numpy()
        if len(diffs) == 0:
            return {"available": False}
        est = float(diffs.mean())
        if len(diffs) < 2:
            return {"available": True, "estimate": est, "ci95": None, "n_blocks": len(diffs), "design": "paired_blocks"}
        boots = diffs[rng.integers(0, len(diffs), (n_boot, len(diffs)))].mean(axis=1)
        half = float(stats.t.ppf(0.975, len(diffs) - 1) * diffs.std(ddof=1) / math.sqrt(len(diffs)))
        return {"available": True, "estimate": est, "ci95": [float(np.quantile(boots, .025)), float(np.quantile(boots, .975))],
                "ci95_t": [est - half, est + half], "n_blocks": len(diffs), "design": "paired_blocks",
                "small_cluster_warning": len(diffs) < 10}
    a = d.loc[d.condition == cond_a, outcome].dropna().to_numpy()
    b = d.loc[d.condition == cond_b, outcome].dropna().to_numpy()
    if len(a) == 0 or len(b) == 0:
        return {"available": False}
    est = float(b.mean() - a.mean())
    if len(a) < 2 or len(b) < 2:
        return {"available": True, "estimate": est, "ci95": None, "n_a": len(a), "n_b": len(b), "design": "independent"}
    boots = b[rng.integers(0, len(b), (n_boot, len(b)))].mean(1) - a[rng.integers(0, len(a), (n_boot, len(a)))].mean(1)
    va, vb = a.var(ddof=1) / len(a), b.var(ddof=1) / len(b)
    se = math.sqrt(va + vb)
    df = (va + vb) ** 2 / ((va ** 2) / (len(a) - 1) + (vb ** 2) / (len(b) - 1)) if se > 0 else len(a) + len(b) - 2
    half = float(stats.t.ppf(0.975, df) * se)
    return {"available": True, "estimate": est, "ci95": [float(np.quantile(boots, .025)), float(np.quantile(boots, .975))],
            "ci95_t": [est - half, est + half], "n_a": len(a), "n_b": len(b), "design": "independent",
            "small_cluster_warning": min(len(a), len(b)) < 10}


# ---- effect sizes ------------------------------------------------------------------------------
def hedges_g(a: np.ndarray, b: np.ndarray) -> dict[str, Any]:
    a, b = a[~np.isnan(a)], b[~np.isnan(b)]
    na, nb = len(a), len(b)
    if na < 2 or nb < 2:
        return {"g": None, "ci95": None}
    sp = math.sqrt(((na - 1) * a.var(ddof=1) + (nb - 1) * b.var(ddof=1)) / (na + nb - 2))
    if sp == 0:
        return {"g": None, "ci95": None, "note": "zero pooled SD"}
    d = (b.mean() - a.mean()) / sp
    j = 1 - 3 / (4 * (na + nb) - 9)
    g = d * j
    se = math.sqrt((na + nb) / (na * nb) + g * g / (2 * (na + nb)))
    return {"g": float(g), "ci95": [float(g - 1.96 * se), float(g + 1.96 * se)], "se": float(se)}


def cliffs_delta(a: np.ndarray, b: np.ndarray) -> float | None:
    a, b = a[~np.isnan(a)], b[~np.isnan(b)]
    if len(a) == 0 or len(b) == 0:
        return None
    gt = sum((x > y) for x in b for y in a)
    lt = sum((x < y) for x in b for y in a)
    return float((gt - lt) / (len(a) * len(b)))


# ---- multiplicity -----------------------------------------------------------------------------
def adjust_pvalues(p: list[float | None], method: str) -> list[float | None]:
    idx = [i for i, v in enumerate(p) if v is not None and not math.isnan(v)]
    vals = np.array([p[i] for i in idx], dtype=float)
    m = len(vals)
    out: list[float | None] = [None] * len(p)
    if m == 0 or method == "none":
        return list(p)
    order = np.argsort(vals)
    adj = np.empty(m)
    if method == "bonferroni":
        adj = np.minimum(vals * m, 1.0)
    elif method == "holm":
        running = 0.0
        for rank, i in enumerate(order):
            running = max(running, (m - rank) * vals[i])
            adj[i] = min(1.0, running)
    elif method == "fdr_bh":
        running = 1.0
        for rank in range(m - 1, -1, -1):
            i = order[rank]
            running = min(running, vals[i] * m / (rank + 1))
            adj[i] = min(1.0, running)
    else:
        raise ValueError(method)
    for k, i in enumerate(idx):
        out[i] = float(adj[k])
    return out


# ---- survival ----------------------------------------------------------------------------------
def kaplan_meier(times: np.ndarray, events: np.ndarray) -> list[dict[str, float]]:
    """times: day of event or censoring; events: 1=event, 0=censored."""
    order = np.argsort(times, kind="stable")
    t, e = times[order], events[order]
    at_risk = len(t)
    s = 1.0
    out = [{"time": 0.0, "survival": 1.0, "at_risk": at_risk}]
    for ut in np.unique(t):
        d = int(e[t == ut].sum())
        n_ut = int((t == ut).sum())
        if d:
            s *= 1 - d / at_risk
            out.append({"time": float(ut), "survival": float(s), "at_risk": at_risk, "events": d})
        at_risk -= n_ut
    return out


def logrank(times: np.ndarray, events: np.ndarray, groups: np.ndarray) -> dict[str, Any]:
    labels = list(pd.unique(groups))
    if len(labels) < 2:
        return {"available": False}
    k = len(labels)
    O = np.zeros(k)
    E = np.zeros(k)
    V = np.zeros((k, k))
    for ut in np.unique(times[events == 1]):
        at_risk = times >= ut
        n = at_risk.sum()
        d = ((times == ut) & (events == 1)).sum()
        if n < 2:
            continue
        nj = np.array([(at_risk & (groups == g)).sum() for g in labels])
        dj = np.array([((times == ut) & (events == 1) & (groups == g)).sum() for g in labels])
        O += dj
        E += d * nj / n
        V += (d * (n - d) / (n * n * (n - 1))) * (np.diag(nj * n) - np.outer(nj, nj))
    if np.allclose(V, 0):
        return {"available": False, "reason": "no events"}
    diff = (O - E)[:-1]
    try:
        chi2 = float(diff @ np.linalg.pinv(V[:-1, :-1]) @ diff)
    except np.linalg.LinAlgError:
        return {"available": False}
    return {"available": True, "chi2": chi2, "df": k - 1, "p": float(stats.chi2.sf(chi2, k - 1)),
            "observed": dict(zip(map(str, labels), O.tolist(), strict=True)),
            "expected": dict(zip(map(str, labels), E.tolist(), strict=True))}


# ---- power / precision -------------------------------------------------------------------------
def simulate_power(effect_d: float, n_per_condition: int, *, blocked: bool, block_sd_share: float = 0.5,
                   alpha: float = 0.05, n_sim: int = 2000, seed: int = 1) -> dict[str, Any]:
    """Monte-Carlo power for a two-condition contrast on a dyad-level outcome (unit total SD).
    blocked=True: paired within persona blocks; block_sd_share = fraction of variance due to persona block."""
    rng = np.random.default_rng(seed)
    hits = 0
    halfwidths = []
    for _ in range(n_sim):
        if blocked:
            bsd = math.sqrt(block_sd_share)
            esd = math.sqrt(1 - block_sd_share)
            blocks = rng.normal(0, bsd, n_per_condition)
            a = blocks + rng.normal(0, esd, n_per_condition)
            b = blocks + effect_d + rng.normal(0, esd, n_per_condition)
            diff = b - a
            if n_per_condition < 2:
                continue
            t, p = stats.ttest_1samp(diff, 0.0)
            halfwidths.append(stats.t.ppf(0.975, n_per_condition - 1) * diff.std(ddof=1) / math.sqrt(n_per_condition))
        else:
            a = rng.normal(0, 1, n_per_condition)
            b = rng.normal(effect_d, 1, n_per_condition)
            if n_per_condition < 2:
                continue
            t, p = stats.ttest_ind(b, a)
            sp = math.sqrt((a.var(ddof=1) + b.var(ddof=1)) / 2)
            halfwidths.append(stats.t.ppf(0.975, 2 * n_per_condition - 2) * sp * math.sqrt(2 / n_per_condition))
        hits += p < alpha
    return {"effect_d": effect_d, "n_per_condition": n_per_condition, "blocked": blocked,
            "block_variance_share": block_sd_share if blocked else None, "alpha": alpha,
            "power": hits / n_sim, "expected_ci_halfwidth_sd_units": float(np.mean(halfwidths)) if halfwidths else None,
            "n_sim": n_sim}


def power_curve(effect_d: float, ns: list[int], blocked: bool, block_sd_share: float = 0.5) -> list[dict[str, Any]]:
    return [simulate_power(effect_d, n, blocked=blocked, block_sd_share=block_sd_share, n_sim=1000) for n in ns]
