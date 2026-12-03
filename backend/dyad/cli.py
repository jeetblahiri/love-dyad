"""DYAD command-line interface."""
from __future__ import annotations

import argparse
import json
import logging
import sys
import time

from sqlalchemy import select


def _json(o) -> None:
    print(json.dumps(o, indent=1, default=str))


def cmd_init_db(_a) -> None:
    from dyad.db.base import create_all

    create_all()
    print("database ready")


def _create(config_path: str, code: str | None = None) -> tuple[str, list[str]]:
    from dyad.config import load_config
    from dyad.db.base import create_all, session_scope
    from dyad.simulation.population import create_experiment, generate_population

    create_all()
    cfg = load_config(config_path)
    with session_scope() as s:
        exp = create_experiment(s, cfg, code)
        runs = generate_population(s, exp)
        return exp.id, [r.id for r in runs]


def cmd_create(a) -> None:
    exp_id, runs = _create(a.config, a.code)
    _json({"experiment_id": exp_id, "runs": len(runs)})


def _run_all(exp_id: str) -> dict:
    from dyad.db.base import session_scope
    from dyad.db.models import Run
    from dyad.jobs import RESUMABLE
    from dyad.simulation.runner import SimulationRunner

    with session_scope() as s:
        ids = [r.id for r in s.scalars(select(Run).where(Run.experiment_id == exp_id, Run.status.in_(RESUMABLE))
                                       .order_by(Run.created_at))]
    results = {}
    t0 = time.time()
    for i, rid in enumerate(ids, 1):
        st = SimulationRunner(rid).run()
        results[rid] = st
        print(f"[{i}/{len(ids)}] run {rid[:8]} → {st} ({time.time() - t0:.1f}s elapsed)", flush=True)
        if st in ("paused_budget", "paused_error"):
            print(f"batch paused at run {rid} ({st})", flush=True)
            break
    return results


def cmd_run(a) -> None:
    _json(_run_all(a.experiment_id))


def cmd_simulate_mock(a) -> None:
    from dyad.exports import export_experiment
    from dyad.report import generate_report
    from dyad.stats.analysis import run_analysis

    exp_id, runs = _create(a.config, a.code)
    print(f"experiment {exp_id}: {len(runs)} runs")
    _run_all(exp_id)
    res = run_analysis(exp_id)
    print(f"analysis tier: {res.get('tier')}  warnings: {res.get('warnings')}")
    generate_report(exp_id)
    exp = export_experiment(exp_id, formats=("csv", "jsonl", "parquet"))
    _json({"experiment_id": exp_id, "export": exp.get("bundle")})


def cmd_resume(a) -> None:
    from dyad.simulation.runner import SimulationRunner

    print(SimulationRunner(a.run_id).run())


def cmd_replay(a) -> None:
    from dyad.db.base import session_scope
    from dyad.db.models import Run
    from dyad.simulation.population import create_replay_run
    from dyad.simulation.runner import SimulationRunner

    with session_scope() as s:
        new = create_replay_run(s, s.get(Run, a.run_id))
        nid = new.id
    st = SimulationRunner(nid).run()
    _json({"replay_run_id": nid, "status": st})


def cmd_analyze(a) -> None:
    from dyad.stats.analysis import run_analysis

    res = run_analysis(a.experiment_id)
    _json({k: res[k] for k in ("tier", "n_by_condition", "warnings", "analysis_id") if k in res})


def cmd_report(a) -> None:
    from dyad.report import generate_report

    print(generate_report(a.experiment_id))


def cmd_export(a) -> None:
    from dyad.exports import export_experiment

    _json(export_experiment(a.experiment_id, formats=tuple(a.formats.split(",")),
                            include_llm_payloads=a.include_llm_payloads))


def cmd_verify(a) -> None:
    from dyad.db.base import session_scope
    from dyad.eventlog import verify_chain

    with session_scope() as s:
        _json(verify_chain(s, a.run_id))


def cmd_estimate(a) -> None:
    from dyad.config import load_config
    from dyad.costs import estimate_cost
    from dyad.db.base import create_all

    create_all()
    _json(estimate_cost(load_config(a.config)))


def cmd_validate(a) -> None:
    from dyad.db.base import create_all
    from dyad.validation import validate_pipeline

    create_all()
    res = validate_pipeline(blocks=a.blocks, days=a.days)
    _json({k: res[k] for k in ("positive_control_recovered", "negative_control_false_positives")})
    for arm in ("positive", "negative"):
        for c in res[arm]["checks"]:
            print(f"  {arm:8s} {c.get('metric')}: {c.get('contrast')} est={c.get('estimate')} ci={c.get('ci95')}")


def cmd_benchmark(a) -> None:
    from dyad.benchmark.runner import run_benchmark_from_config
    from dyad.db.base import create_all

    create_all()
    _json(run_benchmark_from_config(a.config))


def cmd_serve(a) -> None:
    import uvicorn

    uvicorn.run("dyad.api.main:app", host=a.host, port=a.port, reload=False)


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    p = argparse.ArgumentParser(prog="dyad", description="Project DYAD research platform")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init-db").set_defaults(f=cmd_init_db)
    c = sub.add_parser("create", help="create experiment + population from YAML")
    c.add_argument("--config", required=True)
    c.add_argument("--code")
    c.set_defaults(f=cmd_create)
    r = sub.add_parser("run", help="run all pending runs of an experiment (foreground)")
    r.add_argument("experiment_id")
    r.set_defaults(f=cmd_run)
    sm = sub.add_parser("simulate-mock", help="create, run, analyze, report and export a mock experiment")
    sm.add_argument("--config", default="../experiments/pilot_config.yaml")
    sm.add_argument("--code")
    sm.set_defaults(f=cmd_simulate_mock)
    for name, fn in (("resume", cmd_resume), ("replay", cmd_replay), ("verify", cmd_verify)):
        x = sub.add_parser(name)
        x.add_argument("run_id")
        x.set_defaults(f=fn)
    for name, fn in (("analyze", cmd_analyze), ("report", cmd_report)):
        x = sub.add_parser(name)
        x.add_argument("experiment_id")
        x.set_defaults(f=fn)
    e = sub.add_parser("export")
    e.add_argument("experiment_id")
    e.add_argument("--formats", default="csv,jsonl,parquet")
    e.add_argument("--include-llm-payloads", action="store_true")
    e.set_defaults(f=cmd_export)
    es = sub.add_parser("estimate-cost")
    es.add_argument("--config", required=True)
    es.set_defaults(f=cmd_estimate)
    v = sub.add_parser("validate-pipeline", help="positive/negative control runs with synthetic agents")
    v.add_argument("--blocks", type=int, default=6)
    v.add_argument("--days", type=int, default=14)
    v.set_defaults(f=cmd_validate)
    b = sub.add_parser("benchmark")
    b.add_argument("--config", default="../experiments/benchmark_config.yaml")
    b.set_defaults(f=cmd_benchmark)
    sv = sub.add_parser("serve")
    sv.add_argument("--host", default="127.0.0.1")
    sv.add_argument("--port", type=int, default=8000)
    sv.set_defaults(f=cmd_serve)
    args = p.parse_args(argv)
    args.f(args)


if __name__ == "__main__":
    main(sys.argv[1:])
