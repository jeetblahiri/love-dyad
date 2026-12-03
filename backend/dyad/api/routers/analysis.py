"""Overview, condition comparison, statistics, costs, benchmark, exports, reports, system info."""
from __future__ import annotations

import os
import threading
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from fastapi.responses import FileResponse, PlainTextResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from dyad.api.common import get_db, get_or_404, to_dict
from dyad.config import ExperimentConfig
from dyad.db.models import (BenchmarkResponse, BenchmarkRun, BenchmarkScenario, Conversation, DailyMetric, Dyad,
                            Experiment, HumanRating, LLMCall, Message, Run, RunMetric, StatisticalAnalysis)
from dyad.metrics.registry import METRICS, metric_dictionary
from dyad.settings import get_settings
from dyad.simulation.conditions import CONDITION_LABELS, CONDITION_STYLES
from dyad.stats.core import power_curve, simulate_power
from dyad.versions import all_versions, code_hash

router = APIRouter(tags=["analysis"])


def _runs(s: Session, eid: str) -> list[Run]:
    return list(s.scalars(select(Run).where(Run.experiment_id == eid)))


@router.get("/experiments/{eid}/overview")
def overview(eid: str, s: Session = Depends(get_db)) -> dict[str, Any]:
    e = get_or_404(s, Experiment, eid)
    runs = _runs(s, eid)
    ids = [r.id for r in runs]
    dyads = {d.id: d for d in s.scalars(select(Dyad).where(Dyad.experiment_id == eid))}
    by_day_cond: dict[tuple[int, str], float] = defaultdict(float)
    n_cond = Counter(dyads[r.dyad_id].condition_code for r in runs)
    for run_id, day, val in s.execute(select(DailyMetric.run_id, DailyMetric.sim_day, DailyMetric.value).where(
            DailyMetric.run_id.in_(ids), DailyMetric.metric == "messages", DailyMetric.agent_id.is_(None))).all():
        r = next(x for x in runs if x.id == run_id)
        by_day_cond[(day, dyads[r.dyad_id].condition_code)] += val or 0
    activity = defaultdict(dict)
    for (day, cond), v in by_day_cond.items():
        activity[day][cond] = v / max(1, n_cond[cond])
    cost_by_day = defaultdict(float)
    for day, c in s.execute(select(LLMCall.sim_day, func.sum(LLMCall.cost_usd)).where(LLMCall.run_id.in_(ids))
                            .group_by(LLMCall.sim_day)).all():
        cost_by_day[day or 0] += float(c or 0)
    asym = {}
    for run_id, v in s.execute(select(RunMetric.run_id, RunMetric.value).where(RunMetric.run_id.in_(ids),
                                                                              RunMetric.metric == "initiation_asymmetry")).all():
        r = next(x for x in runs if x.id == run_id)
        asym[dyads[r.dyad_id].code] = {"value": v, "condition": dyads[r.dyad_id].condition_code}
    heat = defaultdict(dict)
    for run_id, day, val in s.execute(select(DailyMetric.run_id, DailyMetric.sim_day, DailyMetric.value).where(
            DailyMetric.run_id.in_(ids), DailyMetric.metric == "messages", DailyMetric.agent_id.is_(None))).all():
        r = next(x for x in runs if x.id == run_id)
        heat[dyads[r.dyad_id].code + (f"·t{r.twin_index}" if r.twin_index else "")][day] = val
    return {
        "experiment": {"id": e.id, "code": e.code, "name": e.name, "mode": e.mode, "status": e.status},
        "totals": {"runs": len(runs), "dyads": len(dyads),
                   "completed": sum(r.status == "completed" for r in runs),
                   "active": sum(r.status in ("running", "queued") for r in runs),
                   "sim_days": int(sum(max(0, min(r.current_day - 1, r.duration_days)) for r in runs)),
                   "interactions": s.scalar(select(func.count(Conversation.id)).where(Conversation.run_id.in_(ids), Conversation.n_turns > 0)) or 0,
                   "messages": s.scalar(select(func.count(Message.id)).where(Message.run_id.in_(ids))) or 0,
                   "cost_usd": float(s.scalar(select(func.coalesce(func.sum(LLMCall.cost_usd), 0.0)).where(LLMCall.run_id.in_(ids))) or 0)},
        "provenance": sorted({r.data_provenance for r in runs}),
        "condition_distribution": dict(n_cond), "run_status": dict(Counter(r.status for r in runs)),
        "activity_by_day": [{"day": d, **v} for d, v in sorted(activity.items())],
        "cost_by_day": [{"day": d, "cost_usd": v} for d, v in sorted(cost_by_day.items())],
        "initiation_asymmetry": asym, "heatmap": heat, "condition_labels": CONDITION_LABELS,
    }


@router.get("/experiments/{eid}/conditions")
def conditions(eid: str, s: Session = Depends(get_db)) -> list[dict[str, Any]]:
    e = get_or_404(s, Experiment, eid)
    runs = _runs(s, eid)
    dyads = {d.id: d for d in s.scalars(select(Dyad).where(Dyad.experiment_id == eid))}
    out = []
    for cond in e.config["conditions"]:
        cr = [r for r in runs if dyads[r.dyad_id].condition_code == cond]
        ids = [r.id for r in cr]
        daily = defaultdict(list)
        for day, val in s.execute(select(DailyMetric.sim_day, DailyMetric.value).where(
                DailyMetric.run_id.in_(ids), DailyMetric.metric == "messages", DailyMetric.agent_id.is_(None))).all():
            daily[day].append(val or 0)
        out.append({"condition": cond, "label": CONDITION_LABELS[cond], "styles": CONDITION_STYLES[cond],
                    "replications": len({dyads[r.dyad_id].block_index for r in cr}), "dyads": len({r.dyad_id for r in cr}),
                    "runs": len(cr), "active_runs": sum(r.status in ("running", "queued") for r in cr),
                    "status": dict(Counter(r.status for r in cr)),
                    "interactions": s.scalar(select(func.count(Conversation.id)).where(Conversation.run_id.in_(ids), Conversation.n_turns > 0)) or 0,
                    "messages": s.scalar(select(func.count(Message.id)).where(Message.run_id.in_(ids))) or 0,
                    "avg_trajectory": [{"day": d, "messages": sum(v) / len(v)} for d, v in sorted(daily.items())],
                    "run_ids": ids, "dyad_ids": sorted({r.dyad_id for r in cr})})
    return out


@router.get("/experiments/{eid}/compare")
def compare(eid: str, metric: str = Query(...), agent_level: bool = False, s: Session = Depends(get_db)) -> dict[str, Any]:
    if metric not in METRICS:
        raise HTTPException(404, "unknown metric")
    runs = {r.id: r for r in _runs(s, eid) if r.status == "completed"}
    dyads = {d.id: d for d in s.scalars(select(Dyad).where(Dyad.experiment_id == eid))}
    q = select(RunMetric).where(RunMetric.run_id.in_(list(runs)), RunMetric.metric == metric)
    q = q.where(RunMetric.agent_id.is_not(None)) if agent_level else q.where(RunMetric.agent_id.is_(None))
    from dyad.db.models import Agent

    agents = {a.id: a for a in s.scalars(select(Agent).where(Agent.experiment_id == eid))}
    points = []
    for m in s.scalars(q):
        r = runs[m.run_id]
        d = dyads[r.dyad_id]
        pt = {"run_id": m.run_id, "dyad_code": d.code, "condition": d.condition_code, "block": d.block_index,
              "value": m.value}
        if agent_level and m.agent_id in agents:
            a = agents[m.agent_id]
            other = next((x for x in agents.values() if x.dyad_id == a.dyad_id and x.id != a.id), None)
            pt.update(agent_id=a.id, role=a.role, actor_style=a.attachment_style,
                      partner_style=other.attachment_style if other else None)
        points.append(pt)
    return {"metric": METRICS[metric].__dict__, "points": points, "condition_labels": CONDITION_LABELS}


@router.get("/experiments/{eid}/daily")
def daily(eid: str, metric: str = Query(...), s: Session = Depends(get_db)) -> dict[str, Any]:
    runs = {r.id: r for r in _runs(s, eid)}
    dyads = {d.id: d for d in s.scalars(select(Dyad).where(Dyad.experiment_id == eid))}
    rows = s.execute(select(DailyMetric.run_id, DailyMetric.agent_id, DailyMetric.sim_day, DailyMetric.value)
                     .where(DailyMetric.run_id.in_(list(runs)), DailyMetric.metric == metric)).all()
    by = defaultdict(lambda: defaultdict(list))
    for rid, aid, day, val in rows:
        by[dyads[runs[rid].dyad_id].condition_code][day].append(val)
    out = {}
    import statistics

    for cond, days in by.items():
        out[cond] = [{"day": d, "mean": statistics.mean(v), "sd": statistics.stdev(v) if len(v) > 1 else None, "n": len(v)}
                     for d, v in sorted(days.items()) if v]
    return {"metric": metric, "by_condition": out}


# ---- statistics --------------------------------------------------------------------------------
_analysis_lock = threading.Lock()


@router.post("/experiments/{eid}/analysis")
def analyze(eid: str, body: dict[str, Any] = Body(default={}), s: Session = Depends(get_db)) -> dict[str, Any]:
    get_or_404(s, Experiment, eid)
    s.commit()
    from dyad.stats.analysis import run_analysis

    with _analysis_lock:
        return run_analysis(eid, body.get("dyad_outcomes"), body.get("agent_outcomes"))


@router.get("/experiments/{eid}/analysis")
def latest_analysis(eid: str, s: Session = Depends(get_db)) -> dict[str, Any]:
    row = s.scalars(select(StatisticalAnalysis).where(StatisticalAnalysis.experiment_id == eid)
                    .order_by(StatisticalAnalysis.created_at.desc())).first()
    if row is None:
        raise HTTPException(404, "no analysis yet")
    return {**to_dict(row, exclude=("results",)), "results": row.results}


@router.get("/metrics/dictionary")
def dictionary() -> list[dict[str, Any]]:
    return metric_dictionary()


@router.get("/stats/power")
def power(d: float = 0.5, n: int = 10, blocked: bool = True, block_share: float = 0.5) -> dict[str, Any]:
    return {"point": simulate_power(d, n, blocked=blocked, block_sd_share=block_share),
            "curve": power_curve(d, [3, 5, 8, 10, 15, 20, 30, 40], blocked, block_share)}


# ---- costs -------------------------------------------------------------------------------------
@router.get("/costs")
def costs(experiment_id: str | None = None, s: Session = Depends(get_db)) -> dict[str, Any]:
    q = select(LLMCall)
    if experiment_id:
        q = q.where(LLMCall.experiment_id == experiment_id)
    rows = s.execute(q.with_only_columns(LLMCall.run_id, LLMCall.agent_id, LLMCall.purpose, LLMCall.model_requested,
                                         LLMCall.provider, LLMCall.cost_usd, LLMCall.input_tokens, LLMCall.output_tokens,
                                         LLMCall.success, LLMCall.sim_day, LLMCall.latency_ms)).all()
    agg = lambda key: {k: round(v, 6) for k, v in _sum(rows, key).items()}  # noqa: E731
    total = sum(r.cost_usd for r in rows)
    out: dict[str, Any] = {
        "total_usd": total, "calls": len(rows), "failed_calls": sum(not r.success for r in rows),
        "failed_cost_usd": sum(r.cost_usd for r in rows if not r.success),
        "tokens": {"input": sum(r.input_tokens for r in rows), "output": sum(r.output_tokens for r in rows)},
        "by_run": agg(lambda r: r.run_id or "benchmark"), "by_agent": agg(lambda r: r.agent_id or "—"),
        "by_purpose": agg(lambda r: r.purpose), "by_model": agg(lambda r: f"{r.provider}/{r.model_requested}"),
        "by_sim_day": agg(lambda r: str(r.sim_day if r.sim_day is not None else -1)),
        "mean_latency_ms": (sum(r.latency_ms for r in rows) / len(rows)) if rows else None,
        "calls_by_purpose": dict(Counter(r.purpose for r in rows)),
    }
    if experiment_id:
        exp = s.get(Experiment, experiment_id)
        cfg = ExperimentConfig.model_validate(exp.config)
        runs = _runs(s, experiment_id)
        done_days = sum(max(0, min(r.current_day - 1, r.duration_days)) for r in runs)
        total_days = sum(r.duration_days for r in runs)
        per_day = total / done_days if done_days else None
        out.update(budget_usd=cfg.budget.max_total_usd, budget_used_share=total / cfg.budget.max_total_usd if cfg.budget.max_total_usd else None,
                   cost_per_dyad_day=per_day,
                   estimated_remaining_usd=per_day * (total_days - done_days) if per_day is not None else None,
                   warning_threshold=cfg.budget.warning_threshold)
    return out


def _sum(rows, keyf) -> dict[str, float]:
    d: dict[str, float] = defaultdict(float)
    for r in rows:
        d[keyf(r)] += r.cost_usd
    return d


# ---- benchmark ----------------------------------------------------------------------------------
@router.get("/benchmark/scenarios")
def scenarios(s: Session = Depends(get_db)) -> list[dict[str, Any]]:
    rows = list(s.scalars(select(BenchmarkScenario).order_by(BenchmarkScenario.base_index, BenchmarkScenario.code)))
    if not rows:
        from dyad.benchmark.scenarios import build_scenarios

        return [{**x, "id": None} for x in build_scenarios(2)]
    return [to_dict(r) for r in rows]


@router.get("/benchmark/runs")
def benchmark_runs(s: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return [to_dict(b) for b in s.scalars(select(BenchmarkRun).order_by(BenchmarkRun.created_at.desc()))]


@router.post("/benchmark/runs")
def start_benchmark(body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    from dyad.benchmark.runner import run_benchmark

    if not body.get("candidates"):
        raise HTTPException(422, "candidates required")

    def work():
        run_benchmark(body.get("name", "benchmark"), body["candidates"], body.get("judge"), body.get("scenario_variants", 2),
                      body.get("profiles"), body.get("budget_usd", 20.0))
    t = threading.Thread(target=work, daemon=True, name="dyad-benchmark")
    t.start()
    return {"started": True}


@router.get("/benchmark/runs/{bid}")
def benchmark_run(bid: str, s: Session = Depends(get_db)) -> dict[str, Any]:
    return to_dict(get_or_404(s, BenchmarkRun, bid))


@router.get("/benchmark/runs/{bid}/responses")
def benchmark_responses(bid: str, blind: bool = True, limit: int = 50, offset: int = 0, s: Session = Depends(get_db)):
    scen = {x.id: x for x in s.scalars(select(BenchmarkScenario))}
    rows = list(s.scalars(select(BenchmarkResponse).where(BenchmarkResponse.benchmark_run_id == bid)
                          .order_by(BenchmarkResponse.blind_id).offset(offset).limit(limit)))
    total = s.scalar(select(func.count(BenchmarkResponse.id)).where(BenchmarkResponse.benchmark_run_id == bid))
    out = []
    for r in rows:
        sc = scen.get(r.scenario_id)
        item = {"id": r.id, "blind_id": r.blind_id, "text": r.text, "failed": r.failed,
                "scenario": {"code": sc.code, "title": sc.title, "category": sc.content["category_name"],
                             "context": sc.content["context"].replace("{P}", "Sam"),
                             "partner_lines": sc.content["partner_lines"]} if sc else None,
                "n_ratings": s.scalar(select(func.count(HumanRating.id)).where(HumanRating.target_id == r.id))}
        if not blind:
            item.update(model_label=r.model_label, model_id=r.model_id, profile=r.profile_variant,
                        judge_scores=r.judge_scores, auto_scores=r.auto_scores)
        out.append(item)
    return {"items": out, "total": total}


@router.post("/ratings")
def rate(body: dict[str, Any] = Body(...), s: Session = Depends(get_db)) -> dict[str, Any]:
    for k in ("target_type", "target_id", "rater_id", "scores"):
        if k not in body:
            raise HTTPException(422, f"{k} required")
    hr = HumanRating(target_type=body["target_type"], target_id=body["target_id"], rater_id=body["rater_id"],
                     scores=body["scores"], comment=body.get("comment", ""))
    s.add(hr)
    s.flush()
    return to_dict(hr)


@router.post("/benchmark/runs/{bid}/summarize")
def resummarize(bid: str, s: Session = Depends(get_db)) -> dict[str, Any]:
    from dyad.benchmark.runner import summarize, write_report

    b = get_or_404(s, BenchmarkRun, bid)
    s.commit()
    summary = summarize(bid)
    b.summary = summary
    s.commit()
    write_report(bid)
    return summary


@router.get("/benchmark/runs/{bid}/report", response_class=PlainTextResponse)
def benchmark_report(bid: str) -> str:
    from dyad.benchmark.runner import write_report

    return write_report(bid)


# ---- exports & reports -------------------------------------------------------------------------
@router.post("/experiments/{eid}/export")
def export(eid: str, body: dict[str, Any] = Body(default={}), s: Session = Depends(get_db)) -> dict[str, Any]:
    get_or_404(s, Experiment, eid)
    s.commit()
    from dyad.exports import FORMATS, export_experiment

    fmts = tuple(f for f in body.get("formats", ["csv", "jsonl"]) if f in FORMATS)
    res = export_experiment(eid, formats=fmts or ("csv",), tables=body.get("tables"),
                            include_llm_payloads=bool(body.get("include_llm_payloads")))
    res["bundle_name"] = Path(res["bundle"]).name if res.get("bundle") else None
    return res


@router.get("/exports")
def exports() -> list[dict[str, Any]]:
    from dyad.exports import list_exports

    return list_exports()


@router.get("/exports/{name}")
def download(name: str):
    base = get_settings().export_dir.resolve()
    path = (base / name).resolve()
    if base not in path.parents or not path.exists() or path.suffix not in (".zip", ".md"):
        raise HTTPException(404, "export not found")
    return FileResponse(path, filename=path.name)


@router.get("/experiments/{eid}/report", response_class=PlainTextResponse)
def report(eid: str, s: Session = Depends(get_db)) -> str:
    get_or_404(s, Experiment, eid)
    s.commit()
    from dyad.report import generate_report

    return generate_report(eid)


@router.get("/system")
def system() -> dict[str, Any]:
    from dyad.jobs import get_manager

    url = get_settings().database_url
    return {"versions": all_versions(), "code_hash": code_hash(),
            "database": "sqlite" if url.startswith("sqlite") else url.split("://")[0],
            "credentials": {"anthropic": bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")),
                            "openai": bool(os.environ.get("OPENAI_API_KEY"))},
            "active_runs": get_manager().active(),
            "provenance_legend": {"synthetic_mock": "parametric synthetic agents. NOT research data",
                                  "llm": "real LLM agents", "replay": "deterministic replay of recorded LLM outputs"}}
