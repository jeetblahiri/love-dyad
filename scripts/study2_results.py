"""Refresh completed outcomes and matched contrasts. Workers also request blinded reviews."""

from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
import sqlite3
import statistics
import sys
from collections import defaultdict
from scipy.stats import t
from study2 import ARMS, DATA, OUT
from calibrate_romance import review_settings, CodexProvider, LLMRequest


def save(path, data):
    tmp = path.with_suffix(f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")
    tmp.replace(path)


def reviews(db, rid, request):
    path = DATA / "ratings"
    path.mkdir(exist_ok=True)
    rows = list(
        db.execute(
            """select e.sim_day,e.sim_window,a.role,json_extract(e.payload,'$.text')
        from events e join agents a on e.agent_id=a.id where e.run_id=? and e.event_type='message'
        order by e.seq""",
            (rid,),
        )
    )
    if not rows:
        return ["no_contact"] * 2
    rubric, settings, fields, obj = review_settings()
    result = []
    for i in (1, 2):
        dest = path / f"{rid}-{i}.json"
        labels = dict(A="P1", B="P2") if i == 1 else dict(A="P2", B="P1")
        timeline = [
            dict(day=d, window=w, speaker=labels[a], text=v) for d, w, a, v in rows
        ]
        system = (
            rubric.replace("60", "30")
            + "\nReturn the JSON fields for this single timeline. Include ending evidence."
        )
        user = json.dumps(timeline)
        digest = hashlib.sha256((system + user).encode()).hexdigest()
        if request and not dest.exists():
            res = CodexProvider().generate(
                LLMRequest("review", system, user, digest, "rubric-v1-30"),
                obj(fields),
                settings,
            )
            save(
                dest,
                dict(
                    digest=digest,
                    labels=labels,
                    requested=settings.model,
                    effort=settings.effort,
                    served=res.model_served,
                    usage=res.raw["usage"],
                    rating=json.loads(res.text),
                ),
            )
        if not dest.exists():
            result.append(None)
            continue
        record = json.loads(dest.read_text())
        if record["digest"] != digest:
            raise ValueError("Timeline changed after review")
        category = record["rating"]["category"]
        if category.startswith("one_"):
            category = "one_" + next(k for k, v in labels.items() if v == category[4:])
        result.append(category)
    return result


def outcome(db, rid, request):
    metrics = dict(
        db.execute(
            "select metric,value from run_metrics where run_id=? and agent_id is null",
            (rid,),
        )
    )
    values = {
        k: metrics.get(k)
        for k in (
            "messages",
            "conflict_count",
            "repair_rate",
            "initiation_asymmetry",
            "activities_completed",
            "sr_closeness_divergence_final",
        )
    }
    events = [
        (d, k, json.loads(v))
        for d, k, v in db.execute(
            """select sim_day,event_type,payload from events
        where run_id=? and event_type in ('trip_triggered','instrument_history_delta','activity_missed')""",
            (rid,),
        )
    ]
    trip = next((v for _, k, v in events if k == "trip_triggered"), None)
    values["trip_triggered"] = int(trip is not None)
    values["missed_activities"] = sum(k == "activity_missed" for _, k, _ in events)
    latency = metrics.get("reunion_latency_windows")
    observed = metrics.get("reunion_initiated_by_target") is not None
    values["observed_reunion_windows"] = latency if observed else None
    counts = {}
    for aid, style, role in db.execute(
        "select id,attachment_style,role from agents where dyad_id=(select dyad_id from runs where id=?)",
        (rid,),
    ):
        choices = [
            a
            for a, f in db.execute(
                "select selected_action,feasibility from decision_logs where run_id=? and agent_id=? and trigger='free_time'",
                (rid, aid),
            )
            if json.loads(f)["own_message_unanswered"]
            and "initiate_conversation" in json.loads(f)["menu"]
            and a != "missing"
        ]
        hits = sum(a in ("initiate_conversation", "invite_activity") for a in choices)
        counts[role] = dict(style=style, followups=hits, eligible=len(choices))
        values[f"{role}_{style}_followup_pp"] = (
            100 * hits / len(choices) if choices else None
        )
    deltas = [
        dict(day=d, role=a, **json.loads(v))
        for d, a, v in db.execute(
            """select e.sim_day,a.role,e.payload
        from events e join agents a on a.id=e.agent_id where e.run_id=? and e.event_type='instrument_history_delta'
        order by e.seq""",
            (rid,),
        )
    ]
    for row in deltas:
        if row["occasion"] == "final":
            for dim, v in (row["delta"] or {}).items():
                values[
                    f"{row['role']}_{counts[row['role']]['style']}_history_{dim}"
                ] = v
    ratings = reviews(db, rid, request)
    for i, r in enumerate(ratings, 1):
        values[f"mutual_{i}"] = int(r == "mutual") if r else None
        values[f"one_sided_{i}"] = int(r.startswith("one_")) if r else None
    return dict(
        values=values,
        exposure=counts,
        trip=trip,
        followup_windows=latency,
        censored=None if latency is None else not observed,
        ratings=ratings,
        history=deltas,
    )


def contrasts(arms):
    out = []
    ref = arms["prompt"]["completed"]
    for arm, report in arms.items():
        if arm == "prompt":
            continue
        groups = defaultdict(lambda: defaultdict(list))
        for code, row in report["completed"].items():
            if code not in ref:
                continue
            for k, v in row["values"].items():
                base = ref[code]["values"].get(k)
                if v is None or base is None:
                    continue
                # Align the actor by style across role reversals, averaging same-style partners first.
                key = k[2:] if k.startswith(("A_", "B_")) else k
                groups[row["condition"], key][row["block"]].append(v - base)
        for (cond, key), blocks in sorted(groups.items()):
            x = [statistics.mean(v) for v in blocks.values()]
            n = len(x)
            mean = statistics.mean(x)
            h = (
                float(t.ppf(0.975, n - 1) * statistics.stdev(x) / n**0.5)
                if n > 1
                else None
            )
            out.append(
                dict(
                    variant=arm,
                    condition=cond,
                    outcome=key,
                    blocks=n,
                    variant_minus_prompt=mean,
                    ci95=[mean - h, mean + h] if n > 1 else None,
                    block_differences=dict(blocks),
                )
            )
    return out


def database(arm):
    return sqlite3.connect(
        (DATA / arm / "study.sqlite3").as_uri() + "?mode=ro", uri=True
    )


def refresh(request_arm=None):
    if request_arm:
        with database(request_arm) as db:
            for (rid,) in db.execute("select id from runs where status='completed'"):
                try:
                    reviews(db, rid, True)
                except Exception as exc:
                    print(
                        "Review pending",
                        rid,
                        type(exc).__name__,
                        str(exc)[:200],
                        flush=True,
                    )
    with (DATA / "report.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        arms = {}
        reference = {}
        for arm in ARMS:
            with database(arm) as db:
                db.execute("begin")
                matched = {
                    row[0]: row[1:]
                    for row in db.execute("""
                    select d.code||a.role,r.seed,d.probe_target_role,a.biography,a.personality,
                           a.attachment_params,a.attachment_prompt_variant,a.goals,a.routine
                    from dyads d join agents a on a.dyad_id=d.id join runs r on r.dyad_id=d.id""")
                }
                if arm == "prompt":
                    reference = matched
                if not matched or any(
                    reference.get(k) != v for k, v in matched.items()
                ):
                    raise ValueError(f"Unmatched assignments in {arm}")
                status = dict(
                    db.execute("select status,count(*) from runs group by status")
                )
                done = {}
                for (
                    rid,
                    code,
                    b,
                    c,
                ) in db.execute("""select r.id,d.code,d.block_index,d.condition_code from runs r
                        join dyads d on d.id=r.dyad_id where r.status='completed' order by d.code"""):
                    done[code] = dict(
                        block=b + 1, condition=c, **outcome(db, rid, False)
                    )
                active = list(
                    db.execute(
                        "select current_day,current_window from runs where status='running'"
                    )
                )
                calls = list(
                    db.execute("""select model_requested,model_served,success,count(*) from llm_calls
                                          group by model_requested,model_served,success""")
                )
                arms[arm] = dict(
                    protocol=db.execute("select lock_hash from protocols").fetchone()[
                        0
                    ],
                    matched_assignments=len(matched) // 2,
                    cli_event_types=[
                        json.loads(v)
                        for (v,) in db.execute(
                            "select distinct json_extract(response,'$.event_types') from llm_calls where success=1 limit 10"
                        )
                        if v
                    ],
                    committed_survey_rows=db.execute(
                        "select count(*) from instrument_responses"
                    ).fetchone()[0],
                    status=status,
                    active_day_window=active,
                    committed_calls_by_requested_served_success=calls,
                    completed=done,
                )
        save(
            OUT / "results.json",
            dict(
                updated_utc=datetime.now(timezone.utc).isoformat(),
                arms=arms,
                contrasts=contrasts(arms),
            ),
        )
        from study2_eta import forecast

        save(OUT / "eta.json", forecast())
        print({k: v["status"] for k, v in arms.items()})


if __name__ == "__main__":
    refresh(sys.argv[1] if len(sys.argv) > 1 else None)
