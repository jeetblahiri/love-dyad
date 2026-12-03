"""Analysis orchestrator: builds datasets, runs the registered analyses, labels the inferential tier,
attaches warnings (synthetic data, underpowered pilot), stores a StatisticalAnalysis record."""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from sqlalchemy import case, func, select

from dyad.config import ExperimentConfig
from dyad.db.base import session_scope
from dyad.db.models import Conflict, DecisionLog, Experiment, Protocol, Run, StatisticalAnalysis
from dyad.eventlog import verify_chain
from dyad.stats import core, models
from dyad.stats.data import agent_level, daily_long, dyad_level, milestone_frame
from dyad.stats.trajectory import classify
from dyad.versions import STATISTICS_VERSION

DEFAULT_DYAD_OUTCOMES = ["initiation_asymmetry", "messages", "episodes", "active_days", "reciprocity_index",
                         "conflict_count", "repair_rate", "reunion_latency_windows", "sr_closeness_divergence_final",
                         "closeness_divergence_final", "lsm", "engagement_slope", "activities_completed"]
DEFAULT_AGENT_OUTCOMES = ["initiations", "messages_sent", "mean_disclosure_depth", "sr_partner_attachment_anxiety_final",
                          "sr_partner_attachment_avoidance_final", "sr_general_attachment_anxiety_first",
                          "sr_general_attachment_avoidance_first", "partner_directed_share", "independent_actions",
                          "response_latency_mean"]
TTE_MILESTONES = ["first_contact", "first_personal_disclosure", "first_shared_activity", "first_conflict",
                  "first_repair_attempt", "first_extended_separation", "first_reconnection",
                  "first_clear_behavioral_disengagement", "relationship_termination"]


def _tier(cfg: ExperimentConfig, locked: bool, n_min: int) -> str:
    if cfg.experiment.research_mode == "confirmatory" and locked and n_min >= cfg.analysis.min_dyads_per_condition_for_inference:
        return "confirmatory"
    if n_min >= cfg.analysis.min_dyads_per_condition_for_inference and cfg.analysis.inferential:
        return "inferential"
    if n_min >= 3:
        return "exploratory"
    return "descriptive"


def study_cohort(session, experiment_id: str) -> dict[str, Any]:
    """Apply the protocol's run-level criteria once, before fitting any models."""
    runs = session.scalars(select(Run).where(Run.experiment_id == experiment_id)).all()
    counts = {rid: (total, missing) for rid, total, missing in session.execute(
        select(DecisionLog.run_id, func.count(), func.sum(case((DecisionLog.selected_action == "missing", 1), else_=0)))
        .join(Run, Run.id == DecisionLog.run_id).where(Run.experiment_id == experiment_id)
        .group_by(DecisionLog.run_id))}
    included, excluded, incomplete = [], [], []
    for run in runs:
        if run.status != "completed":
            incomplete.append({"run_id": run.id, "status": run.status, "day": run.current_day})
            continue
        reasons = []
        if run.replay_of_run_id:
            reasons.append("replay of an existing run")
        total, missing = counts.get(run.id, (0, 0))
        if total and missing * 5 > total:
            reasons.append("more than 20% missing decisions")
        integrity = verify_chain(session, run.id)
        if not integrity["valid"] or not integrity["events_checked"]:
            reasons.append("event log failed integrity verification or was empty")
        if reasons:
            excluded.append({"run_id": run.id, "reasons": reasons, "missing": missing, "decisions": total})
        else:
            included.append(run.id)
    return {"included_run_ids": included, "excluded_runs": excluded, "incomplete_runs": incomplete}


def run_analysis(experiment_id: str, dyad_outcomes: list[str] | None = None,
                 agent_outcomes: list[str] | None = None, store: bool = True) -> dict[str, Any]:
    with session_scope() as s:
        exp = s.get(Experiment, experiment_id)
        cfg = ExperimentConfig.model_validate(exp.config)
        prot = s.scalar(select(Protocol).where(Protocol.experiment_id == experiment_id))
        locked = bool(prot and prot.locked)
        cohort = study_cohort(s, experiment_id)
    eligible = set(cohort["included_run_ids"])
    dyad_outcomes = dyad_outcomes or DEFAULT_DYAD_OUTCOMES
    agent_outcomes = agent_outcomes or DEFAULT_AGENT_OUTCOMES
    dd = dyad_level(experiment_id)
    warnings: list[str] = []
    if not dd.empty:
        dd = dd[dd.run_id.isin(eligible)]
    if dd.empty:
        return {"available": False, "reason": "no eligible completed runs", "cohort": cohort}
    provenance = sorted(dd.provenance.unique().tolist())
    if "synthetic_mock" in provenance:
        warnings.append("SYNTHETIC MOCK DATA: results validate the pipeline only and are not research findings.")
    observed = dd.groupby("condition").dyad_id.nunique()
    n_by_cond = observed.reindex(cfg.conditions, fill_value=0).to_dict()
    blocked = cfg.assignment.design == "blocked_persona"
    units = dd.groupby("condition").block.nunique() if blocked else observed
    n_min = int(units.reindex(cfg.conditions, fill_value=0).min())
    tier = _tier(cfg, locked, n_min)
    if n_min < cfg.analysis.min_dyads_per_condition_for_inference:
        warnings.append(f"UNDERPOWERED: minimum {n_min} independent {'blocks' if blocked else 'dyads'} per planned condition (< {cfg.analysis.min_dyads_per_condition_for_inference}). "
                        "Inferential statistics are shown for transparency but must not be interpreted as evidence.")
    if 1 < n_min < 10:
        warnings.append("FEW CLUSTERS: with < 10 dyads/blocks per condition, percentile-bootstrap CIs are anti-conservative; "
                        "use the reported t-based intervals (ci95_t).")
    seed = cfg.experiment.seed
    res: dict[str, Any] = {"tier": tier, "provenance": provenance, "n_by_condition": n_by_cond, "n_runs": int(len(dd)),
                           "design": cfg.assignment.design, "cohort": cohort, "warnings": warnings, "statistics_version": STATISTICS_VERSION}
    # descriptives + bootstrap + effect sizes vs secure_secure (and control)
    desc, contrasts = {}, []
    reference = "secure_secure" if "secure_secure" in cfg.conditions else cfg.conditions[0]
    for o in dyad_outcomes:
        if o not in dd:
            continue
        desc[o] = core.describe_by(dd, o)
        for cond, cd in desc[o].items():
            subset = dd[dd.condition == cond]
            v = (subset.groupby("block")[o].mean() if blocked else pd.to_numeric(subset[o], errors="coerce")).to_numpy(dtype=float)
            cd["n_independent_units"] = int(np.isfinite(v).sum())
            if blocked:
                block_summary = core.describe(pd.Series(v))
                cd["mean"] = block_summary.get("mean")
                cd["ci95_t"] = block_summary.get("ci95_t")
            cd["ci95_bootstrap"] = core.bootstrap_mean_ci(v, cfg.analysis.bootstrap_iterations, np.random.default_rng(seed))
        comparisons = [(reference, cond) for cond in cfg.conditions if cond != reference]
        if o == "sr_closeness_divergence_final" and "anxious_avoidant" in cfg.conditions:
            comparisons.extend((c, "anxious_avoidant") for c in ("secure_anxious", "secure_avoidant")
                               if c in cfg.conditions and c != reference)
        for ref, cond in comparisons:
            a = pd.to_numeric(dd.loc[dd.condition == ref, o], errors="coerce").to_numpy(dtype=float)
            b = pd.to_numeric(dd.loc[dd.condition == cond, o], errors="coerce").to_numpy(dtype=float)
            bd = core.bootstrap_diff(dd, o, ref, cond, cfg.analysis.bootstrap_iterations, seed,
                                     paired_by="block" if blocked else None)
            p = None
            try:
                from scipy import stats as st

                if blocked:
                    piv = dd[dd.condition.isin([ref, cond])].groupby(["block", "condition"])[o].mean().unstack().dropna()
                    if len(piv) >= 3 and ref in piv and cond in piv and (piv[cond] - piv[ref]).std() > 0:
                        p = float(st.ttest_rel(piv[cond], piv[ref]).pvalue)
                elif np.sum(~np.isnan(a)) >= 2 and np.sum(~np.isnan(b)) >= 2:
                    p = float(st.ttest_ind(b[~np.isnan(b)], a[~np.isnan(a)], equal_var=False).pvalue)
            except Exception:  # noqa: BLE001
                p = None
            contrasts.append({"outcome": o, "contrast": f"{cond} − {ref}", **bd, "hedges_g": core.hedges_g(a, b),
                              "cliffs_delta": core.cliffs_delta(a, b), "p_unadjusted": p})
    adj = core.adjust_pvalues([c["p_unadjusted"] for c in contrasts], cfg.analysis.multiple_comparison)
    for c, pa in zip(contrasts, adj, strict=True):
        c["p_adjusted"] = pa
        c["adjustment"] = cfg.analysis.multiple_comparison
    res["descriptives"] = desc
    res["contrasts"] = contrasts
    # APIM on agent-level outcomes
    ag = agent_level(experiment_id)
    ag = ag[ag.run_id.isin(eligible)]
    res["apim"] = {o: models.apim(ag, o) for o in agent_outcomes if not ag.empty and o in ag}
    res["agent_descriptives"] = {o: {f"{a}|{p}": core.describe(g[o]) for (a, p), g in ag.groupby(["actor_style", "partner_style"])}
                                 for o in agent_outcomes if not ag.empty and o in ag}
    # GEE counts
    res["gee"] = {o: models.gee_counts(dd, o) for o in ("messages", "episodes", "conflict_count") if o in dd}
    if "reunion_initiated_by_target" in dd:
        res["gee"]["reunion_initiated_by_target"] = models.gee_counts(dd, "reunion_initiated_by_target", family="binomial")
    # longitudinal MLM on daily messages and engine subjective closeness
    daily = daily_long(experiment_id, ["messages", "rel_perceived_closeness", "initiations"])
    daily = daily[daily.run_id.isin(eligible)]
    res["longitudinal"] = {
        "messages": models.longitudinal_mlm(daily, "messages", dyad_level=True) if not daily.empty else {"available": False},
        "rel_perceived_closeness": models.longitudinal_mlm(daily, "rel_perceived_closeness", dyad_level=False)
        if not daily.empty else {"available": False},
    }
    # condition trajectories (mean daily messages ± CI over dyads)
    traj = {}
    if not daily.empty:
        dm = daily[(daily.metric == "messages") & daily.agent_id.isna()]
        for cond, g in dm.groupby("condition"):
            if blocked:
                g = g.groupby(["day", "block"], as_index=False).value.mean()
            per_day = g.groupby("day").value.agg(["mean", "std", "count"]).reset_index()
            traj[cond] = [{"day": int(r.day), "mean": float(r["mean"]),
                           "ci_half": float(1.96 * (r["std"] or 0) / np.sqrt(r["count"])) if r["count"] > 1 else None}
                          for _, r in per_day.iterrows()]
    res["trajectories"] = traj
    # time-to-event
    ms = milestone_frame(experiment_id)
    tte = {}
    for mt in TTE_MILESTONES:
        rows = []
        for _, r in dd.iterrows():
            hit = ms[(ms.run_id == r.run_id) & (ms.milestone_type == mt)] if not ms.empty else ms
            if len(hit):
                rows.append((float(hit.day.min()), 1, r.condition, r.block))
            else:
                rows.append((float(r.duration_days), 0, r.condition, r.block))
        t = np.array([x[0] for x in rows])
        e = np.array([x[1] for x in rows])
        g = np.array([x[2] for x in rows])
        km = {str(c): core.kaplan_meier(t[g == c], e[g == c]) for c in pd.unique(g)}
        tte[mt] = {"events": int(e.sum()), "n": int(len(e)), "kaplan_meier": km, "logrank": core.logrank(t, e, g),
                   "cox": models.cox_ph(t, e, pd.Series(g), pd.Series([x[3] for x in rows]) if blocked else None)}
    res["time_to_event"] = tte
    # Use the first conflict per dyad so repeat conflicts do not become independent subjects.
    with session_scope() as s:
        conflicts = s.scalars(select(Conflict).where(Conflict.run_id.in_(eligible))
                              .order_by(Conflict.opened_day, Conflict.opened_window, Conflict.id)).all()
    first_conflict = {}
    for conflict in conflicts:
        first_conflict.setdefault(conflict.run_id, conflict)
    survival = dd[dd.run_id.isin(first_conflict)].copy()
    if not survival.empty:
        windows = len(cfg.simulation.windows)
        times, resolved = [], []
        for row in survival.itertuples():
            c = first_conflict[row.run_id]
            reached = c.status == "resolved" and c.closed_day is not None
            end = c.closed_day * windows + c.closed_window if reached else (row.duration_days + 1) * windows
            times.append(end - (c.opened_day * windows + c.opened_window))
            resolved.append(int(reached))
        t, e = np.array(times), np.array(resolved)
        tte["first_conflict_resolution"] = {
            "n": len(t), "events": int(e.sum()), "unit": "windows from first conflict onset",
            "kaplan_meier": {c: core.kaplan_meier(t[survival.condition == c], e[survival.condition == c])
                             for c in survival.condition.unique()},
            "cox": models.cox_ph(t, e, survival.condition, survival.block if blocked else None)}
    else:
        tte["first_conflict_resolution"] = {"available": False, "n": 0, "events": 0, "reason": "no observed conflicts"}
    # trajectory classification
    labels = {}
    if not daily.empty:
        dm = daily[(daily.metric == "messages") & daily.agent_id.isna()]
        for _, r in dd.iterrows():
            series = dm[dm.run_id == r.run_id].sort_values("day").value.tolist()
            runinfo = {k: r.get(k) for k in ("initiation_asymmetry", "conflict_count", "repair_rate")}
            mts = set(ms[ms.run_id == r.run_id].milestone_type) if not ms.empty else set()
            runinfo.update(relationship_termination="relationship_termination" in mts, reconnected="first_reconnection" in mts,
                           initiations_total=None)
            labels[r.run_id] = {"condition": r.condition, "dyad_code": r.dyad_code, **classify(series, runinfo)}
    res["trajectory_classification"] = {"exploratory": True, "labels": labels}
    # simulation-based power planning from observed between-dyad SD of the primary outcome
    res["power_planning"] = {
        "note": "Monte-Carlo power for a two-condition contrast (blocked design assumes 50% persona-block variance).",
        "curves": {f"d={d}": core.power_curve(d, [5, 10, 15, 20, 30], blocked=cfg.assignment.design == "blocked_persona")
                   for d in (0.5, 0.8)},
    }
    if store:
        with session_scope() as s:
            row = StatisticalAnalysis(experiment_id=experiment_id, analysis_type="full", tier=tier,
                                      params={"dyad_outcomes": dyad_outcomes, "agent_outcomes": agent_outcomes,
                                              "multiple_comparison": cfg.analysis.multiple_comparison,
                                              "bootstrap_iterations": cfg.analysis.bootstrap_iterations},
                                      results=_json_safe(res), warnings=warnings, data_provenance=",".join(provenance),
                                      statistics_version=STATISTICS_VERSION)
            s.add(row)
            s.flush()
            res["analysis_id"] = row.id
    return _json_safe(res)


def _json_safe(o: Any) -> Any:
    if isinstance(o, dict):
        return {str(k): _json_safe(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_json_safe(v) for v in o]
    if isinstance(o, (np.floating, float)):
        return None if (np.isnan(o) or np.isinf(o)) else float(o)
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.bool_):
        return bool(o)
    return o
