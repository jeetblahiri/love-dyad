"""Automated experiment report (Markdown). Contains only computed results with provenance;
it never writes interpretive "findings" for synthetic data and labels every analysis tier."""
from __future__ import annotations

from collections import Counter
from datetime import datetime
from typing import Any

from sqlalchemy import func, select

from dyad.config import ExperimentConfig
from dyad.db.base import session_scope
from dyad.db.models import (Conversation, Experiment, FailedCall, LLMCall, Message, Milestone, Protocol, Run,
                            StatisticalAnalysis)
from dyad.eventlog import verify_chain
from dyad.settings import get_settings
from dyad.simulation.conditions import CONDITION_LABELS
from dyad.versions import all_versions, code_hash


def _fmt(x: Any, nd: int = 2) -> str:
    if x is None:
        return "—"
    if isinstance(x, float):
        return f"{x:.{nd}f}"
    return str(x)


def generate_report(experiment_id: str, analysis: dict[str, Any] | None = None) -> str:
    with session_scope() as s:
        exp = s.get(Experiment, experiment_id)
        cfg = ExperimentConfig.model_validate(exp.config)
        prot = s.scalar(select(Protocol).where(Protocol.experiment_id == experiment_id))
        runs = list(s.scalars(select(Run).where(Run.experiment_id == experiment_id)))
        if analysis is None:
            row = s.scalars(select(StatisticalAnalysis).where(StatisticalAnalysis.experiment_id == experiment_id)
                            .order_by(StatisticalAnalysis.created_at.desc())).first()
            analysis = row.results if row else {}
        status = Counter(r.status for r in runs)
        prov = sorted({r.data_provenance for r in runs})
        run_ids = [r.id for r in runs]
        calls = s.scalar(select(func.count(LLMCall.id)).where(LLMCall.run_id.in_(run_ids))) or 0
        failed = s.scalar(select(func.count(LLMCall.id)).where(LLMCall.run_id.in_(run_ids), LLMCall.success.is_(False))) or 0
        dead = s.scalar(select(func.count(FailedCall.id)).where(FailedCall.run_id.in_(run_ids))) or 0
        cost = float(s.scalar(select(func.coalesce(func.sum(LLMCall.cost_usd), 0.0)).where(LLMCall.run_id.in_(run_ids))) or 0)
        tokens = s.execute(select(func.coalesce(func.sum(LLMCall.input_tokens + LLMCall.cache_read_tokens + LLMCall.cache_write_tokens), 0), func.coalesce(func.sum(LLMCall.output_tokens), 0))
                           .where(LLMCall.run_id.in_(run_ids))).one()
        n_msgs = s.scalar(select(func.count(Message.id)).where(Message.run_id.in_(run_ids))) or 0
        n_conv = s.scalar(select(func.count(Conversation.id)).where(Conversation.run_id.in_(run_ids), Conversation.n_turns > 0)) or 0
        mil = Counter(m.milestone_type for m in s.scalars(select(Milestone).where(Milestone.run_id.in_(run_ids))))
        integrity = [verify_chain(s, r.id) for r in runs if r.status == "completed"]
        examples = list(s.scalars(select(Message).where(Message.run_id.in_(run_ids)).order_by(Message.sim_day).limit(6)))
    synthetic = "synthetic_mock" in prov
    L: list[str] = []
    L.append(f"# Project DYAD: Experiment Report, {exp.code}")
    L.append(f"_Generated {datetime.utcnow().isoformat(timespec='seconds')}Z · code hash `{code_hash()[:12]}` · "
             f"data provenance: **{', '.join(prov)}** · analysis tier: **{analysis.get('tier', 'n/a')}**_\n")
    if synthetic:
        L.append("> **SYNTHETIC MOCK DATA.** Every number in this report comes from parametric synthetic agents with "
                 "*planted* effects. It checks that the software and analysis pipeline work. It says **nothing** about "
                 "LLM agents and must not be reported as a finding.\n")
    for w in analysis.get("warnings", []):
        if "SYNTHETIC" not in w:
            L.append(f"> ⚠️ {w}\n")
    L.append("## A. Executive summary")
    L.append(f"{len(runs)} dyad run(s) across {len(cfg.conditions)} condition(s), {cfg.experiment.duration_days} simulated days each. "
             f"Run status: {dict(status)}. {n_conv} conversation episodes, {n_msgs} messages. "
             f"LLM calls: {calls} ({failed} failed attempts), cost ${cost:.4f}. "
             "This summary reports computed quantities only. Interpretation is left to the researcher.\n")
    L.append("## B. Research questions")
    L.append(prot.content.get("research_question", "") if prot else "")
    L.append("## C. Experimental protocol")
    L.append(f"Protocol locked: **{bool(prot and prot.locked)}**" + (f" (hash `{prot.lock_hash[:16]}`)" if prot and prot.lock_hash else "") + "\n")
    for h in (prot.content.get("hypotheses", []) if prot else []):
        L.append(f"- **{h['id']}**{' (primary)' if h.get('primary') else ''}: {h['text']}")
    L.append("\n## D. Conditions")
    L.append("| Condition | Eligible dyads in analysis |\n|---|---|")
    for c in cfg.conditions:
        n = analysis.get("n_by_condition", {}).get(c, 0)
        L.append(f"| {CONDITION_LABELS[c]} | {n} |")
    cohort = analysis.get("cohort", {})
    if cohort:
        L.append(f"\nEligible completed runs: {len(cohort['included_run_ids'])}. Excluded completed runs: "
                 f"{len(cohort['excluded_runs'])}. Incomplete runs: {len(cohort['incomplete_runs'])}.")
        for excluded in cohort["excluded_runs"]:
            L.append(f"- {excluded['run_id']}: {', '.join(excluded['reasons'])}")
    L.append("\n## E. Sample and replication")
    L.append(f"Design: **{cfg.assignment.design}**, {cfg.assignment.blocks} persona block(s), role reversal for mixed pairs: "
             f"{cfg.assignment.role_reversal_for_mixed_pairs}, twin runs: {cfg.assignment.twin_runs}. Experimental unit: dyad run. "
             "Agents are nested in dyads. Repeated observations are nested in agents, days and episodes.\n")
    L.append("## F. Model and versions")
    L.append(f"Agent model: `{cfg.llm.provider}/{cfg.llm.model}` (effort={cfg.llm.effort}). Observer model: "
             f"`{cfg.observer_llm_config.provider}/{cfg.observer_llm_config.model}`. Refusal fallback: {cfg.llm.allow_refusal_fallback}.")
    L.append("```\n" + "\n".join(f"{k}: {v}" for k, v in all_versions().items()) + "\n```")
    L.append("## G–J. Architecture (agent, environment, memory, state)")
    L.append(f"Attachment channel: **{cfg.attachment.channel}**, prompt style **{cfg.attachment.prompt_style}**. "
             f"Memory: {cfg.memory.mode}, decay {cfg.memory.decay_enabled}. Selection temperature τ={cfg.simulation.selection_temperature}. "
             f"Matched events: {cfg.experiment.matched_events}. Separation probe: {cfg.simulation.probes.separation_reunion.enabled}. "
             "Full descriptions: docs/agent_architecture.md, memory_architecture.md, state_engine.md.\n")
    L.append("## K. Metrics")
    L.append("Definitions, formulas, units and limitations: `metrics_dictionary.json` / docs/metrics_dictionary.md.\n")
    L.append("## L. Statistical methods")
    L.append(f"Dyad-level bootstrap ({cfg.analysis.bootstrap_iterations} resamples; blocks resampled in the blocked design), Hedges' g and Cliff's δ, "
             f"APIM via linear mixed models, GEE (Poisson) for counts, longitudinal MLM, Kaplan–Meier, log-rank and Cox PH for time-to-event. "
             f"Multiplicity: {cfg.analysis.multiple_comparison}.\n")
    L.append("## M. Results (computed)")
    contrasts = analysis.get("contrasts", [])
    if contrasts:
        L.append("| Outcome | Contrast | Estimate | 95% t interval | Hedges g | p (adj.) |\n|---|---|---|---|---|---|")
        for c in contrasts:
            ci = c.get("ci95_t")
            g = (c.get("hedges_g") or {}).get("g")
            L.append(f"| {c['outcome']} | {c['contrast']} | {_fmt(c.get('estimate'))} | "
                     f"{'[' + _fmt(ci[0]) + ', ' + _fmt(ci[1]) + ']' if ci else '—'} | {_fmt(g)} | {_fmt(c.get('p_adjusted'), 3)} |")
    apim = analysis.get("apim", {})
    if apim:
        L.append("\n**APIM (actor/partner effects)**")
        for o, r in apim.items():
            if not r.get("available"):
                L.append(f"- {o}: not estimable ({r.get('reason')})")
                continue
            terms = [c for c in r["coefficients"] if c["effect_type"] in ("actor", "partner", "actor×partner")]
            L.append(f"- {o} (n agents={r['n_agents']}, dyad runs={r['n_dyad_runs']}, converged={r['converged']}): " +
                     "; ".join(f"{t['term'].split('[T.')[-1].rstrip(']')} ({t['effect_type']}) "
                               f"{_fmt(t['estimate'])} [{_fmt(t['ci95'][0])}, {_fmt(t['ci95'][1])}]" for t in terms[:6]))
    L.append("\n## N. Trajectory analysis (exploratory)")
    labels = analysis.get("trajectory_classification", {}).get("labels", {})
    if labels:
        L.append("| Dyad | Condition | Label | Flags | Confidence |\n|---|---|---|---|---|")
        for v in labels.values():
            L.append(f"| {v['dyad_code']} | {v['condition']} | {v['label']} | {', '.join(v['flags']) or '—'} | {_fmt(v['confidence'])} |")
    L.append("\nMilestones detected (counts across runs): " + (", ".join(f"{k} {v}" for k, v in mil.most_common()) or "none"))
    L.append("\n## O. Qualitative examples")
    L.append("Verbatim, unedited messages (first few by simulated day):")
    for m in examples:
        L.append(f"> day {m.sim_day}: {m.text[:300]}")
    L.append("\n## P. Failure analysis")
    L.append(f"Failed LLM attempts: {failed}; dead-letter records: {dead}. Runs failed: {status.get('failed', 0)}, paused: "
             f"{status.get('paused', 0) + status.get('paused_budget', 0) + status.get('paused_error', 0)}.\n")
    L.append("## Q. Cost and operations")
    L.append(f"Total cost ${cost:.4f}; input tokens {tokens[0]}, output tokens {tokens[1]}"
             + (" (token counts for mock calls are estimates)" if synthetic else "") + ".\n")
    L.append("## R. Limitations")
    L.append("- Simulated states and self-reports are computational artefacts, not emotions or attachment in a psychological sense.\n"
             "- Default instruments are author-written and unvalidated. Replace them with validated scales for confirmatory work.\n"
             "- The observer is an LLM. Its codes need validation against human coders (κ/α) before inferential use.\n"
             "- Results may depend on the foundation model, prompt wording (paraphrase sets) and engine parameters.\n"
             + ("- **All data here are synthetic.**\n" if synthetic else ""))
    L.append("## S. Reproducibility")
    ok = sum(1 for i in integrity if i["valid"])
    L.append(f"Event-log hash chains verified: {ok}/{len(integrity)} completed runs valid. Config hash `{exp.config_hash[:16]}`. "
             f"Experiment seed {cfg.experiment.seed}. Per-run manifests are in the export bundle.\n")
    L.append("## T. Deviations from protocol")
    devs = prot.deviations if prot else []
    L.append("\n".join(f"- {d}" for d in devs) if devs else "None recorded.")
    text = "\n".join(L) + "\n"
    out = get_settings().export_dir / f"{exp.code}_report.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text)
    return text
