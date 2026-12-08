"""Run from the repository root with backend/.venv/bin/python scripts/study2.py run."""

import argparse
import asyncio
import fcntl
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from sqlalchemy import select
from dyad.config import load_config
from dyad.db.base import create_all, session_scope
from dyad.db.models import Experiment, Run
from dyad.protocol import get_protocol, lock_protocol, verify_lock
from dyad.simulation.population import create_experiment, generate_population
from dyad.simulation.runner import SimulationRunner

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/study2"
OUT = ROOT / "outputs/study2"
ARMS = ("prompt", "both", "engine", "high", "sol", "singles")


def config(arm):
    c = load_config(ROOT / "experiments/study2.yaml")
    c.experiment.name += " " + arm
    if arm in ("engine", "both"):
        c.attachment.channel = arm
    elif arm == "high":
        c.conditions = ["anxious_avoidant"]
        c.llm.effort = "high"
    elif arm in ("sol", "singles"):
        c.conditions = ["anxious_avoidant", "secure_secure"]
        if arm == "sol":
            c.llm.model = "gpt-5.6-sol"
        else:
            c.agents.forum_framing = (
                "You met through a singles forum for sharing hobbies where romantic interest "
                "is welcome. Contact is entirely optional."
            )
    return c


def prepare(arm):
    from dyad.settings import get_settings
    from dyad.db.base import init_engine

    folder = DATA / arm
    folder.mkdir(parents=True, exist_ok=True)
    os.environ.update(
        DYAD_DATA_DIR=str(folder), DYAD_DATABASE_URL=f"sqlite:///{folder}/study.sqlite3"
    )
    get_settings.cache_clear()
    init_engine()
    create_all()
    c = config(arm)
    with session_scope() as s:
        exp = s.scalar(select(Experiment))
        if exp is None:
            exp = create_experiment(s, c, "STUDY2-" + arm.upper())
            runs = generate_population(s, exp)
            p = get_protocol(s, exp.id)
            p.content = dict(
                research_question=c.experiment.description,
                hypotheses=[
                    "Estimate changes in follow-up and romance across matched settings."
                ],
                primary_outcomes=[
                    "Follow-up per eligible unanswered decision",
                    "Blinded romance category",
                ],
                exclusion_criteria=[
                    "Use completed runs. Report unavailable outcomes separately."
                ],
                sample_size=f"{len(runs)} runs across 15 blocks",
                statistical_analysis_plan="Compare each variant to prompt within common conditions and orientations. "
                "Average paired differences within persona blocks. Report exposure counts and missing pairs. "
                "Separate trip eligibility, censoring and survey context effects. Exploratory comparisons.",
                randomization_plan="Same seeded personas, events and role reversals. Trip timing depends on interaction.",
            )
            lock_protocol(s, exp.id)
        check = verify_lock(s, exp.id)
        if (
            exp.config_hash != c.config_hash()
            or not check["valid"]
            or any(
                check[k] for k in ("config_changed", "prompts_changed", "code_changed")
            )
        ):
            raise RuntimeError(
                "Study drift detected. Inspect the locked protocol before continuing."
            )
        print(arm, check["lock_hash"], flush=True)


def collect(arm):
    from dyad.db.models import Dyad
    from run_full_study import quota_reset

    with (DATA / arm / "worker.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        while True:
            with session_scope() as s:
                row = s.execute(
                    select(Run.id, Dyad.code)
                    .join(Dyad, Run.dyad_id == Dyad.id)
                    .where(Run.status != "completed")
                    .order_by(Dyad.block_index, Dyad.condition_code, Dyad.orientation)
                ).first()
            if row is None:
                return
            rid, code = row
            print(arm, code, rid, flush=True)
            status = SimulationRunner(rid).run()
            if status == "completed":
                subprocess.run(
                    [sys.executable, str(ROOT / "scripts/study2_results.py"), arm],
                    check=True,
                )
                continue
            with session_scope() as s:
                error = s.get(Run, rid).error or ""
            print(status, error[:500], flush=True)
            if status == "paused_error" and any(
                x in error.lower()
                for x in (
                    "usage limit",
                    "quota exceeded",
                    "out of credits",
                    "usage_limit",
                )
            ):
                reset = asyncio.run(quota_reset())
                time.sleep(max(300, reset - time.time() + 60))
                continue
            raise RuntimeError(f"{arm} stopped at {code}: {status}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["prepare", "run", "worker"])
    parser.add_argument("arms", nargs="*")
    args = parser.parse_args()
    arms = args.arms or ARMS
    if not set(arms) <= set(ARMS):
        parser.error("Unknown arm")
    if args.action == "worker":
        (arm,) = arms
        prepare(arm)
        collect(arm)
        return
    for arm in arms:
        prepare(arm)
    if args.action == "run":

        def worker(arm):
            with (DATA / arm / "progress.log").open("a") as log:
                return subprocess.call(
                    [sys.executable, "-u", __file__, "worker", arm],
                    stdout=log,
                    stderr=subprocess.STDOUT,
                )

        with ThreadPoolExecutor(max_workers=len(arms)) as pool:
            codes = list(pool.map(worker, arms))
        if any(codes):
            raise SystemExit(
                "Inspect the individual progress logs for interrupted runs."
            )


if __name__ == "__main__":
    main()
