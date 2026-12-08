"""Exercise one complete matched block orientation per variant with synthetic providers."""

import os
import sqlite3
import tempfile
from pathlib import Path

from study2 import ARMS, OUT, config
import study2_results as report
from dyad.db.base import create_all, init_engine, session_scope
from dyad.settings import get_settings
from dyad.simulation.population import create_experiment, generate_population
from dyad.simulation.runner import SimulationRunner


def main():
    checks = {}
    with tempfile.TemporaryDirectory() as folder:
        report.DATA = Path(folder)
        for arm in ARMS:
            cfg = config(arm)
            cfg.experiment.mode = "mock"
            cfg.llm.provider = cfg.observer_llm.provider = "mock"
            cfg.conditions = ["anxious_avoidant"]
            cfg.assignment.blocks = 1
            dbpath = Path(folder) / f"{arm}.sqlite3"
            os.environ.update(
                DYAD_DATA_DIR=folder, DYAD_DATABASE_URL=f"sqlite:///{dbpath}"
            )
            get_settings.cache_clear()
            init_engine()
            create_all()
            with session_scope() as s:
                rid = generate_population(s, create_experiment(s, cfg))[0].id
            assert SimulationRunner(rid).run() == "completed"
            with sqlite3.connect(dbpath) as db:
                row = report.outcome(db, rid, False)
                assert len(row["history"]) == 24
                assert (
                    db.execute("select count(*) from instrument_responses").fetchone()[
                        0
                    ]
                    == 48
                )
                assert not db.execute(
                    "select count(*) from llm_calls where provider!='mock' or success=0"
                ).fetchone()[0]
                checks[arm] = dict(
                    days=30,
                    survey_rows=48,
                    paired_events=len(row["history"]),
                    complete_pairs=sum(e["delta"] is not None for e in row["history"]),
                    trip_triggered=bool(row["trip"]),
                    completed=True,
                )
    report.save(
        OUT / "mock_checks.json",
        dict(
            purpose="Software checks only. Mock providers cannot estimate live model or effort effects.",
            checks=checks,
        ),
    )


if __name__ == "__main__":
    main()
