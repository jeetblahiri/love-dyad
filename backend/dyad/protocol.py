"""Pre-registration workspace: protocol content, locking and deviation log."""
from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from dyad.db.base import utcnow
from dyad.db.models import Experiment, Protocol
from dyad.rng import stable_hash
from dyad.simulation import prompts
from dyad.versions import all_versions, code_hash

REQUIRED_FIELDS = ("research_question", "hypotheses", "primary_outcomes", "exclusion_criteria", "sample_size",
                   "statistical_analysis_plan", "randomization_plan")


def get_protocol(s: Session, experiment_id: str) -> Protocol:
    p = s.scalar(select(Protocol).where(Protocol.experiment_id == experiment_id))
    if p is None:
        raise ValueError("protocol not found")
    return p


def update_protocol(s: Session, experiment_id: str, content: dict[str, Any]) -> Protocol:
    p = get_protocol(s, experiment_id)
    if p.locked:
        raise PermissionError("protocol is locked; record a deviation instead")
    p.content = content
    return p


def lock_protocol(s: Session, experiment_id: str) -> Protocol:
    p = get_protocol(s, experiment_id)
    if p.locked:
        return p
    missing = [f for f in REQUIRED_FIELDS if not p.content.get(f)]
    if missing:
        raise ValueError(f"protocol incomplete, missing: {missing}")
    exp = s.get(Experiment, experiment_id)
    snapshot = {"protocol": p.content, "config": exp.config, "config_hash": exp.config_hash,
                "prompt_template_hash": prompts.template_hash(), "prompt_versions": prompts.PROMPT_VERSIONS,
                "component_versions": all_versions(), "code_hash": code_hash(),
                "model": f"{exp.config['llm']['provider']}/{exp.config['llm']['model']}", "locked_at": utcnow().isoformat()}
    p.lock_snapshot = snapshot
    p.lock_hash = stable_hash(snapshot)
    p.locked = True
    p.locked_at = utcnow()
    return p


def add_deviation(s: Session, experiment_id: str, description: str, author: str = "researcher") -> Protocol:
    p = get_protocol(s, experiment_id)
    p.deviations = [*p.deviations, {"at": utcnow().isoformat(), "author": author, "description": description}]
    return p


def verify_lock(s: Session, experiment_id: str) -> dict[str, Any]:
    p = get_protocol(s, experiment_id)
    if not p.locked:
        return {"locked": False}
    exp = s.get(Experiment, experiment_id)
    drift = {
        "config_changed": exp.config_hash != p.lock_snapshot["config_hash"],
        "prompts_changed": prompts.template_hash() != p.lock_snapshot["prompt_template_hash"],
        "code_changed": code_hash() != p.lock_snapshot["code_hash"],
    }
    return {"locked": True, "lock_hash": p.lock_hash, "valid": stable_hash(p.lock_snapshot) == p.lock_hash, **drift}
