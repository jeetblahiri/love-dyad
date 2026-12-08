"""Estimate wall time from checkpoint progress and measured CLI time, with parallel arms."""

import json
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/study2"


def estimate(db):
    rows = db.execute("""
        select r.id,r.status,r.current_day,r.current_window,r.duration_days,
               coalesce(sum(case when l.success then l.latency_ms else 0 end),0)/60000.
        from runs r left join llm_calls l on l.run_id=r.id group by r.id
    """).fetchall()
    progress = minutes = review_minutes = 0.0
    done = 0
    for rid, status, day, window, days, elapsed in rows:
        finished = status == "completed"
        done += int(finished)
        # Reserve one simulated day of effort for baseline and one for final surveys.
        progress += 1 if finished else min(days + 1, day + window / 4) / (days + 2)
        minutes += elapsed
        if not finished:
            review_minutes += 4
        elif db.execute(
            "select 1 from messages where run_id=? limit 1", (rid,)
        ).fetchone():
            review_minutes += 2 * sum(
                not (DATA / "ratings" / f"{rid}-{i}.json").exists() for i in (1, 2)
            )
    if not progress:
        raise ValueError("Need at least one checkpoint per arm")
    pace = minutes / progress
    remaining = (pace * (len(rows) - progress) + review_minutes) / 60
    return dict(
        planned=len(rows),
        completed=done,
        equivalent_runs=round(progress, 2),
        minutes_per_simulation=round(pace, 1),
        remaining_active_hours=round(remaining, 1),
    )


def forecast():
    from study2 import ARMS

    now = datetime.now(ZoneInfo("Asia/Kolkata"))
    arms = {}
    for arm in ARMS:
        with sqlite3.connect(
            (DATA / arm / "study.sqlite3").as_uri() + "?mode=ro", uri=True
        ) as db:
            arms[arm] = estimate(db)
    hours = max(row["remaining_active_hours"] for row in arms.values())
    return dict(
        as_of=now.isoformat(timespec="minutes"),
        arms=arms,
        assumptions="One worker per arm in parallel. Successful CLI minutes per checkpoint-equivalent run, plus four minutes of review per unfinished run. No quota, sleep or network delays in active hours. Partial runs approximate survey overhead. Scenarios are illustrative.",
        remaining_active_hours=hours,
        continuous_finish=(now + timedelta(hours=hours)).isoformat(timespec="minutes"),
        calendar_days_by_online_hours_per_day={
            str(h): round(hours / h, 1) for h in (24, 16, 12, 8)
        },
        continuous_hours_if_25_percent_slower=round(hours * 1.25, 1),
    )


if __name__ == "__main__":
    from study2_results import save, OUT

    result = forecast()
    save(OUT / "eta.json", result)
    print(json.dumps(result, indent=2))
