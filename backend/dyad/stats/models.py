"""Model-based analyses (statsmodels): longitudinal MLM, APIM, GEE for counts/binary, Cox PH.

All functions return tidy dicts with coefficients, CIs, diagnostics and warnings and never
raise on estimation failure (failure is reported as a result).
"""
from __future__ import annotations

import warnings
from typing import Any

import numpy as np
import pandas as pd

STYLE_ORDER = ["secure", "anxious", "avoidant", "neutral"]


def _tidy(res, names=None) -> list[dict[str, Any]]:
    params = res.params
    ci = res.conf_int()
    pv = getattr(res, "pvalues", None)
    se = getattr(res, "bse", None)
    out = []
    for k in params.index:
        if names and k not in names:
            continue
        out.append({"term": str(k), "estimate": float(params[k]),
                    "se": float(se[k]) if se is not None and k in se else None,
                    "ci95": [float(ci.loc[k, 0]), float(ci.loc[k, 1])],
                    "p": float(pv[k]) if pv is not None and k in pv and not np.isnan(pv[k]) else None})
    return out


def _ref(df: pd.DataFrame, col: str, preferred: str) -> str:
    levels = list(pd.unique(df[col].dropna()))
    return preferred if preferred in levels else (levels[0] if levels else preferred)


def longitudinal_mlm(daily: pd.DataFrame, metric: str, dyad_level: bool = True) -> dict[str, Any]:
    """value ~ C(condition) * day_c (+ block) with random intercept for the run (dyad).
    For agent-level daily metrics the run is still the grouping factor and agent enters as a
    variance component within run."""
    import statsmodels.formula.api as smf

    d = daily[daily.metric == metric].copy()
    d = d[d.agent_id.isna()] if dyad_level else d[d.agent_id.notna()]
    d = d.dropna(subset=["value"])
    if d.empty or d.run_id.nunique() < 3 or d.condition.nunique() < 2:
        return {"available": False, "reason": "need ≥3 runs and ≥2 conditions", "n_runs": int(d.run_id.nunique())}
    d["day_c"] = d["day"] - d["day"].mean()
    ref = _ref(d, "condition", "secure_secure")
    formula = f"value ~ C(condition, Treatment('{ref}')) * day_c"
    if d.block.nunique() > 1:
        formula += " + C(block)"
    vc = {"agent": "0 + C(agent_id)"} if not dyad_level else None
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        try:
            res = smf.mixedlm(formula, d, groups=d["run_id"], vc_formula=vc).fit(reml=True, method=["lbfgs", "powell"])
        except Exception as e:  # noqa: BLE001
            return {"available": False, "reason": f"estimation failed: {e}"}
    return {"available": True, "model": "MixedLM (REML)", "formula": formula + " + (1|run)" + (" + vc(agent)" if vc else ""),
            "reference_condition": ref, "n_obs": int(res.nobs), "n_groups": int(d.run_id.nunique()),
            "converged": bool(res.converged), "coefficients": _tidy(res),
            "random_effect_variance": float(res.cov_re.iloc[0, 0]) if res.cov_re.size else None,
            "residual_variance": float(res.scale), "warnings": [str(x.message)[:200] for x in w][:5]}


def apim(agent_df: pd.DataFrame, outcome: str, covariates: bool = True) -> dict[str, Any]:
    """Actor–Partner Interdependence Model (Kenny, Kashy & Cook 2006) via MixedLM:
    outcome ~ actor_style + partner_style (+ personality) + random intercept for dyad run.
    Actor×partner interaction is added when the design has enough cells."""
    import statsmodels.formula.api as smf

    if outcome not in agent_df:
        return {"available": False, "reason": f"{outcome} not in data"}
    d = agent_df.dropna(subset=[outcome]).copy()
    d = d[(d.actor_style != "neutral") & (d.partner_style != "neutral")]
    baseline = {"sr_partner_attachment_anxiety_final": "sr_general_attachment_anxiety_first",
                "sr_partner_attachment_avoidance_final": "sr_general_attachment_avoidance_first"}.get(outcome)
    if baseline:
        if baseline not in d:
            return {"available": False, "reason": f"missing baseline covariate {baseline}"}
        d = d.dropna(subset=[baseline])
    if d.run_id.nunique() < 4 or d.actor_style.nunique() < 2:
        return {"available": False, "reason": "need ≥4 dyad runs and ≥2 actor styles", "n_runs": int(d.run_id.nunique())}
    ra = _ref(d, "actor_style", "secure")
    rp = _ref(d, "partner_style", "secure")
    formula = f"{outcome} ~ C(actor_style, Treatment('{ra}')) + C(partner_style, Treatment('{rp}'))"
    cells = d.groupby(["actor_style", "partner_style"]).run_id.nunique()
    interaction = len(cells) == d.actor_style.nunique() * d.partner_style.nunique() and cells.min() >= 2
    if interaction:
        formula = f"{outcome} ~ C(actor_style, Treatment('{ra}')) * C(partner_style, Treatment('{rp}'))"
    if covariates:
        for c in ("p_extraversion", "p_neuroticism", "p_agreeableness"):
            if c in d and d[c].notna().all() and d[c].std() > 0:
                formula += f" + {c}"
    formula += " + C(role)"
    if baseline and d[baseline].nunique() > 1:
        formula += f" + {baseline}"
    if d.block.nunique() > 1:
        formula += " + C(block)"
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        try:
            res = smf.mixedlm(formula, d, groups=d["run_id"]).fit(reml=True, method=["lbfgs", "powell"])
        except Exception as e:  # noqa: BLE001
            return {"available": False, "reason": f"estimation failed: {e}", "formula": formula}
    coefs = _tidy(res)
    for c in coefs:
        c["effect_type"] = ("actor×partner" if ":" in c["term"] and "actor_style" in c["term"] and "partner_style" in c["term"]
                            else "actor" if "actor_style" in c["term"] else "partner" if "partner_style" in c["term"]
                            else "covariate")
    return {"available": True, "model": "APIM via MixedLM (REML)", "formula": formula + " + (1|dyad run)",
            "reference_actor": ra, "reference_partner": rp, "interaction_included": interaction,
            "n_agents": int(len(d)), "n_dyad_runs": int(d.run_id.nunique()), "converged": bool(res.converged),
            "coefficients": coefs, "dyad_variance": float(res.cov_re.iloc[0, 0]) if res.cov_re.size else None,
            "residual_variance": float(res.scale),
            "icc_dyad": (float(res.cov_re.iloc[0, 0]) / (float(res.cov_re.iloc[0, 0]) + float(res.scale))
                         if res.cov_re.size and (float(res.cov_re.iloc[0, 0]) + float(res.scale)) > 0 else None),
            "warnings": [str(x.message)[:200] for x in w][:5]}


def gee_counts(dyad_df: pd.DataFrame, outcome: str, family: str = "poisson", offset_col: str | None = "duration_days"
               ) -> dict[str, Any]:
    """Dyad-level count/binary outcome by condition; GEE with exchangeable correlation within persona block."""
    import statsmodels.api as sm
    import statsmodels.formula.api as smf

    if outcome not in dyad_df:
        return {"available": False, "reason": f"{outcome} not in data"}
    d = dyad_df.dropna(subset=[outcome]).copy()
    if len(d) < 4 or d.condition.nunique() < 2:
        return {"available": False, "reason": "need ≥4 runs and ≥2 conditions"}
    ref = _ref(d, "condition", "secure_secure")
    fam = sm.families.Poisson() if family == "poisson" else sm.families.Binomial()
    kw = {}
    if family == "poisson" and offset_col and offset_col in d:
        kw["offset"] = np.log(d[offset_col].astype(float))
    groups = d["block"] if d.block.nunique() > 1 else d["run_id"]
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        try:
            res = smf.gee(f"{outcome} ~ C(condition, Treatment('{ref}'))", groups=groups, data=d, family=fam,
                          cov_struct=sm.cov_struct.Exchangeable(), **kw).fit()
        except Exception as e:  # noqa: BLE001
            return {"available": False, "reason": f"estimation failed: {e}"}
    coefs = _tidy(res)
    for c in coefs:
        c["exp_estimate"] = float(np.exp(c["estimate"]))
        c["exp_ci95"] = [float(np.exp(c["ci95"][0])), float(np.exp(c["ci95"][1]))]
    return {"available": True, "model": f"GEE ({family}, exchangeable within {'block' if d.block.nunique() > 1 else 'run'})",
            "reference_condition": ref, "n": int(len(d)), "coefficients": coefs,
            "interpretation": "exp(estimate) = rate ratio" if family == "poisson" else "exp(estimate) = odds ratio",
            "warnings": [str(x.message)[:200] for x in w][:5]}


def cox_ph(times: np.ndarray, events: np.ndarray, conditions: pd.Series, strata: pd.Series | None = None
           ) -> dict[str, Any]:
    import statsmodels.api as sm

    if events.sum() < 3 or conditions.nunique() < 2:
        return {"available": False, "reason": "need ≥3 events and ≥2 conditions"}
    if conditions.value_counts().min() < 2:
        return {"available": False, "reason": "need ≥2 dyads per condition (single-dyad cells cause quasi-separation)"}
    ref = "secure_secure" if "secure_secure" in set(conditions) else sorted(set(conditions))[0]
    X = pd.get_dummies(conditions, drop_first=False).astype(float)
    X = X.drop(columns=[ref])
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        try:
            kw = {"strata": strata.to_numpy()} if strata is not None and strata.nunique() > 1 else {}
            res = sm.PHReg(times, X, status=events, ties="efron", **kw).fit()
        except Exception as e:  # noqa: BLE001
            return {"available": False, "reason": f"estimation failed: {e}"}
    ci = res.conf_int()
    if not np.all(np.isfinite(res.params)) or np.any(np.abs(res.params) > 15) or not np.all(np.isfinite(ci)):
        return {"available": False, "reason": "non-finite or extreme estimates (quasi-separation); too few events per condition"}
    coefs = [{"term": str(name), "log_hr": float(res.params[i]), "hr": float(np.exp(res.params[i])),
              "hr_ci95": [float(np.exp(ci[i][0])), float(np.exp(ci[i][1]))], "p": float(res.pvalues[i])}
             for i, name in enumerate(X.columns)]
    return {"available": True, "model": "Cox PH (Efron ties" + (", stratified by block)" if strata is not None and strata.nunique() > 1 else ")"),
            "reference_condition": ref, "coefficients": coefs, "n": int(len(times)), "events": int(events.sum()),
            "warnings": [str(x.message)[:200] for x in w][:5]}
