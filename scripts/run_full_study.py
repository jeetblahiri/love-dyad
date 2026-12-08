"""Supervise the local PostgreSQL DYAD main study, including restarts and quota resets."""
from __future__ import annotations

import asyncio
import fcntl
import json
import os
import signal
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
from datetime import UTC, datetime
from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy import func, select

ROOT = Path.cwd()
STATE = ROOT / "data/main_codex"
CODE = "DYAD-CODEX-MAIN-002"
WORKERS = 4


def timestamp():
    return datetime.now(UTC).isoformat(timespec="seconds")


def record(event, **fields):
    row = {"at": timestamp(), "event": event, **fields}
    with (STATE / "progress.jsonl").open("a") as f:
        f.write(json.dumps(row) + "\n")
        f.flush()
        os.fsync(f.fileno())
    print(json.dumps(row), flush=True)


def save(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n")
    tmp.replace(path)


async def quota_reset(*, describe=False):
    """Read the Codex account windows through the CLI. This sends no generation request."""
    from dyad.providers.codex_provider import CodexProvider
    cli = CodexProvider()
    proc = await asyncio.create_subprocess_exec(cli.binary, "app-server", "--listen", "stdio://", env=cli.env,
                                               stdin=-1, stdout=-1, stderr=asyncio.subprocess.DEVNULL)
    def send(body):
        proc.stdin.write((json.dumps(body) + "\n").encode())

    async def response(i):
        while line := await proc.stdout.readline():
            msg = json.loads(line)
            if msg.get("id") == i:
                return msg["result"]
        raise RuntimeError("Codex usage reader disconnected")
    try:
        async with asyncio.timeout(20):
            send({"method": "initialize", "id": 1, "params": {"clientInfo": {"name": "dyad", "version": "1"}}})
            await response(1)
            send({"method": "initialized"})
            send({"method": "account/rateLimits/read", "id": 2, "params": {}})
            account = await response(2)
            limits = account["rateLimits"]
            windows = [limits[k] for k in ("primary", "secondary") if limits.get(k)]
            if not windows or any(w.get("usedPercent") is None for w in windows):
                raise ValueError("Codex returned incomplete quota information")
            if describe:
                return [{k: w.get(k) for k in ("usedPercent", "windowDurationMins", "resetsAt")} for w in windows]
            exhausted = [w for w in windows if w["usedPercent"] >= 100]
            if any(not w.get("resetsAt") for w in exhausted) or (not exhausted and account.get("ordinaryUsageAllowed") is False):
                raise ValueError("Codex did not provide a usable reset time")
            return max((w["resetsAt"] for w in exhausted), default=0)
    finally:
        if proc.returncode is None:
            proc.kill()
        await proc.wait()


def open_study():
    from dyad.config import load_config
    from dyad.db.base import create_all, session_scope
    from dyad.db.models import Experiment
    from dyad.protocol import add_deviation, get_protocol, lock_protocol, verify_lock
    from dyad.simulation.population import create_experiment, generate_population

    cfg = load_config(STATE / "frozen/main_codex.yaml")
    create_all()
    with session_scope() as s:
        exp = s.scalar(select(Experiment).where(Experiment.code == CODE))
        if exp is None:
            exp = create_experiment(s, cfg, CODE)
            runs = generate_population(s, exp)
            assert len(runs) == 150 and {r.duration_days for r in runs} == {60}
            p = get_protocol(s, exp.id)
            p.content = {**p.content, "sample_size": "Fixed template size: 15 matched persona blocks, 150 runs, 60 days each.",
                         "interpretation": "Exploratory. Luna and Sol share a model family. The questionnaires are unvalidated. "
                                           "The one-day pilot cannot estimate between-block variance.",
                         "statistical_analysis_plan": (STATE / "frozen/analysis_plan.md").read_text(),
                         "secondary_outcomes": ["Model fits, trajectories, subgroup and secondary comparisons are exploratory."]}
            lock_protocol(s, exp.id)
            add_deviation(s, exp.id, "Pre-collection commissioning attempt DYAD-CODEX-MAIN-001 was abandoned after the CLI emitted a benign startup diagnostic. "
                          "That experiment and its model calls are excluded from this independent collection.", "DYAD supervisor")
        check = verify_lock(s, exp.id)
        if not check.get("valid") or any(check[k] for k in ("config_changed", "prompts_changed", "code_changed")):
            raise RuntimeError("Study differs from its locked snapshot. Inspect before resuming.")
        return exp.id, check["lock_hash"]


def main():
    from dyad.db.base import session_scope
    from dyad.db.models import LLMCall, Run
    from dyad.simulation.runner import SimulationRunner, RunControl
    from dyad.providers.base import FatalError
    state_file = STATE / "status.json"
    token = dotenv_values(STATE / "database.env")["POSTGRES_PASSWORD"]
    os.environ.update(DYAD_DATABASE_URL=f"postgresql+psycopg://dyad:{token}@127.0.0.1:55436/dyad",
                      DYAD_DATA_DIR=str(STATE), DYAD_EXPORT_DIR=str(ROOT / "exports"))
    lock = (STATE / "worker.lock").open("a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    eid, digest = open_study()
    prior = json.loads(state_file.read_text()) if state_file.exists() else {}
    retry_at = prior.get("retry_at", 0)
    retry_from_account = prior.get("retry_from_account", prior.get("state") == "waiting_for_quota" and
                                  prior.get("backoff_seconds") == 900)
    backoff = prior.get("backoff_seconds", 900)
    if prior.get("state") == "completed":
        return
    with session_scope() as s:
        for r in s.scalars(select(Run).where(Run.experiment_id == eid, Run.status == "running")):
            r.status = "interrupted"
    record("worker_started", experiment_id=eid, protocol_hash=digest, workers=WORKERS, pid=os.getpid())
    stopping = False
    def stop(*_):
        nonlocal stopping
        stopping = True
    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    active = {}
    fatal = None
    quota_check_at = 0
    last_day = {}
    if prior and (STATE / "progress.jsonl").exists():
        with (STATE / "progress.jsonl").open() as history:
            for line in history:
                if line.strip():
                    event = json.loads(line)
                    if event["event"] == "dyad_day_committed":
                        last_day[event["run_id"]] = event["completed_days"]
    usage = {}
    next_usage_at = 0
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        while True:
            with session_scope() as s:
                rows = s.execute(select(Run.id, Run.status, Run.current_day, Run.current_window)
                                 .where(Run.experiment_id == eid).order_by(Run.created_at)).all()
                if time.time() >= next_usage_at:
                    calls, input_tokens, output_tokens, cached = s.execute(select(
                        func.count(), func.sum(LLMCall.input_tokens + LLMCall.cache_read_tokens + LLMCall.cache_write_tokens),
                        func.sum(LLMCall.output_tokens), func.sum(LLMCall.cache_read_tokens)
                    ).where(LLMCall.experiment_id == eid)).one()
                    usage = dict(committed_attempts=calls, input_tokens=int(input_tokens or 0),
                                 output_tokens=int(output_tokens or 0), cached_input_tokens=int(cached or 0))
                    next_usage_at = time.time() + 60
            for r in rows:
                day = max(0, min(60, r.current_day - 1))
                if day > last_day.get(r.id, 0):
                    record("dyad_day_committed", run_id=r.id, completed_days=day)
                last_day[r.id] = day
            if not stopping and not fatal and time.time() >= quota_check_at and (retry_from_account or time.time() >= retry_at):
                try:
                    reset = asyncio.run(quota_reset())
                    if reset > time.time():
                        if retry_at != reset + 60:
                            record("waiting_for_quota", retry_at=reset + 60)
                        retry_at, retry_from_account = reset + 60, True
                    elif reset == 0 and retry_from_account:
                        record("quota_available", previous_retry_at=retry_at)
                        retry_at, retry_from_account, backoff = 0, False, 900
                except Exception as err:
                    record("quota_check_unavailable", detail=type(err).__name__)
                quota_check_at = time.time() + 300
            counts = dict(Counter(r.status for r in rows))
            phase = ("needs_attention" if fatal else "stopping" if stopping else
                     "waiting_for_quota" if retry_at > time.time() else "collecting")
            snapshot = {"updated_at": timestamp(), "experiment_id": eid, "state": phase, "run_counts": counts,
                        "planned_dyad_days": 9000, "completed_dyad_days": sum(max(0, min(60, r.current_day - 1)) for r in rows),
                        "active_runs": [{"run_id": r.id, "day": r.current_day, "window": r.current_window}
                                        for r in rows if r.status == "running"],
                        "retry_at": retry_at, "retry_from_account": retry_from_account,
                        "backoff_seconds": backoff, "detail": fatal, "usage": usage}
            save(state_file, snapshot)
            if phase != "collecting":
                for rid, control in active.values():
                    control.request("pause")
                if not active:
                    if fatal or stopping:
                        record(phase, detail=fatal)
                        return
                    time.sleep(min(20, max(1, retry_at - time.time())))
                    continue
            else:
                working = {rid for rid, _ in active.values()}
                pending = [r for r in rows if r.status in ("created", "paused", "paused_error", "interrupted") and r.id not in working]
                pending.sort(key=lambda r: r.status == "created")
                for r in pending[:WORKERS - len(active)]:
                    ctl = RunControl()
                    def run(rid, control):
                        return SimulationRunner(rid, control=control).run()
                    active[pool.submit(run, r.id, ctl)] = (r.id, ctl)
                    record("run_dispatched", run_id=r.id, day=r.current_day, window=r.current_window)
                if not active:
                    if counts.get("completed") != len(rows):
                        fatal = f"Unfinished runs require inspection: {counts}"
                        continue
                    break
            done, _ = wait(active, timeout=15, return_when=FIRST_COMPLETED)
            for future in done:
                rid, ctl = active.pop(future)
                try:
                    status = future.result()
                except FatalError as err:
                    fatal = str(err)
                    continue
                with session_scope() as s:
                    reason = s.get(Run, rid).error or ""
                record("run_returned", run_id=rid, status=status, detail=reason[:500])
                if status == "completed":
                    backoff = 900
                elif status == "paused_error" and any(term in reason.lower() for term in
                        ("usage limit", "usage_limit", "quota", "out of credits", "rate limit", "too many requests", "429")):
                    if retry_at <= time.time():
                        try:
                            reset = asyncio.run(quota_reset())
                        except Exception as err:
                            record("reset_time_unavailable", detail=type(err).__name__)
                            reset = 0
                        retry_at = reset + 60 if reset > time.time() else time.time() + backoff
                        retry_from_account = reset > time.time()
                        backoff = min(21600, backoff * 2)
                        record("waiting_for_quota", retry_at=retry_at)
                elif status != "paused":
                    fatal = f"{rid}: {status}: {reason[:500]}"
    save(state_file, {**snapshot, "state": "analyzing"})
    from dyad.stats.analysis import run_analysis
    from dyad.report import generate_report
    from dyad.exports import export_experiment
    analysis = run_analysis(eid)
    generate_report(eid, analysis)
    result = export_experiment(eid, formats=("csv", "jsonl"))
    save(state_file, {**snapshot, "updated_at": timestamp(), "state": "completed", "bundle": result["bundle"]})
    record("completed", bundle=result["bundle"])


if __name__ == "__main__":
    main()
