"""Checkpoint restore and run restart.

Restoring a checkpoint discards the simulated future after it. Discarded rows are first archived
to data/archive/<run>_<timestamp>.json (complete audit trail); the restore itself is logged as an
event in the chain. LLM call records are never deleted (money spent): re-execution reuses cached
responses for identical requests, so a restore replays the same future unless the run is re-sampled
as a new twin.
"""
from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from sqlalchemy import and_, delete, or_, select

from dyad.db.base import session_scope
from dyad.db.models import (Activity, AgentStateSnapshot, Checkpoint, Conflict, Conversation, DailyMetric, DecisionLog,
                            Event, InstrumentResponse, Memory, MemoryRetrieval, Message, Milestone, ObserverEvaluation,
                            RelationshipState, Run, RunMetric, StateUpdate)
from dyad.eventlog import EventLogger
from dyad.settings import get_settings

DAYWIN = [(Message, "sim_day", "sim_window"), (Conversation, "sim_day", "sim_window"),
          (MemoryRetrieval, "sim_day", "sim_window"), (AgentStateSnapshot, "sim_day", "sim_window"),
          (StateUpdate, "sim_day", "sim_window"), (RelationshipState, "sim_day", "sim_window"),
          (DecisionLog, "sim_day", "sim_window"), (Activity, "proposed_day", "proposed_window"),
          (Conflict, "opened_day", "opened_window")]
DAY_ONLY = [(Memory, "sim_day"), (ObserverEvaluation, "sim_day"), (InstrumentResponse, "sim_day")]


def _after(model, dcol: str, wcol: str | None, day: int, w: int):
    dc = getattr(model, dcol)
    if wcol is None:
        return dc >= day if w == 0 else dc > day
    wc = getattr(model, wcol)
    return or_(dc > day, and_(dc == day, wc >= w))


def restore_checkpoint(run_id: str, checkpoint_id: str) -> dict[str, Any]:
    with session_scope() as s:
        run = s.get(Run, run_id)
        cp = s.get(Checkpoint, checkpoint_id)
        if run is None or cp is None or cp.run_id != run_id:
            raise ValueError("run or checkpoint not found")
        if run.status in ("running", "queued"):
            raise RuntimeError("pause the run before restoring a checkpoint")
        day, w = cp.sim_day, cp.sim_window
        archive: dict[str, list] = {}

        def grab(model, cond):
            rows = list(s.scalars(select(model).where(model.run_id == run_id, cond)))
            archive[model.__tablename__] = [{c.name: (getattr(r, c.name).isoformat() if isinstance(getattr(r, c.name), datetime)
                                                      else getattr(r, c.name)) for c in model.__table__.columns} for r in rows]
            s.execute(delete(model).where(model.run_id == run_id, cond))

        grab(Event, Event.seq > cp.last_event_seq)
        for model, dcol, wcol in DAYWIN:
            grab(model, _after(model, dcol, wcol, day, w))
        for model, dcol in DAY_ONLY:
            grab(model, _after(model, dcol, None, day, w))
        grab(Milestone, Milestone.sim_day >= 0)
        grab(RunMetric, RunMetric.id.is_not(None))
        grab(DailyMetric, DailyMetric.id.is_not(None))
        later = list(s.scalars(select(Checkpoint).where(Checkpoint.run_id == run_id, Checkpoint.created_at > cp.created_at)))
        for c in later:
            s.delete(c)
        path = get_settings().data_dir / "archive" / f"{run_id}_{datetime.utcnow().strftime('%Y%m%dT%H%M%S')}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"run_id": run_id, "restored_to": {"day": day, "window": w, "checkpoint_id": cp.id},
                                    "discarded": archive}, default=str))
        logger = EventLogger(s, run_id, run.dyad_id, seq=cp.last_event_seq, last_hash=cp.last_hash)
        logger.log("checkpoint_restored", day=day, window=w, timestamp=f"day{day}-w{w}",
                   payload={"checkpoint_id": cp.id, "archive": str(path),
                            "discarded_counts": {k: len(v) for k, v in archive.items()}})
        # the restore event extends the chain: store a fresh checkpoint pointing after it
        state = dict(cp.state)
        state["seq"], state["last_hash"] = logger.seq, logger.last_hash
        state["finalized"] = False
        s.add(Checkpoint(run_id=run_id, sim_day=day, sim_window=w, last_event_seq=logger.seq, last_hash=logger.last_hash,
                         state=state))
        run.status, run.current_day, run.current_window, run.completed_at = "paused", day, w, None
        return {"restored_to": {"day": day, "window": w}, "archive": str(path),
                "discarded": {k: len(v) for k, v in archive.items()}}


def restart_run(run_id: str) -> dict[str, Any]:
    """Discard everything (archived) and start the run from day 0."""
    with session_scope() as s:
        run = s.get(Run, run_id)
        if run.status in ("running", "queued"):
            raise RuntimeError("pause the run before restarting")
        first = s.scalars(select(Checkpoint).where(Checkpoint.run_id == run_id).order_by(Checkpoint.created_at)).first()
    if first is None:
        return {"restarted": True, "note": "no checkpoints yet"}
    res = restore_checkpoint(run_id, first.id)
    return {"restarted": True, **res}
