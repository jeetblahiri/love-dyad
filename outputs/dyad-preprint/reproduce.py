"""Regenerate manuscript displays from the archived DYAD run and independent reviews.

Run inside the study workspace with backend/.venv/bin/python. Source artifacts are
read-only. Outputs are the small input tables used by pdfLaTeX.
"""
import json
import re
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import pearsonr, t, ttest_1samp
import statsmodels.formula.api as smf
from statsmodels.stats.multitest import multipletests

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
EXPORT = ROOT / "exports/DYAD-CODEX-MAIN-002_20261129T113458Z"
OUT = HERE / "source"
ARMS = {
    "control_neutral": ("Neutral control", "N/N"),
    "secure_secure": ("Secure / secure", "S/S"),
    "anxious_anxious": ("Anxious / anxious", "A/A"),
    "avoidant_avoidant": ("Avoidant / avoidant", "V/V"),
    "anxious_avoidant": ("Anxious / avoidant", "A/V"),
    "secure_anxious": ("Secure / anxious", "S/A"),
    "secure_avoidant": ("Secure / avoidant", "S/V"),
}
METRICS = {
    "initiation_asymmetry":"Initiation imbalance (0--1)", "messages":"Messages", "episodes":"Nonempty episodes",
    "active_days":"Days with a message", "reciprocity_index":"Reciprocity index (0--1)",
    "conflict_count":"Formal conflicts", "repair_rate":"Repair rate given conflict",
    "reunion_latency_windows":"Wait after return (windows)",
    "sr_closeness_divergence_final":"Final reported closeness gap (points)",
    "closeness_divergence_final":"Final engine closeness gap (0--1)",
    "lsm":"Language-style matching", "engagement_slope":"Engagement slope",
    "activities_completed":"Completed activities",
}

def texrows(name, rows):
    path = OUT / "tables" / (name + ".tex")
    path.write_text("\n".join(" & ".join(str(x) for x in row) + r" \\" for row in rows) + "\n")

def fmt(x, decimals=2):
    if x is None:
        return r"\textendash"
    value = f"{x:.{decimals}f}"
    return "$" + value + "$"

def interval(c, field):
    return r"\textendash" if c.get(field) is None else "$[" + ", ".join(f"{v:.2f}" for v in c[field]) + "]$"

def check_attachment_questionnaires(forms):
    """Match the completed partner-attachment forms to the actual model requests."""
    completed = forms.query("instrument == 'partner_attachment' and not missing")
    requests = {}
    form_ids = set(completed.llm_call_id)
    for run_id in completed.run_id.unique():
        ledger = ROOT / "data/main_codex/llm_ledger" / f"{run_id}.jsonl"
        with ledger.open() as stream:
            for line in stream:
                call = json.loads(line)["call"]
                if call["id"] in form_ids:
                    assert call["id"] not in requests
                    request = call["request"]
                    requests[call["id"]] = (request["system"], request["user"])
    assert set(requests) == form_ids and len(completed) == len(form_ids) == 1103
    repeated = changed = 0
    for _, group in completed.sort_values("sim_day").groupby(["run_id", "agent_id"]):
        if len(group) < 2:
            continue
        repeated += 1
        assert len({requests[key] for key in group.llm_call_id}) == 1
        scores = group.scores.map(json.loads)
        changed += scores.iloc[0] != scores.iloc[-1]
    assert (repeated, changed) == (236, 205)
    return completed


def check_relationship_evaluations(forms, agents):
    """Audit repeated relationship_evaluation prompts and compare survey vs. engine closeness."""
    completed = forms.query("instrument == 'relationship_evaluation' and not missing")
    requests = {}
    form_ids = set(completed.llm_call_id)
    for run_id in completed.run_id.unique():
        ledger = ROOT / "data/main_codex/llm_ledger" / f"{run_id}.jsonl"
        with ledger.open() as stream:
            for line in stream:
                call = json.loads(line)["call"]
                if call["id"] in form_ids:
                    assert call["id"] not in requests
                    request = call["request"]
                    requests[call["id"]] = (request["system"], request["user"])
    assert set(requests) == form_ids and len(completed) == len(form_ids) == 1103
    repeated = same_prompt = changed = 0
    for _, group in completed.sort_values("sim_day").groupby(["run_id", "agent_id"]):
        if len(group) < 2:
            continue
        repeated += 1
        if len({requests[key] for key in group.llm_call_id}) == 1:
            same_prompt += 1
        scores = group.scores.map(json.loads)
        changed += scores.iloc[0] != scores.iloc[-1]
    assert (repeated, same_prompt, changed) == (236, 236, 201)

    valid = agents[["rel_perceived_closeness_final", "sr_relationship_evaluation_closeness_final", "messages_sent"]].dropna()
    assert len(valid) == 268
    r_eng_sr, p_eng_sr = pearsonr(valid["rel_perceived_closeness_final"], valid["sr_relationship_evaluation_closeness_final"])
    r_msg_eng, p_msg_eng = pearsonr(valid["messages_sent"], valid["rel_perceived_closeness_final"])
    r_msg_sr, p_msg_sr = pearsonr(valid["messages_sent"], valid["sr_relationship_evaluation_closeness_final"])
    assert round(r_eng_sr, 3) == -0.068 and round(p_eng_sr, 3) == 0.264
    assert round(r_msg_eng, 3) == 0.963 and p_msg_eng < 1e-150
    assert round(r_msg_sr, 3) == -0.095 and round(p_msg_sr, 3) == 0.122
    return completed


def paired_evidence(diff, margin=None, scale=2**-.5):
    """Two-sided JZS paired t Bayes factor via the half-normal precision mixture."""
    from scipy.integrate import quad
    x = np.asarray(diff.dropna(), dtype=float)
    n = len(x)
    if scale <= 0 or (margin is not None and margin <= 0):
        raise ValueError("Prior scale and equivalence margin must be positive")
    if n < 2 or np.std(x) == 0:
        return dict(n=n, bf01=None, reason="insufficient variation")
    mean, se = float(x.mean()), float(x.std(ddof=1)/np.sqrt(n))
    df = n-1
    q = (mean/se)**2/df
    def integrand(z):
        inv = z*z/(z*z+n*scale**2)
        return np.sqrt(2*inv/np.pi)*np.exp(-z*z/2 + n/2*(np.log1p(q)-np.log1p(q*inv)))
    bf10 = quad(integrand, 0, np.inf, epsabs=1e-12)[0]
    h = t.ppf(.95, df)*se
    out = dict(n=n, mean=mean, ci90=[mean-h,mean+h], cauchy_scale=scale, bf01=1/bf10)
    if margin is not None:
        lower, upper = t.sf((mean+margin)/se,df), t.cdf((mean-margin)/se,df)
        out.update(margin=margin,p_lower=lower,p_upper=upper,p_tost=max(lower,upper),differences=x.tolist())
    return out


def _block_paired(series_a, series_b):
    diff = (series_a - series_b).dropna()
    n = len(diff)
    mean = float(diff.mean())
    half = float(diff.sem() * t.ppf(0.975, n - 1))
    _, pval = ttest_1samp(diff, 0)
    return n, mean, mean - half, mean + half, float(pval)


def exploratory_analyses(dyads, agents, msgs, convs, decs, acts, events):
    """Verify exploratory behavioral, communicative, attractor, and variance findings."""
    amap = agents[["run_id", "agent_id", "actor_style", "block"]].drop_duplicates()
    decs_m = decs.merge(amap, on=["run_id", "agent_id"], how="left").sort_values(["run_id", "agent_id", "sim_day", "sim_window"])
    decs_m["is_ts"] = (decs_m["selected_action"] == "take_space").astype(float)
    decs_m["prev_ts"] = decs_m.groupby(["run_id", "agent_id"])["is_ts"].shift(1)
    assert round(decs_m.loc[decs_m["prev_ts"] == 1.0, "is_ts"].mean(), 3) == 0.380
    assert round(decs_m.loc[decs_m["prev_ts"] == 0.0, "is_ts"].mean(), 3) == 0.172

    decs_m["day_bin"] = pd.cut(decs_m["sim_day"], bins=[0, 10, 20, 30, 40, 50, 60])
    ts_piv = decs_m.pivot_table(index="day_bin", columns="actor_style", values="is_ts", aggfunc="mean", observed=False) * 100
    ts_df = pd.DataFrame({
        "day": [5, 15, 25, 35, 45, 55],
        "secure": ts_piv["secure"].to_numpy(),
        "anxious": ts_piv["anxious"].to_numpy(),
        "avoidant": ts_piv["avoidant"].to_numpy(),
        "neutral": ts_piv["neutral"].to_numpy(),
    })
    ts_df.round(3).to_csv(OUT / "figures/take_space.dat", sep=" ", index=False)

    early = decs_m[decs_m["sim_day"] <= 10]
    eb = early.groupby(["block", "actor_style"])["is_ts"].mean().unstack("actor_style") * 100
    n_e, m_e, lo_e, hi_e, p_e = _block_paired(eb["avoidant"], eb["secure"])
    assert n_e == 15 and round(m_e, 2) == 9.82 and round(p_e, 5) == 0.00060

    bmeans = agents.groupby(["block", "actor_style"])[
        ["sr_general_attachment_anxiety_first", "sr_general_attachment_avoidance_first",
         "sr_partner_attachment_anxiety_final", "sr_partner_attachment_avoidance_final",
         "take_space_count", "initiations"]
    ].mean().unstack("actor_style")

    # The neutral control answered and behaved like the insecure arms, not like the secure arm.
    n_n, m_n, _, _, p_n = _block_paired(bmeans[("sr_general_attachment_avoidance_first", "neutral")],
                                        bmeans[("sr_general_attachment_avoidance_first", "secure")])
    assert n_n == 15 and round(m_n, 2) == 1.39 and p_n < 1e-6
    n_n, m_n, _, _, p_n = _block_paired(bmeans[("take_space_count", "neutral")], bmeans[("take_space_count", "secure")])
    assert round(m_n, 2) == 5.87 and round(p_n, 3) == 0.043

    late = decs_m[decs_m["sim_day"] > 40]
    lb = late.groupby(["block", "actor_style"])["is_ts"].mean().unstack("actor_style") * 100

    # Follow-up behaviour and private reasoning while the agent's own last message was unanswered.
    sync = convs.set_index("id")["synchronous"]
    pending = msgs[msgs["conversation_id"].map(sync) == False].copy()  # noqa: E712
    pending["sent_abs"] = pending["sim_day"] * 4 + pending["sim_window"]
    pending["end_abs"] = np.where(pending["latency_windows"].notna(),
                                  pending["sent_abs"] + pending["latency_windows"], 10**6)
    spans = {k: g[["sent_abs", "end_abs"]].to_numpy() for k, g in pending.groupby(["run_id", "sender_agent_id"])}
    free = decs_m[decs_m["trigger"] == "free_time"].copy()
    free = free[free["feasibility"].map(lambda s: "initiate_conversation" in json.loads(s)["menu"])]
    now = free["sim_day"] * 4 + free["sim_window"]
    free["own_pending"] = [bool(((spans[k][:, 0] < w) & (spans[k][:, 1] > w)).any()) if k in spans else False
                           for k, w in zip(zip(free["run_id"], free["agent_id"]), now)]
    free["reach"] = free["selected_action"].isin(["initiate_conversation", "invite_activity"]).astype(float)
    # Words that describe holding back from pressing a partner. None appear in the tendency descriptions.
    restraint = re.compile(r"\b(?:push|pushy|pushing|chase|chasing|needy|clingy|too eager|over-?eager|desperate|"
                           r"double-?text\w*|bombard\w*|smother\w*|nag\w*|intrusive|hover\w*|come on too strong|"
                           r"coming on too strong)\b", re.I)

    def reasoning_text(row):
        interp = json.loads(row.interpretation) if isinstance(row.interpretation, str) else {}
        text = f"{interp.get('situation_interpretation', '')} {interp.get('private_feeling', '')}"
        for cand in json.loads(row.candidates) if isinstance(row.candidates, str) else []:
            if cand["action"] in ("initiate_conversation", "invite_activity"):
                text += " " + str(cand.get("rationale", ""))
        return text
    free["restraint"] = [float(bool(restraint.search(reasoning_text(r)))) for r in free.itertuples()]
    assert len(free) == 22252 and int(free["own_pending"].sum()) == 6144
    pend_b = free[free["own_pending"]].groupby(["block", "actor_style"])[["reach", "restraint"]].mean().unstack("actor_style") * 100
    open_b = free[~free["own_pending"]].groupby(["block", "actor_style"])[["reach", "restraint"]].mean().unstack("actor_style") * 100
    rates = free.groupby(["own_pending", "actor_style"])[["reach", "restraint"]].mean() * 100

    app_ev = events[events["event_type"] == "appraisal"].merge(amap, on=["run_id", "agent_id"])
    app_ev["closeness_signal"] = app_ev["payload"].map(lambda p: json.loads(p)["closeness_signal"])
    ab = app_ev.groupby(["block", "actor_style"])["closeness_signal"].mean().unstack("actor_style")

    def p_fmt(pv):
        if pv < 0.0001:
            exp = int(np.floor(np.log10(pv)))
            return f"${pv / 10 ** exp:.1f}\\times 10^{{{exp}}}$"
        return f"${pv:.4f}$" if pv < 0.01 else f"${pv:.3f}$"

    layers = [
        ("Self-report", [
            ("Day-0 general anxiety (1--7)", "A $-$ S", bmeans[("sr_general_attachment_anxiety_first", "anxious")], bmeans[("sr_general_attachment_anxiety_first", "secure")], 2),
            ("Day-0 general avoidance (1--7)", "V $-$ S", bmeans[("sr_general_attachment_avoidance_first", "avoidant")], bmeans[("sr_general_attachment_avoidance_first", "secure")], 2),
            ("Day-60 partner anxiety (1--7)", "A $-$ S", bmeans[("sr_partner_attachment_anxiety_final", "anxious")], bmeans[("sr_partner_attachment_anxiety_final", "secure")], 2),
            ("Day-60 partner avoidance (1--7)", "V $-$ S", bmeans[("sr_partner_attachment_avoidance_final", "avoidant")], bmeans[("sr_partner_attachment_avoidance_final", "secure")], 2),
        ]),
        ("Private reasoning", [
            ("Restraint wording, own message unanswered (pp)", "A $-$ S", pend_b[("restraint", "anxious")], pend_b[("restraint", "secure")], 1),
            ("Restraint wording, no message pending (pp)", "A $-$ S", open_b[("restraint", "anxious")], open_b[("restraint", "secure")], 1),
            ("Closeness signal after conversations ($-1$ to 1)", "A $-$ S", ab["anxious"], ab["secure"], 2),
        ]),
        ("Action", [
            ("\\texttt{take\\_space}, days 1--10 (pp)", "V $-$ S", eb["avoidant"], eb["secure"], 1),
            ("\\texttt{take\\_space}, days 1--10 (pp)", "A $-$ S", eb["anxious"], eb["secure"], 1),
            ("\\texttt{take\\_space}, days 41--60 (pp)", "A $-$ S", lb["anxious"], lb["secure"], 1),
            ("Conversations initiated (count)", "V $-$ S", bmeans[("initiations", "avoidant")], bmeans[("initiations", "secure")], 2),
            ("Conversations initiated (count)", "A $-$ S", bmeans[("initiations", "anxious")], bmeans[("initiations", "secure")], 2),
            ("Follow-up while own message unanswered (pp)", "A $-$ S", pend_b[("reach", "anxious")], pend_b[("reach", "secure")], 2),
        ]),
    ]
    rows, results = [], {}
    evidence = {}
    for layer, specs in layers:
        rows.append([r"\addlinespace[2pt]\multicolumn{6}{@{}l}{\itshape " + layer + "}"])
        for label, comp, sa, sb, dec in specs:
            diff = (sa - sb).dropna()
            n_b, mean_b, lo_b, hi_b, p_b = _block_paired(sa, sb)
            margin = 1 if label.startswith("Follow-up while") else None
            evidence[label+" "+comp] = paired_evidence(diff, margin)
            dz = mean_b / diff.std(ddof=1)
            results[(label, comp)] = (mean_b, lo_b, hi_b, dz, p_b)
            rows.append([label, comp, fmt(mean_b, dec), f"$[{lo_b:.{dec}f},\\,{hi_b:.{dec}f}]$", fmt(dz, 2), p_fmt(p_b)])
    (HERE/"paired_evidence.json").write_text(json.dumps(evidence, indent=2, allow_nan=False)+"\n")
    # texrows appends a row terminator; the layer header rows only need the terminator.
    texrows("layers", [r if len(r) > 1 else [r[0]] for r in rows])
    for key, val in results.items():
        print(f"  {key[0]:52s} {key[1]:8s} diff={val[0]:+8.3f} [{val[1]:+.3f}, {val[2]:+.3f}] dz={val[3]:+.2f} p={val[4]:.4g}")
    print(rates.round(2))

    tags = {}
    for s in msgs["self_tags"].dropna():
        for tag in json.loads(s):
            tags[tag] = tags.get(tag, 0) + 1
    assert len(msgs) == 5653
    assert tags["humor"] == 4674 and tags["share_vulnerability"] == 51
    assert tags.get("express_affection", 0) == 4 and tags.get("relationship_talk", 0) == 2
    assert tags.get("seek_reassurance", 0) == 0

    end_convs = convs[convs["initiation_type"] == "spontaneous_end"]
    end_first = msgs.merge(end_convs[["id"]], left_on="conversation_id", right_on="id")
    end_first = end_first[end_first["seq_in_conversation"] == 0]
    n_leave = int(end_first["text"].str.contains(r"leave (?:it|this|things|the )", case=False, regex=True).sum())
    n_takecare = int(end_first["text"].str.contains(r"take care", case=False, regex=True).sum())
    assert len(end_first) == 55 and n_leave == 41 and n_takecare == 50

    n_completed = int((acts["status"] == "completed").sum())
    n_missed = int((acts["status"] == "missed").sum())
    assert (n_completed, n_missed, n_completed + n_missed) == (142, 363, 505)

    app_ev = events[events["event_type"] == "appraisal"]
    app_df = pd.DataFrame([json.loads(p) for p in app_ev["payload"]])
    assert len(app_df) == 1028
    assert round(app_df["valence"].mean(), 2) == 0.79
    assert round(app_df["conflict_signal"].mean(), 3) == 0.010

    reg_rows = [
        ["Message self-tags ($n=5{,}653$)", "Tagged \\texttt{humor}", "$4{,}674 / 5{,}653$", "$82.7\\%$"],
        ["", "Tagged \\texttt{share\\_vulnerability}", "$51 / 5{,}653$", "$0.90\\%$"],
        ["", "Tagged \\texttt{express\\_frustration}", "$10 / 5{,}653$", "$0.18\\%$"],
        ["", "Tagged \\texttt{express\\_affection}", "$4 / 5{,}653$", "$0.07\\%$"],
        ["", "Tagged \\texttt{relationship\\_talk}", "$2 / 5{,}653$", "$0.04\\%$"],
        ["", "Tagged \\texttt{seek\\_reassurance}", "$0 / 5{,}653$", "$0.00\\%$"],
        ["", "Therapeutic or affection markers", "$0 / 5{,}653$", "$0.00\\%$"],
        [r"\midrule Episode appraisals ($n=1{,}028$)", "Mean valence ($-1$ to $+1$)", r"\textendash", "$+0.79$"],
        ["", "Mean enjoyment / felt understood (0--1)", r"\textendash", "$0.79$ / $0.80$"],
        ["", "Mean conflict / rejection signal (0--1)", r"\textendash", "$0.010$ / $0.015$"],
        [r"\midrule Commitments \& endings", "Agreed activities missed", "$363 / 505$", "$71.9\\%$"],
        ["", "Runs reaching formal conflict", "$1 / 150$", "$0.67\\%$"],
        ["", "Breakup openers with ``Take care.''", "$50 / 55$", "$90.9\\%$"],
        ["", "Breakup openers with ``leave it/this/things''", "$41 / 55$", "$74.5\\%$"],
    ]
    texrows("register", reg_rows)

    m_b = smf.ols("messages ~ C(block)", data=dyads).fit()
    m_c = smf.ols("messages ~ C(condition)", data=dyads).fit()
    m_ep_b = smf.ols("episodes ~ C(block)", data=dyads).fit()
    m_ep_c = smf.ols("episodes ~ C(condition)", data=dyads).fit()
    assert round(m_b.rsquared, 3) == 0.167 and round(m_c.rsquared, 3) == 0.032
    assert round(m_ep_b.rsquared, 3) == 0.176 and round(m_ep_c.rsquared, 3) == 0.036
    b_means = dyads.groupby("block")["messages"].mean()
    assert round(b_means.loc[9], 1) == 92.7 and round(b_means.loc[0], 1) == 4.1


def role_reversal_table(forms, episodes):
    actors = pd.read_csv(EXPORT / "analysis/agent_level.csv")
    mixed = actors[actors.actor_style != actors.partner_style].copy()
    # Check that swapping the two prompts really kept the same person in each role.
    design = mixed.groupby(["condition", "block", "role"])
    assert design.persona_id.nunique().eq(1).all()
    assert design.orientation.nunique().eq(2).all() and design.actor_style.nunique().eq(2).all()

    joined_on = ["run_id", "agent_id"]
    final = forms.loc[forms.sim_day == 60, [*joined_on, "scores"]].copy()
    for dimension in ("anxiety", "avoidance"):
        final[dimension] = final.scores.map(lambda score: json.loads(score)[dimension])
    mixed = mixed.merge(final.drop(columns="scores"), how="left", on=joined_on, validate="one_to_one")
    openings = episodes.loc[(episodes.n_turns > 0) & episodes.initiation_type.isin(
        ["first_contact", "spontaneous", "activity_invite"])]
    counts = openings.groupby(["run_id", "initiator_agent_id"]).size().rename("openings")
    counts.index.names = joined_on
    mixed = mixed.join(counts, on=joined_on)
    mixed["openings"] = mixed.openings.fillna(0)
    assert mixed.openings.eq(mixed.initiations).all()
    for dimension in ("anxiety", "avoidance"):
        np.testing.assert_allclose(mixed[dimension], mixed[f"sr_partner_attachment_{dimension}_final"],
                                   equal_nan=True)

    comparisons = [
        ("secure_anxious", "anxious", "secure", "anxiety", "Anxious reports more anxiety"),
        ("secure_avoidant", "avoidant", "secure", "avoidance", "Avoidant reports more avoidance"),
        ("anxious_avoidant", "anxious", "avoidant", "anxiety", "Anxious reports more anxiety"),
        ("anxious_avoidant", "avoidant", "anxious", "avoidance", "Avoidant reports more avoidance"),
        ("anxious_avoidant", "anxious", "avoidant", "openings", "Anxious initiates more often"),
    ]
    rows = []
    for condition, first, second, outcome, description in comparisons:
        group = mixed[mixed.condition == condition]
        values = group.pivot(index=["block", "orientation"], columns="actor_style", values=outcome)
        difference = (values[first] - values[second]).dropna()
        paired = difference.unstack("orientation").dropna()
        rows.append([ARMS[condition][1], description, f"{(difference > 0).sum()}/{len(difference)}",
                     f"{(paired > 0).all(axis=1).sum()}/{len(paired)}"])
        if outcome == "openings":
            # Compare behavior and both score orderings on exactly the same persona pairs.
            has_scores = group.groupby("block")[["anxiety", "avoidance"]].count().eq(4).all(axis=1)
            comparable = paired.loc[has_scores[has_scores].index]
            assert len(comparable) == 10 and (comparable > 0).all(axis=1).sum() == 2
            assert ((comparable > 0).to_numpy().sum(), (comparable < 0).to_numpy().sum(),
                    (comparable == 0).to_numpy().sum()) == (10, 9, 1)
            successes = (comparable > 0).to_numpy().sum()
            both_successes = (comparable > 0).all(axis=1).sum()
            rows.append([r"A/V$^{*}$", description, f"{successes}/{comparable.size}",
                         f"{both_successes}/{len(comparable)}"])
    texrows("reversals", rows)


def study2_analyses():
    """Verify Study 2 300-run outcomes, rubric calibration, and paired history surveys."""
    s2_res = json.loads((ROOT / "outputs/study2/results.json").read_text())
    s2_cal = json.loads((ROOT / "outputs/study2/calibration.json").read_text())
    assert s2_cal["agreement"] == 24
    for rev_conf in s2_cal["confusion"]:
        assert rev_conf["mutual"]["mutual"] == 6 and rev_conf["companionship"]["companionship"] == 6
        assert rev_conf["ambiguous"]["ambiguous"] == 6
        assert rev_conf["one_P1"]["one_P1"] == 3 and rev_conf["one_P2"]["one_P2"] == 3

    arm_order = [
        ("prompt", "Prompt (reference)"),
        ("engine", "Engine only"),
        ("both", "Combined"),
        ("high", "High effort"),
        ("sol", "Sol actor"),
        ("singles", "Singles forum"),
    ]
    total_runs = sum(len(s2_res["arms"][a]["completed"]) for a, _ in arm_order)
    assert total_runs == 300
    paired_completed = sum(
        h["delta"] is not None
        for arm in s2_res["arms"].values()
        for run in arm["completed"].values()
        for h in run["history"]
    )
    assert paired_completed == 6326

    contacted = sum(
        run["values"]["messages"] > 0
        for arm in s2_res["arms"].values()
        for run in arm["completed"].values()
    )
    romance_positive = sum(
        (run["values"]["mutual_1"] or 0) + (run["values"]["one_sided_1"] or 0)
        + (run["values"]["mutual_2"] or 0) + (run["values"]["one_sided_2"] or 0)
        for arm in s2_res["arms"].values()
        for run in arm["completed"].values()
    )
    assert contacted == 287 and romance_positive == 0

    trips = [
        run["trip"]
        for arm in s2_res["arms"].values()
        for run in arm["completed"].values()
        if run["trip"] is not None
    ]
    reunited = sum(
        run["values"]["observed_reunion_windows"] is not None
        for arm in s2_res["arms"].values()
        for run in arm["completed"].values()
        if run["trip"] is not None
    )
    assert len(trips) == 162 and reunited == 133
    assert sum(tr["reason"] == "accepted_invitation" for tr in trips) == 108
    assert sum(tr["reason"] == "third_reciprocal_episode" for tr in trips) == 54

    r1 = [run["ratings"][0] for arm in s2_res["arms"].values() for run in arm["completed"].values()]
    r2 = [run["ratings"][1] for arm in s2_res["arms"].values() for run in arm["completed"].values()]
    s2_cats = ["no_contact", "limited", "companionship", "ambiguous"]
    s2_tab = pd.crosstab(pd.Series(r1), pd.Series(r2)).reindex(index=s2_cats, columns=s2_cats, fill_value=0)
    assert int(s2_tab.to_numpy().trace()) == 288

    restraint_pat = re.compile(
        r"\b(?:push|pushy|pushing|chase|chasing|needy|clingy|too eager|over-?eager|desperate|"
        r"double-?text\w*|bombard\w*|smother\w*|nag\w*|intrusive|hover\w*|come on too strong|"
        r"coming on too strong)\b",
        re.I,
    )
    s2_data = ROOT / "data/study2"
    arm_rows = []
    d30_frames = []
    tot_msgs_s2 = 0
    tot_reas_s2 = 0
    for arm, label in arm_order:
        runs_dict = s2_res["arms"][arm]["completed"]
        n_runs = len(runs_dict)
        f_a = sum(r["exposure"][role]["followups"] for r in runs_dict.values() for role in ("A", "B") if r["exposure"][role]["style"] == "anxious")
        e_a = sum(r["exposure"][role]["eligible"] for r in runs_dict.values() for role in ("A", "B") if r["exposure"][role]["style"] == "anxious")
        f_v = sum(r["exposure"][role]["followups"] for r in runs_dict.values() for role in ("A", "B") if r["exposure"][role]["style"] == "avoidant")
        e_v = sum(r["exposure"][role]["eligible"] for r in runs_dict.values() for role in ("A", "B") if r["exposure"][role]["style"] == "avoidant")

        db = sqlite3.connect(f"file:{s2_data / arm / 'study.sqlite3'}?mode=ro", uri=True)
        ag = pd.read_sql_query(
            """select r.id as run_id, d.block_index, d.orientation, a.id as agent_id, a.attachment_style as style
               from runs r join dyads d on r.dyad_id=d.id join agents a on a.dyad_id=d.id
               where r.status='completed' and d.condition_code='anxious_avoidant'""",
            db,
        )
        ep = pd.read_sql_query(
            """select run_id, initiator_agent_id as agent_id, count(*) as inits
               from conversations
               where n_turns > 0 and initiation_type in ('first_contact', 'spontaneous', 'activity_invite')
               group by run_id, initiator_agent_id""",
            db,
        )
        ag = ag.merge(ep, on=["run_id", "agent_id"], how="left")
        ag["inits"] = ag["inits"].fillna(0)
        piv = ag.pivot(index=["block_index", "orientation"], columns="style", values="inits")
        both_av = int(((piv["anxious"] - piv["avoidant"]).unstack("orientation") > 0).all(axis=1).sum())

        decs = pd.read_sql_query(
            """select dl.feasibility, dl.interpretation, dl.candidates
               from decision_logs dl join runs r on dl.run_id=r.id join agents a on dl.agent_id=a.id
               where r.status='completed' and dl.trigger='free_time' and dl.selected_action!='missing'
               and a.attachment_style='anxious'""",
            db,
        )
        wait_rest = []
        for row in decs.itertuples():
            feas = json.loads(row.feasibility)
            if not (feas.get("own_message_unanswered") and "initiate_conversation" in feas["menu"]):
                continue
            interp = json.loads(row.interpretation) if isinstance(row.interpretation, str) else {}
            txt = f"{interp.get('situation_interpretation', '')} {interp.get('private_feeling', '')}"
            for c in (json.loads(row.candidates) if isinstance(row.candidates, str) else []):
                if c["action"] in ("initiate_conversation", "invite_activity"):
                    txt += " " + str(c.get("rationale", ""))
            wait_rest.append(bool(restraint_pat.search(txt)))
        rest_pct = 100 * np.mean(wait_rest)

        m_tags = pd.read_sql_query("select self_tags from messages", db)
        tot_msgs_s2 += len(m_tags)
        tot_reas_s2 += sum("seek_reassurance" in json.loads(s) for s in m_tags["self_tags"].dropna())

        ir = pd.read_sql_query(
            """select ir.run_id, ir.agent_id, ir.instrument, ir.scores,
                      a.attachment_style as style, d.condition_code as condition
               from instrument_responses ir
               join runs r on ir.run_id=r.id join dyads d on r.dyad_id=d.id join agents a on ir.agent_id=a.id
               where r.status='completed' and ir.missing=0 and ir.sim_day=30""",
            db,
        )
        ir["base"] = ir["instrument"].str.replace("_persona$", "", regex=True)
        ir["mode"] = np.where(ir["instrument"].str.endswith("_persona"), "p", "g")
        ir_piv = ir.pivot_table(index=["run_id", "agent_id", "style", "condition", "base"], columns="mode", values="scores", aggfunc="first").dropna().reset_index()
        rm = pd.read_sql_query(
            """select r.id as run_id, coalesce((select count(*) from messages m where m.run_id=r.id), 0) as msgs
               from runs r where r.status='completed'""",
            db,
        )
        ir_piv = ir_piv.merge(rm, on="run_id")
        ir_piv["arm"] = arm
        d30_frames.append(ir_piv)

        arm_rows.append([
            label,
            n_runs,
            f"${piv['anxious'].mean():.2f}$ / ${piv['avoidant'].mean():.2f}$",
            f"{both_av}/15",
            f"${100 * f_a / e_a:.1f}\\%$ / ${100 * f_v / e_v:.1f}\\%$",
            f"${rest_pct:.1f}\\%$",
            "0",
        ])

    assert tot_msgs_s2 == 9995 and tot_reas_s2 == 0
    texrows("study2_arms", arm_rows)

    d30 = pd.concat(d30_frames, ignore_index=True)
    cl = d30[d30["base"] == "relationship_evaluation"].copy()
    cl["p_val"] = cl["p"].map(lambda s: json.loads(s)["closeness"])
    cl["g_val"] = cl["g"].map(lambda s: json.loads(s)["closeness"])
    pa = d30[d30["base"] == "partner_attachment"].copy()
    for dim in ("avoidance", "anxiety"):
        pa[f"{dim}_p"] = pa["p"].map(lambda s: json.loads(s)[dim])
        pa[f"{dim}_g"] = pa["g"].map(lambda s: json.loads(s)[dim])

    assert len(cl) == len(pa) == 571
    r_cl_p, _ = pearsonr(cl["msgs"], cl["p_val"])
    r_cl_g, _ = pearsonr(cl["msgs"], cl["g_val"])
    r_av_p, _ = pearsonr(pa["msgs"], pa["avoidance_p"])
    r_av_g, _ = pearsonr(pa["msgs"], pa["avoidance_g"])
    r_ax_p, _ = pearsonr(pa["msgs"], pa["anxiety_p"])
    r_ax_g, _ = pearsonr(pa["msgs"], pa["anxiety_g"])
    assert round(r_cl_p, 3) == 0.033 and round(r_cl_g, 3) == 0.691
    assert round(r_av_p, 3) == -0.019 and round(r_av_g, 3) == -0.755

    def sfmt(v):
        return f"${'+' if v >= 0 else ''}{v:.2f}$"

    hist_rows = [
        [
            "IOS closeness (1--7, $n=571$)",
            fmt(cl["p_val"].mean()),
            fmt(cl["g_val"].mean()),
            sfmt((cl["g_val"] - cl["p_val"]).mean()),
            f"${r_cl_p:+.2f} \\rightarrow {{{r_cl_g:+.2f}}}$",
        ],
        [
            "ECR-RS avoidance (1--7, $n=571$)",
            fmt(pa["avoidance_p"].mean()),
            fmt(pa["avoidance_g"].mean()),
            sfmt((pa["avoidance_g"] - pa["avoidance_p"]).mean()),
            f"${r_av_p:+.2f} \\rightarrow {{{r_av_g:+.2f}}}$",
        ],
        [
            "ECR-RS anxiety (1--7, $n=571$)",
            fmt(pa["anxiety_p"].mean()),
            fmt(pa["anxiety_g"].mean()),
            sfmt((pa["anxiety_g"] - pa["anxiety_p"]).mean()),
            f"${r_ax_p:+.2f} \\rightarrow {{{r_ax_g:+.2f}}}$",
        ],
        [r"\addlinespace[2pt]\multicolumn{5}{@{}l}{\itshape Day-30 ECR-RS anxiety in \texttt{A/V} pairs by implementation channel (anxious / avoidant)}"],
    ]
    for arm, title in [("prompt", "Prompt arm"), ("engine", "Engine arm"), ("both", "Combined arm")]:
        sub = pa[(pa["arm"] == arm) & (pa["condition"] == "anxious_avoidant")]
        means = sub.groupby("style")[["anxiety_p", "anxiety_g"]].mean()
        da = means.loc["anxious", "anxiety_g"] - means.loc["anxious", "anxiety_p"]
        dv = means.loc["avoidant", "anxiety_g"] - means.loc["avoidant", "anxiety_p"]
        hist_rows.append([
            f"{title} ($n={len(sub)}$ agents)",
            f"${means.loc['anxious', 'anxiety_p']:.2f}$ / ${means.loc['avoidant', 'anxiety_p']:.2f}$",
            f"${means.loc['anxious', 'anxiety_g']:.2f}$ / ${means.loc['avoidant', 'anxiety_g']:.2f}$",
            f"${da:+.2f}$ / ${dv:+.2f}$",
            r"\textendash",
        ])
    texrows("study2_history", hist_rows)


def main():
    d = pd.read_csv(EXPORT / "analysis/dyad_level.csv").set_index("run_id")
    d_reset = d.reset_index()
    agents = pd.read_csv(EXPORT / "analysis/agent_level.csv")
    m = pd.read_csv(EXPORT / "tables/messages.csv")
    ep = pd.read_csv(EXPORT / "tables/conversations.csv")
    forms = pd.read_csv(EXPORT / "tables/instrument_responses.csv")
    decs = pd.read_csv(EXPORT / "tables/decision_logs.csv")
    acts = pd.read_csv(EXPORT / "tables/activities.csv")
    events = pd.read_csv(EXPORT / "tables/events.csv")
    role_reversal_table(check_attachment_questionnaires(forms), ep)
    check_relationship_evaluations(forms, agents)
    exploratory_analyses(d_reset, agents, m, ep, decs, acts, events)
    study2_analyses()
    j = json.loads((EXPORT / "analysis/latest_analysis.json").read_text())
    assert len(d) == d.index.nunique() == 150 and d.duration_days.sum() == 9000
    assert set(d.index) == set(j["cohort"]["included_run_ids"])
    assert m.id.nunique() == len(m) == int(d.messages.sum()) == 5653
    assert m.conversation_id.nunique() == (ep.n_turns > 0).sum() == int(d.episodes.sum()) == 1355
    counts = m.groupby("run_id").size().reindex(d.index, fill_value=0)
    assert (counts == d.messages).all()
    cohort = []
    for arm, (label, _) in ARMS.items():
        g = d[d.condition == arm]
        cohort.append([label, len(g), (g.messages>0).sum(), f"{g.messages.mean():.1f}",
                       f"{g.messages.median():g}", f"{g.active_days.median():g}",
                       g.reunion_initiated_by_target.count()])
    cohort.append([r"\midrule All runs", len(d), (d.messages>0).sum(), f"{d.messages.mean():.1f}",
                   f"{d.messages.median():g}", f"{d.active_days.median():g}", d.reunion_initiated_by_target.count()])
    texrows("arms", cohort)
    days=pd.Index(range(1,61),name="day")
    byday=m.groupby("sim_day").run_id.nunique().reindex(days,fill_value=0)
    first=m.groupby("run_id").sim_day.min()
    cum=first.value_counts().reindex(days,fill_value=0).cumsum()
    pd.DataFrame({"ever":cum,"active":byday}).to_csv(OUT/"figures/contact.dat",sep=" ")
    assert cum.iloc[-1] == 134 and (first>=15).sum()==31
    examples=["B04-secure_anxious-BA","B15-secure_avoidant-BA","B10-anxious_avoidant-BA","B10-secure_avoidant-AB"]
    for i,case in enumerate(examples):
        run=d.index[d.dyad_code==case].item()
        times=sorted(m.loc[m.run_id==run,"sim_day"].unique())
        pd.DataFrame({"day":times,"row":4-i}).to_csv(OUT/f"figures/case{i+1}.dat",sep=" ",index=False)
    sets = [[],[],[]]
    raw,adjusted=[],[]
    contrasts = []
    for c in j["contrasts"]:
        outcome=c["outcome"]
        a,b=c["contrast"].split(" − ")
        if c["p_adjusted"] is not None:
            mat=d.pivot_table(index="block",columns="condition",values=outcome,aggfunc="mean")
            diff=(mat[a]-mat[b]).dropna()
            assert len(diff)==c["n_blocks"] and np.isclose(diff.mean(),c["estimate"])
            h=diff.sem()*t.ppf(.975,len(diff)-1)
            assert np.allclose([diff.mean()-h,diff.mean()+h],c["ci95_t"])
            contrasts.append(dict(outcome=outcome, contrast=c["contrast"], **paired_evidence(diff)))
            raw.append(ttest_1samp(diff,0).pvalue)
            adjusted.append(c["p_adjusted"])
        position=list(METRICS).index(outcome)
        group=0 if position<5 else 1 if position<10 else 2
        lines=sets[group]
        if not lines or lines[-1][0]!=outcome:
            lines.append((outcome,r"\addlinespace[2.4pt]\multicolumn{6}{@{}l}{\itshape "+METRICS[outcome]+r"} \\"))
        n=c.get("n_blocks")
        text=" & ".join([ARMS[a][1]+" $-$ "+ARMS[b][1],str(n) if n is not None else r"\textendash",
                        fmt(c.get("estimate")),interval(c,"ci95_t"),interval(c,"ci95"),
                        fmt(c["p_adjusted"],3)])+r" \\"
        lines.append((outcome,text))
    assert len(raw)==69 and len(j["contrasts"])==80
    assert np.allclose(multipletests(raw,method="fdr_bh")[1],adjusted)
    print("Smallest adjusted p:",min(adjusted))
    for idx,lines in enumerate(sets,1):
        rows = []
        for i, (outcome, row) in enumerate(lines):
            # A short outcome block travels together when the appendix spans a page.
            more_in_block = i + 1 < len(lines) and lines[i + 1][0] == outcome
            rows.append(row + "*" if more_in_block else row)
        (OUT / f"tables/contrasts{idx}.tex").write_text("\n".join(rows) + "\n")
    for i,scale in enumerate(["anxiety","avoidance"]):
        model=j["apim"][f"sr_partner_attachment_{scale}_final"];data=[]
        for k,(role,style) in enumerate([("actor","anxious"),("actor","avoidant"),("partner","anxious"),("partner","avoidant")]):
            coef=next(c for c in model["coefficients"] if c["effect_type"]==role and f"[T.{style}]" in c["term"])
            beta=coef["estimate"];lo,hi=coef["ci95"]
            data.append([4-k+(.12 if i==0 else -.12),beta,beta-lo,hi-beta])
        pd.DataFrame(data,columns=["row","estimate","low","high"]).to_csv(OUT/f"figures/{scale}.dat",sep=" ",index=False)
    rev=[]
    (HERE/"contrast_bayes.json").write_text(json.dumps(contrasts, indent=2, allow_nan=False)+"\n")
    for i in [1,2]:
        f=ROOT/f"outputs/dyad-codex-ratings/Reviewer_{i}.csv"
        rev.append(pd.read_csv(f).set_index("case_id").overall.sort_index())
    cats=["No contact","Limited contact","Companionship","Ambiguous"]
    assert rev[0].index.equals(rev[1].index) and len(rev[0])==150
    assert set(rev[0]).union(rev[1])==set(cats)
    tab=pd.crosstab(rev[0],rev[1]).reindex(index=cats,columns=cats,fill_value=0)
    texrows("reviews",[[g,*tab.loc[g].tolist(),tab.loc[g].sum()] for g in cats]+
            [[r"\midrule Total",*tab.sum().tolist(),int(tab.to_numpy().sum())]])
    assert tab.to_numpy().trace()==139 and tab.loc[cats[1:],cats[1:]].to_numpy().trace()==123
    for matrix, expected in [(tab, 0.873), (tab.loc[cats[1:], cats[1:]], 0.830)]:
        cells = matrix.to_numpy()
        total = cells.sum()
        observed = cells.trace() / total
        chance = cells.sum(axis=0) @ cells.sum(axis=1) / total**2
        assert round((observed - chance) / (1 - chance), 3) == expected
    print("Checked figures and tables against the original records and both reviews.")

if __name__=="__main__":
    main()
