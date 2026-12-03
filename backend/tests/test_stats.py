import numpy as np
import pandas as pd
from statsmodels.stats.multitest import multipletests

from dyad.metrics.compute import change_points
from dyad.metrics.text import lsm
from dyad.stats import core, models
from dyad.stats.trajectory import classify


def test_adjust_pvalues_matches_statsmodels():
    p = [0.001, 0.02, 0.03, 0.2, None, 0.5]
    vals = [x for x in p if x is not None]
    for ours, theirs in (("holm", "holm"), ("fdr_bh", "fdr_bh"), ("bonferroni", "bonferroni")):
        adj = [x for x in core.adjust_pvalues(p, ours) if x is not None]
        np.testing.assert_allclose(adj, multipletests(vals, method=theirs)[1])


def test_bootstrap_ci_covers_true_mean():
    rng = np.random.default_rng(0)
    hits = 0
    for i in range(100):
        v = rng.normal(5, 2, 30)
        lo, hi = core.bootstrap_mean_ci(v, 1000, np.random.default_rng(i))
        hits += lo <= 5 <= hi
    assert hits >= 88


def test_bootstrap_paired_blocks():
    df = pd.DataFrame({"block": [0, 0, 1, 1, 2, 2, 3, 3], "condition": ["a", "b"] * 4,
                       "y": [1, 3, 5, 7, 2, 4, 9, 11]})
    r = core.bootstrap_diff(df, "y", "a", "b", 500, 1, paired_by="block")
    assert r["estimate"] == 2.0 and r["design"] == "paired_blocks"


def test_hedges_and_cliffs():
    a, b = np.zeros(20) + np.linspace(0, 1, 20), np.ones(20) + np.linspace(0, 1, 20)
    assert core.hedges_g(a, b)["g"] > 2 and core.cliffs_delta(a, b) > 0.8


def test_kaplan_meier_and_logrank():
    t = np.array([1, 2, 3, 4, 5, 6, 6, 6.0])
    e = np.array([1, 1, 1, 0, 1, 0, 0, 0])
    km = core.kaplan_meier(t, e)
    assert km[0]["survival"] == 1.0 and km[-1]["survival"] < 1.0
    g = np.array(["x"] * 4 + ["y"] * 4)
    lr = core.logrank(t, e, g)
    assert lr["available"] and 0 <= lr["p"] <= 1


def test_apim_recovers_planted_actor_effect():
    rng = np.random.default_rng(5)
    rows = []
    styles = ["secure", "anxious", "avoidant"]
    run = 0
    for rep in range(15):
        for sa in styles:
            for sb in styles:
                run += 1
                dy = rng.normal(0, .3)
                for role, me, other in (("A", sa, sb), ("B", sb, sa)):
                    y = 2.0 * (me == "anxious") + 0.5 * (other == "avoidant") + dy + rng.normal(0, .5)
                    rows.append({"run_id": f"r{run}", "role": role, "actor_style": me, "partner_style": other,
                                 "block": rep, "y": y})
    res = models.apim(pd.DataFrame(rows), "y", covariates=False)
    assert res["available"]
    actor = [c for c in res["coefficients"] if c["effect_type"] == "actor" and "anxious" in c["term"]][0]
    assert actor["ci95"][0] < 2.0 < actor["ci95"][1] or abs(actor["estimate"] - 2.0) < 0.4


def test_power_increases_with_n_and_blocking_helps():
    lo = core.simulate_power(0.8, 5, blocked=False, n_sim=400)["power"]
    hi = core.simulate_power(0.8, 30, blocked=False, n_sim=400)["power"]
    blk = core.simulate_power(0.8, 10, blocked=True, block_sd_share=0.6, n_sim=400)["power"]
    ind = core.simulate_power(0.8, 10, blocked=False, n_sim=400)["power"]
    assert hi > lo and blk > ind


def test_change_points_and_trajectory_labels():
    assert change_points([0] * 10 + [10] * 10) >= 1
    assert change_points([3] * 20) == 0
    assert classify([0] * 20, {})["label"] == "no_contact"
    assert classify(list(range(20)), {})["label"] == "gradual_increase"
    assert classify([12, 10, 8] + [0, 0, 1] * 5 + [0] * 3, {})["label"] == "early_spike_decline"


def test_lsm_identical_texts_is_one():
    t = ["I really think that the film was about memory and we all forget things in the end"] * 3
    assert lsm(t, t) == 1.0
