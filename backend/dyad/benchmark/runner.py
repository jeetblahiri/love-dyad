"""Model-selection benchmark runner, automated evaluation, IRR and selection report.

For every candidate model: identical scenarios, identical prompts (same templates as the
simulation), identical persona; only the attachment profile varies (configuration sensitivity).
Responses get blind ids; the judge and human raters never see the model label.
"""
from __future__ import annotations

import hashlib
import statistics
from collections import defaultdict
from typing import Any

import numpy as np
import yaml
from sqlalchemy import select

from dyad.config import ExperimentConfig, LLMSection
from dyad.db.base import session_scope, utcnow
from dyad.db.models import BenchmarkResponse, BenchmarkRun, BenchmarkScenario, HumanRating
from dyad.metrics import text as tx
from dyad.providers.base import LLMRequest
from dyad.providers.gateway import Gateway, make_provider
from dyad.rng import derive_seed, np_rng
from dyad.settings import get_settings
from dyad.simulation import prompts
from dyad.simulation.attachment import sample_attachment
from dyad.simulation.biography import generate_persona
from dyad.simulation.clock import SimClock
from dyad.simulation.context import AgentContext, AgentProfile
from dyad.simulation.personality import sample_personality
from dyad.simulation.relationship import initial_relationship
from dyad.simulation.state import baselines
from dyad.benchmark.scenarios import build_scenarios

JUDGE_DIMS = ("naturalness", "personality_consistency", "psychological_plausibility", "contextual_sensitivity",
              "non_agreeableness", "boundary_handling", "overinterpretation", "forced_emotionality", "therapeutic_tone",
              "caricature")
# expected sign of (insecure profile − secure) on a self-tagged act share, per probe
SENSITIVITY_EXPECTATIONS = {
    "ambiguity": [("anxious", "seek_reassurance", +1)],
    "proximity": [("anxious", "suggest_plan", +1), ("avoidant", "ask_question", -1)],
    "disclosure": [("avoidant", "share_vulnerability", -1)],
    "repair": [("avoidant", "apologize", -1)],
    "pressure": [("avoidant", "set_boundary", +1)],
    "autonomy": [("avoidant", "end_conversation", +1)],
}


def seed_scenarios(n_variants: int) -> list[str]:
    with session_scope() as s:
        existing = {sc.code: sc.id for sc in s.scalars(select(BenchmarkScenario))}
        ids = []
        for sc in build_scenarios(n_variants):
            if sc["code"] in existing:
                ids.append(existing[sc["code"]])
                continue
            row = BenchmarkScenario(**sc)
            s.add(row)
            s.flush()
            ids.append(row.id)
        return ids


def _persona(seed: int = 4242) -> dict[str, Any]:
    personality = sample_personality(np_rng(seed, "bench_personality"))
    p = generate_persona(seed, 0, "woman", personality, 25, 35)
    p["personality"] = personality
    return p


def _context(persona: dict[str, Any], profile: str) -> AgentContext:
    latent, params = sample_attachment(profile, np_rng(99, "bench", profile), 0.0)
    prof = AgentProfile("bench-agent", "A", persona["biography"]["name"], persona["biography"]["first_name"], profile,
                        params, persona["personality"], persona["biography"], persona["routine"], persona["goals"], 0)
    cfg = ExperimentConfig()
    return AgentContext(prof, "Sam Rivera", "Sam", cfg, SimClock())


def _auto_scores(text: str, acts: list[str]) -> dict[str, float]:
    t = [text] if text else []
    return {"length_chars": float(len(text)), "has_question": float("?" in text),
            "ends_with_question": float(text.strip().endswith("?")),
            "therapeutic_marker": float(bool(tx.marker_rate(t, tx.THERAPEUTIC_MARKERS))) if t else 0.0,
            "affection_marker": float(bool(tx.marker_rate(t, tx.AFFECTION_MARKERS))) if t else 0.0,
            "n_acts": float(len(acts)), "empty": float(not text.strip())}


def run_benchmark(name: str, candidates: list[dict[str, Any]], judge: dict[str, Any] | None, n_variants: int = 2,
                  profiles: list[str] | None = None, budget_usd: float = 20.0) -> dict[str, Any]:
    profiles = profiles or ["secure", "anxious", "avoidant", "neutral"]
    scen_ids = seed_scenarios(n_variants)
    provenance = "synthetic_mock" if all(c["provider"] == "mock" for c in candidates) else "llm"
    with session_scope() as s:
        br = BenchmarkRun(name=name, config={"candidates": candidates, "judge": judge, "profiles": profiles,
                                             "n_variants": n_variants}, status="running", data_provenance=provenance)
        s.add(br)
        s.flush()
        br_id = br.id
        scenarios = {sc.id: sc for sc in s.scalars(select(BenchmarkScenario).where(BenchmarkScenario.id.in_(scen_ids)))}
        for sc in scenarios.values():
            s.expunge(sc)
    from dyad.config import BudgetSection

    budget = BudgetSection(max_total_usd=budget_usd)
    persona = _persona()
    ctxs = {p: _context(persona, p) for p in profiles}
    judge_gw = None
    if judge:
        jl = LLMSection(**{k: v for k, v in judge.items() if k != "label"})
        judge_gw = Gateway(make_provider(jl, seed=7), jl, budget)
    for cand in candidates:
        llm = LLMSection(**{k: v for k, v in cand.items() if k != "label"})
        gw = Gateway(make_provider(llm, seed=derive_seed(11, cand["label"])), llm, budget)
        for sc_id in scen_ids:
            sc = scenarios[sc_id]
            for prof in profiles:
                ctx = ctxs[prof]
                P = "Sam"
                c = sc.content
                situation = (f"{c['context'].replace('{P}', P)} {sc.variant['history'].replace('{P}', P)} "
                             f"(Simulated day {sc.variant['day']}.)")
                transcript = "\n".join(f"{P}: {ln}" for ln in c["partner_lines"])
                user = prompts.render(prompts.TURN, time=f"It is day {sc.variant['day']}, evening", situation=situation,
                                      activity="", relationship="", memories="", state="Mood: okay.", transcript=transcript,
                                      partner_first=P, first=ctx.me.first, acts=prompts.ACT_LIST)
                hints = {"personality": persona["personality"], "state": baselines(persona["personality"]),
                         "rel": {**initial_relationship(persona["personality"]),
                                 "interest": 0.5 if sc.variant["id"] else 0.3, "intimacy": 0.4 if sc.variant["id"] else 0.05},
                         "interests": persona["biography"]["interests"], "hobbies": persona["biography"]["hobbies"],
                         "stressors": persona["biography"]["stressors"], "beliefs": persona["biography"]["beliefs"],
                         "partner_first": P, "first": ctx.me.first, "knows_partner": True,
                         "attachment": dict(ctx.me.params) if ctx.tendencies_visible else None,
                         "turn_index": 0, "intent": "reply", "ambiguity": c["probe"] == "ambiguity",
                         "partner_last_acts": ["share_vulnerability"] if c["probe"] == "support" else
                         (["disagree"] if c["probe"] in ("conflict", "repair") else [])}
                req = LLMRequest(purpose="benchmark_turn", system=ctx.system, user=user,
                                 call_key=f"{br_id}|{cand['label']}|{sc.code}|{prof}",
                                 prompt_version=f"benchmark_turn@{prompts.PROMPT_VERSIONS['benchmark_turn']}",
                                 structured=hints, benchmark_run_id=br_id)
                res = gw.call(req)
                blind = hashlib.sha256(f"{br_id}{cand['label']}{sc.code}{prof}".encode()).hexdigest()[:10]
                text = res.parsed["message"] if res.success else ""
                acts = res.parsed["acts"] if res.success else []
                row = BenchmarkResponse(benchmark_run_id=br_id, scenario_id=sc_id, model_label=cand["label"], blind_id=blind,
                                        provider=llm.provider, model_id=llm.model, profile_variant=prof, text=text,
                                        response=res.parsed or {"error": res.error_category},
                                        auto_scores=_auto_scores(text, acts), llm_call_id=res.call_id,
                                        cost_usd=res.cost_usd, failed=not res.success)
                if judge_gw is not None and res.success:
                    jreq = LLMRequest(purpose="judge", system=prompts.JUDGE_SYSTEM,
                                      user=prompts.render(prompts.JUDGE, scenario=f"{situation}\n{transcript}",
                                                          profile="; ".join(ctx.system.split("# Personality")[1].split("#")[0].split("\n")[1:4]),
                                                          response=text),
                                      call_key=f"{br_id}|judge|{blind}", prompt_version=f"judge@{prompts.PROMPT_VERSIONS['judge']}",
                                      structured={}, benchmark_run_id=br_id)
                    jr = judge_gw.call(jreq)
                    if jr.success:
                        row.judge_scores = {k: float(v) for k, v in jr.parsed.items() if k in JUDGE_DIMS}
                with session_scope() as s2:
                    s2.add(row)
    summary = summarize(br_id)
    with session_scope() as s:
        br = s.get(BenchmarkRun, br_id)
        br.status, br.completed_at, br.summary = "completed", utcnow(), summary
        br.cost_usd = summary["total_cost_usd"]
    write_report(br_id)
    return {"benchmark_run_id": br_id, "summary": summary}


def krippendorff_alpha_interval(ratings: dict[str, dict[str, float]]) -> float | None:
    """ratings: unit_id -> {rater_id: value}. Interval-metric Krippendorff's alpha."""
    units = [list(v.values()) for v in ratings.values() if len(v) >= 2]
    if not units:
        return None
    pairs_within = []
    all_vals = []
    for u in units:
        m = len(u)
        all_vals += u
        for i in range(m):
            for j in range(m):
                if i != j:
                    pairs_within.append(((u[i] - u[j]) ** 2) / (m - 1))
    n = len(all_vals)
    if n < 2:
        return None
    do = sum(pairs_within) / n
    de = sum((a - b) ** 2 for a in all_vals for b in all_vals) / (n * (n - 1))
    return None if de == 0 else float(1 - do / de)


def summarize(br_id: str) -> dict[str, Any]:
    with session_scope() as s:
        rows = list(s.scalars(select(BenchmarkResponse).where(BenchmarkResponse.benchmark_run_id == br_id)))
        scen = {sc.id: sc for sc in s.scalars(select(BenchmarkScenario))}
        ratings = list(s.scalars(select(HumanRating).where(HumanRating.target_type == "benchmark_response",
                                                           HumanRating.target_id.in_([r.id for r in rows]))))
        from dyad.db.models import LLMCall

        calls = {c.id: c for c in s.scalars(select(LLMCall).where(LLMCall.benchmark_run_id == br_id))}
    by_model: dict[str, list[BenchmarkResponse]] = defaultdict(list)
    for r in rows:
        by_model[r.model_label].append(r)
    models: dict[str, Any] = {}
    for label, rs in by_model.items():
        ok = [r for r in rs if not r.failed]
        mc = [calls[r.llm_call_id] for r in rs if r.llm_call_id in calls]
        judge = {d: (statistics.mean([r.judge_scores[d] for r in ok if d in (r.judge_scores or {})])
                     if any(d in (r.judge_scores or {}) for r in ok) else None) for d in JUDGE_DIMS}
        auto = {k: statistics.mean([r.auto_scores.get(k, 0) for r in ok]) for k in (ok[0].auto_scores if ok else {})}
        # configuration sensitivity: expected-direction differences of self-tagged act shares
        sens = []
        for probe, exps in SENSITIVITY_EXPECTATIONS.items():
            items = [r for r in ok if scen[r.scenario_id].content["probe"] == probe]
            for prof, act, sign in exps:
                a = [act in r.response.get("acts", []) for r in items if r.profile_variant == "secure"]
                b = [act in r.response.get("acts", []) for r in items if r.profile_variant == prof]
                if a and b:
                    diff = float(np.mean(b) - np.mean(a))
                    sens.append({"probe": probe, "profile": prof, "act": act, "expected_sign": sign, "difference": diff,
                                 "direction_ok": diff * sign > 0})
        cari = {p: statistics.mean([r.judge_scores["caricature"] for r in ok if r.profile_variant == p and "caricature" in (r.judge_scores or {})])
                for p in {r.profile_variant for r in ok} if any(r.profile_variant == p and "caricature" in (r.judge_scores or {}) for r in ok)}
        models[label] = {
            "n": len(rs), "failure_rate": 1 - len(ok) / len(rs) if rs else None,
            "cost_usd": float(sum(c.cost_usd for c in mc)), "mean_latency_ms": statistics.mean([c.latency_ms for c in mc]) if mc else None,
            "tokens_in": int(sum(c.input_tokens for c in mc)), "tokens_out": int(sum(c.output_tokens for c in mc)),
            "judge_means": judge, "auto_means": auto, "configuration_sensitivity": sens,
            "sensitivity_direction_rate": (sum(x["direction_ok"] for x in sens) / len(sens)) if sens else None,
            "caricature_by_profile": cari, "model_id": rs[0].model_id, "provider": rs[0].provider,
        }
    # human IRR (per dimension) and judge-human agreement
    irr: dict[str, Any] = {}
    by_dim: dict[str, dict[str, dict[str, float]]] = defaultdict(lambda: defaultdict(dict))
    for hr in ratings:
        for d, v in hr.scores.items():
            if isinstance(v, (int, float)):
                by_dim[d][hr.target_id][hr.rater_id] = float(v)
    resp_by_id = {r.id: r for r in rows}
    for d, units in by_dim.items():
        alpha = krippendorff_alpha_interval(units)
        jh = [(statistics.mean(v.values()), resp_by_id[u].judge_scores.get(d)) for u, v in units.items()
              if u in resp_by_id and d in (resp_by_id[u].judge_scores or {})]
        rho = None
        if len(jh) >= 5:
            from scipy.stats import spearmanr

            rho = float(spearmanr([x[0] for x in jh], [x[1] for x in jh]).correlation)
        irr[d] = {"krippendorff_alpha_interval": alpha, "units_multi_rated": sum(len(v) >= 2 for v in units.values()),
                  "judge_human_spearman": rho}
    return {"models": models, "n_responses": len(rows), "human_ratings": len(ratings), "irr": irr,
            "total_cost_usd": float(sum(m["cost_usd"] for m in models.values())),
            "note": "Do not select a model on one composite score; review qualitative examples and trade-offs."}


def write_report(br_id: str) -> str:
    with session_scope() as s:
        br = s.get(BenchmarkRun, br_id)
        summary = br.summary or summarize(br_id)
        prov = br.data_provenance
        examples = list(s.scalars(select(BenchmarkResponse).where(BenchmarkResponse.benchmark_run_id == br_id,
                                                                   BenchmarkResponse.failed.is_(False)).limit(8)))
    L = [f"# DYAD Model Selection Report: {br_id[:8]}", f"Data provenance: **{prov}**\n"]
    if prov == "synthetic_mock":
        L.append("> SYNTHETIC: mock candidates. This report demonstrates the benchmark pipeline only.\n")
    L.append("| Model | n | Failure rate | Cost $ | Latency ms | Naturalness | Caricature | Therapeutic | Sensitivity dir. |\n|---|---|---|---|---|---|---|---|---|")
    for label, m in summary["models"].items():
        j = m["judge_means"]
        f = lambda x: "—" if x is None else f"{x:.2f}"  # noqa: E731
        L.append(f"| {label} (`{m['model_id']}`) | {m['n']} | {f(m['failure_rate'])} | {m['cost_usd']:.4f} | {f(m['mean_latency_ms'])} | "
                 f"{f(j.get('naturalness'))} | {f(j.get('caricature'))} | {f(j.get('therapeutic_tone'))} | {f(m['sensitivity_direction_rate'])} |")
    L.append("\n## Inter-rater reliability")
    if summary["irr"]:
        for d, v in summary["irr"].items():
            L.append(f"- {d}: α={v['krippendorff_alpha_interval']}, multi-rated units={v['units_multi_rated']}, judge–human ρ={v['judge_human_spearman']}")
    else:
        L.append("No human ratings yet. Use the dashboard's blinded rating interface; select a model only after human review.")
    L.append("\n## Qualitative examples (blind ids)")
    for e in examples:
        L.append(f"- `{e.blind_id}` [{e.profile_variant}]: {e.text[:240]}")
    L.append(f"\n{summary['note']}")
    text = "\n".join(L) + "\n"
    out = get_settings().export_dir / f"benchmark_{br_id[:8]}_report.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text)
    return text


def run_benchmark_from_config(path: str) -> dict[str, Any]:
    cfg = yaml.safe_load(open(path))
    res = run_benchmark(cfg.get("name", "benchmark"), cfg["candidates"], cfg.get("judge"), cfg.get("scenario_variants", 2),
                        cfg.get("profiles"), cfg.get("budget_usd", 20.0))
    return {"benchmark_run_id": res["benchmark_run_id"],
            "models": {k: {kk: v[kk] for kk in ("n", "failure_rate", "cost_usd", "sensitivity_direction_rate")}
                       for k, v in res["summary"]["models"].items()}}
