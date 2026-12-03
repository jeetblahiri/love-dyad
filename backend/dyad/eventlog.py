"""Append-only, hash-chained event log.

integrity_hash = sha256(prev_hash || canonical_json(event core fields)). Any later
modification of a stored event breaks the chain and is detected by `verify_chain`.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from dyad.db.base import new_id
from dyad.db.models import Event

GENESIS = "0" * 64
VISIBILITIES = ("public", "agent_private", "observer_only", "research_only")
SOURCES = ("engine", "agent", "llm", "observer", "human")


def _canonical(core: dict[str, Any]) -> str:
    return json.dumps(core, sort_keys=True, separators=(",", ":"), default=str)


def compute_hash(prev_hash: str, core: dict[str, Any]) -> str:
    return hashlib.sha256((prev_hash + _canonical(core)).encode()).hexdigest()


def _core(e: Event) -> dict[str, Any]:
    return {
        "event_id": e.id, "run_id": e.run_id, "dyad_id": e.dyad_id, "agent_id": e.agent_id,
        "event_type": e.event_type, "sim_day": e.sim_day, "sim_window": e.sim_window,
        "sim_timestamp": e.sim_timestamp, "seq": e.seq, "payload": e.payload, "source": e.source,
        "source_version": e.source_version, "related_event_ids": e.related_event_ids,
        "visibility": e.visibility,
    }


@dataclass
class EventLogger:
    session: Session
    run_id: str
    dyad_id: str
    seq: int = 0
    last_hash: str = GENESIS
    enabled: bool = True

    def log(
        self,
        event_type: str,
        *,
        day: int,
        window: int,
        timestamp: str,
        payload: dict[str, Any] | None = None,
        agent_id: str | None = None,
        source: str = "engine",
        source_version: str = "1.0.0",
        related: list[str] | None = None,
        visibility: str = "research_only",
        deterministic_id: str | None = None,
    ) -> Event:
        if visibility not in VISIBILITIES:
            raise ValueError(f"invalid visibility {visibility}")
        if source not in SOURCES:
            raise ValueError(f"invalid source {source}")
        self.seq += 1
        e = Event(
            id=deterministic_id or new_id(), run_id=self.run_id, dyad_id=self.dyad_id, agent_id=agent_id,
            event_type=event_type, sim_day=day, sim_window=window, sim_timestamp=timestamp, seq=self.seq,
            payload=payload or {}, source=source, source_version=source_version,
            related_event_ids=list(related or []), visibility=visibility, prev_hash=self.last_hash,
            integrity_hash="",
        )
        e.integrity_hash = compute_hash(self.last_hash, _core(e))
        self.last_hash = e.integrity_hash
        self.session.add(e)
        return e


def verify_chain(session: Session, run_id: str) -> dict[str, Any]:
    prev = GENESIS
    n = 0
    for e in session.scalars(select(Event).where(Event.run_id == run_id).order_by(Event.seq)):
        n += 1
        if e.prev_hash != prev:
            return {"valid": False, "events_checked": n, "broken_at_seq": e.seq, "reason": "prev_hash mismatch"}
        if compute_hash(prev, _core(e)) != e.integrity_hash:
            return {"valid": False, "events_checked": n, "broken_at_seq": e.seq, "reason": "content hash mismatch"}
        prev = e.integrity_hash
    return {"valid": True, "events_checked": n, "head_hash": prev}
