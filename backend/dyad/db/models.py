"""ORM models. The `events` table is the experimental source of truth; all other
simulation tables are derived records that reference events by id."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from dyad.db.base import Base, new_id, utcnow

ID = String(36)


def _id() -> Mapped[str]:
    return mapped_column(ID, primary_key=True, default=new_id)


def _created() -> Mapped[datetime]:
    return mapped_column(DateTime, default=utcnow, nullable=False)


# --------------------------------------------------------------------------------------------
# Experiment design
# --------------------------------------------------------------------------------------------
class Experiment(Base):
    __tablename__ = "experiments"
    id: Mapped[str] = _id()
    code: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(255))
    description: Mapped[str] = mapped_column(Text, default="")
    config: Mapped[dict[str, Any]] = mapped_column(JSON)
    config_hash: Mapped[str] = mapped_column(String(64))
    config_version: Mapped[int] = mapped_column(Integer, default=1)
    mode: Mapped[str] = mapped_column(String(16))
    research_mode: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(32), default="draft")  # draft|population_generated|running|completed
    population_generated: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    dyads: Mapped[list["Dyad"]] = relationship(back_populates="experiment", cascade="all, delete-orphan")


class ConfigVersion(Base):
    __tablename__ = "config_versions"
    id: Mapped[str] = _id()
    experiment_id: Mapped[str] = mapped_column(ForeignKey("experiments.id", ondelete="CASCADE"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    config: Mapped[dict[str, Any]] = mapped_column(JSON)
    config_hash: Mapped[str] = mapped_column(String(64))
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = _created()


class Protocol(Base):
    __tablename__ = "protocols"
    id: Mapped[str] = _id()
    experiment_id: Mapped[str] = mapped_column(ForeignKey("experiments.id", ondelete="CASCADE"), unique=True)
    content: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    locked: Mapped[bool] = mapped_column(Boolean, default=False)
    locked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    lock_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    lock_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    deviations: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class Dyad(Base):
    __tablename__ = "dyads"
    id: Mapped[str] = _id()
    experiment_id: Mapped[str] = mapped_column(ForeignKey("experiments.id", ondelete="CASCADE"), index=True)
    code: Mapped[str] = mapped_column(String(64))
    condition_code: Mapped[str] = mapped_column(String(32), index=True)
    agent_a_style: Mapped[str] = mapped_column(String(16))
    agent_b_style: Mapped[str] = mapped_column(String(16))
    orientation: Mapped[str] = mapped_column(String(8))  # same | AB | BA
    distinguishable: Mapped[bool] = mapped_column(Boolean)
    block_index: Mapped[int] = mapped_column(Integer)
    replicate_index: Mapped[int] = mapped_column(Integer)
    seed: Mapped[int] = mapped_column(Integer)
    persona_pair_id: Mapped[str] = mapped_column(String(64))
    gender_composition: Mapped[str] = mapped_column(String(16))
    probe_target_role: Mapped[str | None] = mapped_column(String(1), nullable=True)
    created_at: Mapped[datetime] = _created()

    experiment: Mapped[Experiment] = relationship(back_populates="dyads")
    agents: Mapped[list["Agent"]] = relationship(back_populates="dyad", cascade="all, delete-orphan",
                                                 order_by="Agent.role")
    runs: Mapped[list["Run"]] = relationship(back_populates="dyad", cascade="all, delete-orphan")


class Agent(Base):
    __tablename__ = "agents"
    id: Mapped[str] = _id()
    dyad_id: Mapped[str] = mapped_column(ForeignKey("dyads.id", ondelete="CASCADE"), index=True)
    experiment_id: Mapped[str] = mapped_column(ForeignKey("experiments.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(1))
    persona_id: Mapped[str] = mapped_column(String(64), index=True)
    name: Mapped[str] = mapped_column(String(128))
    age: Mapped[int] = mapped_column(Integer)
    gender: Mapped[str] = mapped_column(String(32))
    attachment_style: Mapped[str] = mapped_column(String(16))
    attachment_latent: Mapped[dict[str, float]] = mapped_column(JSON)
    attachment_params: Mapped[dict[str, float]] = mapped_column(JSON)
    attachment_prompt_variant: Mapped[int] = mapped_column(Integer, default=0)
    personality: Mapped[dict[str, float]] = mapped_column(JSON)
    biography: Mapped[dict[str, Any]] = mapped_column(JSON)
    routine: Mapped[dict[str, Any]] = mapped_column(JSON)
    goals: Mapped[dict[str, Any]] = mapped_column(JSON)
    provenance: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = _created()

    dyad: Mapped[Dyad] = relationship(back_populates="agents")


class Run(Base):
    __tablename__ = "runs"
    id: Mapped[str] = _id()
    dyad_id: Mapped[str] = mapped_column(ForeignKey("dyads.id", ondelete="CASCADE"), index=True)
    experiment_id: Mapped[str] = mapped_column(ForeignKey("experiments.id", ondelete="CASCADE"), index=True)
    twin_index: Mapped[int] = mapped_column(Integer, default=0)
    mode: Mapped[str] = mapped_column(String(16))
    data_provenance: Mapped[str] = mapped_column(String(32))  # synthetic_mock | llm | replay
    seed: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(32), default="created", index=True)
    manifest: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    duration_days: Mapped[int] = mapped_column(Integer)
    current_day: Mapped[int] = mapped_column(Integer, default=0)
    current_window: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    budget_override_usd: Mapped[float | None] = mapped_column(Float, nullable=True)
    model_provider: Mapped[str] = mapped_column(String(32))
    model_id: Mapped[str] = mapped_column(String(128))
    replay_of_run_id: Mapped[str | None] = mapped_column(ID, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    dyad: Mapped[Dyad] = relationship(back_populates="runs")


# --------------------------------------------------------------------------------------------
# Event log (source of truth)
# --------------------------------------------------------------------------------------------
class Event(Base):
    __tablename__ = "events"
    id: Mapped[str] = _id()
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), index=True)
    dyad_id: Mapped[str] = mapped_column(ID, index=True)
    agent_id: Mapped[str | None] = mapped_column(ID, nullable=True, index=True)
    event_type: Mapped[str] = mapped_column(String(64), index=True)
    sim_day: Mapped[int] = mapped_column(Integer)
    sim_window: Mapped[int] = mapped_column(Integer)
    sim_timestamp: Mapped[str] = mapped_column(String(32))
    wall_timestamp: Mapped[datetime] = _created()
    seq: Mapped[int] = mapped_column(Integer)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    source: Mapped[str] = mapped_column(String(16))  # engine|agent|llm|observer|human
    source_version: Mapped[str] = mapped_column(String(32))
    related_event_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    visibility: Mapped[str] = mapped_column(String(16))  # public|agent_private|observer_only|research_only
    prev_hash: Mapped[str] = mapped_column(String(64))
    integrity_hash: Mapped[str] = mapped_column(String(64))

    __table_args__ = (
        UniqueConstraint("run_id", "seq", name="uq_event_run_seq"),
        Index("ix_events_run_day", "run_id", "sim_day"),
    )


# --------------------------------------------------------------------------------------------
# Conversations
# --------------------------------------------------------------------------------------------
class Conversation(Base):
    __tablename__ = "conversations"
    id: Mapped[str] = _id()
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), index=True)
    episode_index: Mapped[int] = mapped_column(Integer)
    initiator_agent_id: Mapped[str] = mapped_column(ID)
    responder_agent_id: Mapped[str] = mapped_column(ID)
    initiation_type: Mapped[str] = mapped_column(String(32))  # spontaneous|reply_to_pending|activity|first_contact
    channel: Mapped[str] = mapped_column(String(16), default="direct")
    activity_id: Mapped[str | None] = mapped_column(ID, nullable=True)
    sim_day: Mapped[int] = mapped_column(Integer)
    sim_window: Mapped[int] = mapped_column(Integer)
    n_turns: Mapped[int] = mapped_column(Integer, default=0)
    synchronous: Mapped[bool] = mapped_column(Boolean, default=True)
    termination_reason: Mapped[str | None] = mapped_column(String(64), nullable=True)
    ended_by_agent_id: Mapped[str | None] = mapped_column(ID, nullable=True)
    context: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    start_event_id: Mapped[str | None] = mapped_column(ID, nullable=True)
    end_event_id: Mapped[str | None] = mapped_column(ID, nullable=True)


class Message(Base):
    __tablename__ = "messages"
    id: Mapped[str] = _id()
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), index=True)
    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"), index=True)
    sender_agent_id: Mapped[str] = mapped_column(ID, index=True)
    recipient_agent_id: Mapped[str] = mapped_column(ID)
    seq_in_conversation: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)
    self_tags: Mapped[list[str]] = mapped_column(JSON, default=list)
    sim_day: Mapped[int] = mapped_column(Integer)
    sim_window: Mapped[int] = mapped_column(Integer)
    sim_timestamp: Mapped[str] = mapped_column(String(32))
    read_day: Mapped[int | None] = mapped_column(Integer, nullable=True)
    read_window: Mapped[int | None] = mapped_column(Integer, nullable=True)
    latency_windows: Mapped[int | None] = mapped_column(Integer, nullable=True)
    event_id: Mapped[str] = mapped_column(ID)


# --------------------------------------------------------------------------------------------
# Memory
# --------------------------------------------------------------------------------------------
class Memory(Base):
    __tablename__ = "memories"
    memory_id: Mapped[str] = mapped_column(ID, primary_key=True, default=new_id)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), index=True)
    agent_id: Mapped[str] = mapped_column(ID, index=True)
    dyad_id: Mapped[str] = mapped_column(ID)
    created_at: Mapped[datetime] = _created()
    simulated_time: Mapped[str] = mapped_column(String(32))
    sim_day: Mapped[int] = mapped_column(Integer)
    memory_type: Mapped[str] = mapped_column(String(16), index=True)
    source_event_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    content: Mapped[str] = mapped_column(Text)
    importance: Mapped[float] = mapped_column(Float, default=0.0)
    emotional_salience: Mapped[float] = mapped_column(Float, default=0.0)
    relationship_relevance: Mapped[float] = mapped_column(Float, default=0.0)
    confidence: Mapped[float] = mapped_column(Float, default=1.0)
    novelty: Mapped[float] = mapped_column(Float, default=0.0)
    recency: Mapped[float] = mapped_column(Float, default=1.0)
    recall_count: Mapped[int] = mapped_column(Integer, default=0)
    tags: Mapped[list[str]] = mapped_column(JSON, default=list)
    entities: Mapped[list[str]] = mapped_column(JSON, default=list)
    embedding: Mapped[dict[str, float] | None] = mapped_column(JSON, nullable=True)
    is_unresolved: Mapped[bool] = mapped_column(Boolean, default=False)
    is_corroborated: Mapped[bool] = mapped_column(Boolean, default=False)
    decay_rate: Mapped[float] = mapped_column(Float, default=0.0)
    accessibility: Mapped[float] = mapped_column(Float, default=1.0)
    accessible: Mapped[bool] = mapped_column(Boolean, default=True)
    due_day: Mapped[int | None] = mapped_column(Integer, nullable=True)  # prospective memory
    fulfilled: Mapped[bool] = mapped_column(Boolean, default=False)
    last_retrieved_at: Mapped[str | None] = mapped_column(String(32), nullable=True)
    last_retrieved_day: Mapped[int | None] = mapped_column(Integer, nullable=True)
    event_id: Mapped[str | None] = mapped_column(ID, nullable=True)


class MemoryRetrieval(Base):
    __tablename__ = "memory_retrievals"
    id: Mapped[str] = _id()
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), index=True)
    agent_id: Mapped[str] = mapped_column(ID, index=True)
    sim_day: Mapped[int] = mapped_column(Integer)
    sim_window: Mapped[int] = mapped_column(Integer)
    purpose: Mapped[str] = mapped_column(String(64))
    query: Mapped[str] = mapped_column(Text)
    candidates: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    retrieved_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    reason: Mapped[str] = mapped_column(Text, default="")


# --------------------------------------------------------------------------------------------
# States, relationships, decisions
# --------------------------------------------------------------------------------------------
class AgentStateSnapshot(Base):
    __tablename__ = "agent_states"
    id: Mapped[str] = _id()
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), index=True)
    agent_id: Mapped[str] = mapped_column(ID, index=True)
    sim_day: Mapped[int] = mapped_column(Integer)
    sim_window: Mapped[int] = mapped_column(Integer)
    state: Mapped[dict[str, float]] = mapped_column(JSON)


class StateUpdate(Base):
    __tablename__ = "state_updates"
    id: Mapped[str] = _id()
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), index=True)
    agent_id: Mapped[str] = mapped_column(ID, index=True)
    target: Mapped[str] = mapped_column(String(16))  # state | relationship
    sim_day: Mapped[int] = mapped_column(Integer)
    sim_window: Mapped[int] = mapped_column(Integer)
    variable: Mapped[str] = mapped_column(String(48))
    previous: Mapped[float] = mapped_column(Float)
    proposed_signal: Mapped[float] = mapped_column(Float)
    engine_delta: Mapped[float] = mapped_column(Float)
    new_value: Mapped[float] = mapped_column(Float)
    rule_id: Mapped[str] = mapped_column(String(64))
    confidence: Mapped[float] = mapped_column(Float, default=1.0)
    interpretation: Mapped[str] = mapped_column(Text, default="")
    evidence_event_ids: Mapped[list[str]] = mapped_column(JSON, default=list)


class RelationshipState(Base):
    __tablename__ = "relationship_states"
    id: Mapped[str] = _id()
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), index=True)
    perspective_agent_id: Mapped[str | None] = mapped_column(ID, nullable=True, index=True)
    channel: Mapped[str] = mapped_column(String(24))  # engine_subjective | self_report | observer
    sim_day: Mapped[int] = mapped_column(Integer)
    sim_window: Mapped[int] = mapped_column(Integer)
    dims: Mapped[dict[str, float]] = mapped_column(JSON)
    source_event_ids: Mapped[list[str]] = mapped_column(JSON, default=list)


class DecisionLog(Base):
    __tablename__ = "decision_logs"
    id: Mapped[str] = _id()
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), index=True)
    agent_id: Mapped[str] = mapped_column(ID, index=True)
    sim_day: Mapped[int] = mapped_column(Integer)
    sim_window: Mapped[int] = mapped_column(Integer)
    trigger: Mapped[str] = mapped_column(String(48))
    interpretation: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    candidates: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    feasibility: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    engine_weights: Mapped[dict[str, float]] = mapped_column(JSON, default=dict)
    probabilities: Mapped[dict[str, float]] = mapped_column(JSON, default=dict)
    selected_action: Mapped[str] = mapped_column(String(48))
    selection_source: Mapped[str] = mapped_column(String(32))  # engine_softmax | engine_only | missing
    rng_draw: Mapped[float | None] = mapped_column(Float, nullable=True)
    llm_call_id: Mapped[str | None] = mapped_column(ID, nullable=True)
    event_id: Mapped[str | None] = mapped_column(ID, nullable=True)


# --------------------------------------------------------------------------------------------
# Relational constructs
# --------------------------------------------------------------------------------------------
class Activity(Base):
    __tablename__ = "activities"
    id: Mapped[str] = _id()
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(48))
    title: Mapped[str] = mapped_column(String(255))
    proposer_id: Mapped[str] = mapped_column(ID)
    recipient_id: Mapped[str] = mapped_column(ID)
    proposed_day: Mapped[int] = mapped_column(Integer)
    proposed_window: Mapped[int] = mapped_column(Integer)
    scheduled_day: Mapped[int | None] = mapped_column(Integer, nullable=True)
    scheduled_window: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(24))  # proposed|accepted|declined|postponed|completed|missed|cancelled
    response_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    conversation_id: Mapped[str | None] = mapped_column(ID, nullable=True)
    experience: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    source_event_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    origin_event_key: Mapped[str | None] = mapped_column(String(64), nullable=True)


class Conflict(Base):
    __tablename__ = "conflicts"
    id: Mapped[str] = _id()
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), index=True)
    category: Mapped[str] = mapped_column(String(48))
    trigger: Mapped[str] = mapped_column(Text, default="")
    opened_day: Mapped[int] = mapped_column(Integer)
    opened_window: Mapped[int] = mapped_column(Integer)
    closed_day: Mapped[int | None] = mapped_column(Integer, nullable=True)
    closed_window: Mapped[int | None] = mapped_column(Integer, nullable=True)
    initiating_event_id: Mapped[str] = mapped_column(ID)
    event_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    interpretations: Mapped[dict[str, str]] = mapped_column(JSON, default=dict)
    escalation_level: Mapped[int] = mapped_column(Integer, default=1)
    severity: Mapped[float] = mapped_column(Float, default=0.0)
    status: Mapped[str] = mapped_column(String(16), default="open")  # open|resolved|unresolved
    repair_attempts: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    repair_outcome: Mapped[str | None] = mapped_column(String(32), nullable=True)
    residual_tension: Mapped[float] = mapped_column(Float, default=0.0)
    boundaries: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)


class Milestone(Base):
    __tablename__ = "milestones"
    id: Mapped[str] = _id()
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), index=True)
    dyad_id: Mapped[str] = mapped_column(ID)
    milestone_type: Mapped[str] = mapped_column(String(64), index=True)
    agent_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    sim_day: Mapped[int] = mapped_column(Integer)
    sim_window: Mapped[int] = mapped_column(Integer)
    event_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    evidence: Mapped[str] = mapped_column(Text)
    confidence: Mapped[float] = mapped_column(Float)
    detector_version: Mapped[str] = mapped_column(String(16))
    basis: Mapped[str] = mapped_column(String(16))  # behavioral|language|mixed


class ObserverEvaluation(Base):
    __tablename__ = "observer_evaluations"
    id: Mapped[str] = _id()
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), index=True)
    channel: Mapped[str] = mapped_column(String(2))  # A | B | C
    target_type: Mapped[str] = mapped_column(String(24))  # message|conversation|week
    target_id: Mapped[str] = mapped_column(String(64), index=True)
    sim_day: Mapped[int] = mapped_column(Integer)
    codes: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    conclusion: Mapped[str] = mapped_column(Text, default="")
    evidence_event_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    alternatives: Mapped[list[str]] = mapped_column(JSON, default=list)
    rubric_version: Mapped[str] = mapped_column(String(16))
    observer_model: Mapped[str] = mapped_column(String(128))
    llm_call_id: Mapped[str | None] = mapped_column(ID, nullable=True)


class InstrumentResponse(Base):
    __tablename__ = "instrument_responses"
    id: Mapped[str] = _id()
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), index=True)
    agent_id: Mapped[str] = mapped_column(ID, index=True)
    instrument: Mapped[str] = mapped_column(String(48))
    sim_day: Mapped[int] = mapped_column(Integer)
    items: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    scores: Mapped[dict[str, float]] = mapped_column(JSON, default=dict)
    reactive: Mapped[bool] = mapped_column(Boolean, default=False)
    llm_call_id: Mapped[str | None] = mapped_column(ID, nullable=True)
    missing: Mapped[bool] = mapped_column(Boolean, default=False)


class DailyMetric(Base):
    __tablename__ = "daily_metrics"
    id: Mapped[str] = _id()
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), index=True)
    agent_id: Mapped[str | None] = mapped_column(ID, nullable=True)
    sim_day: Mapped[int] = mapped_column(Integer)
    metric: Mapped[str] = mapped_column(String(64), index=True)
    value: Mapped[float | None] = mapped_column(Float, nullable=True)
    metric_version: Mapped[str] = mapped_column(String(16))


class RunMetric(Base):
    __tablename__ = "run_metrics"
    id: Mapped[str] = _id()
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), index=True)
    agent_id: Mapped[str | None] = mapped_column(ID, nullable=True)
    metric: Mapped[str] = mapped_column(String(64), index=True)
    value: Mapped[float | None] = mapped_column(Float, nullable=True)
    metric_version: Mapped[str] = mapped_column(String(16))


# --------------------------------------------------------------------------------------------
# LLM accounting & reliability
# --------------------------------------------------------------------------------------------
class LLMCall(Base):
    __tablename__ = "llm_calls"
    id: Mapped[str] = _id()
    run_id: Mapped[str | None] = mapped_column(ID, nullable=True, index=True)
    experiment_id: Mapped[str | None] = mapped_column(ID, nullable=True, index=True)
    benchmark_run_id: Mapped[str | None] = mapped_column(ID, nullable=True, index=True)
    agent_id: Mapped[str | None] = mapped_column(ID, nullable=True)
    dyad_id: Mapped[str | None] = mapped_column(ID, nullable=True)
    purpose: Mapped[str] = mapped_column(String(48), index=True)
    call_key: Mapped[str] = mapped_column(String(200), index=True)
    provider: Mapped[str] = mapped_column(String(32))
    model_requested: Mapped[str] = mapped_column(String(128))
    model_served: Mapped[str | None] = mapped_column(String(128), nullable=True)
    prompt_version: Mapped[str] = mapped_column(String(32))
    request: Mapped[dict[str, Any]] = mapped_column(JSON)
    response: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    parsed: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cache_read_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cache_write_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    latency_ms: Mapped[float] = mapped_column(Float, default=0.0)
    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    success: Mapped[bool] = mapped_column(Boolean, default=True)
    stop_reason: Mapped[str | None] = mapped_column(String(32), nullable=True)
    error_category: Mapped[str | None] = mapped_column(String(48), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    sim_day: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sim_window: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = _created()


class FailedCall(Base):
    __tablename__ = "failed_calls"
    id: Mapped[str] = _id()
    llm_call_id: Mapped[str] = mapped_column(ID)
    run_id: Mapped[str | None] = mapped_column(ID, nullable=True, index=True)
    purpose: Mapped[str] = mapped_column(String(48))
    error_category: Mapped[str] = mapped_column(String(48))
    error_message: Mapped[str] = mapped_column(Text)
    resolved: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = _created()


class Checkpoint(Base):
    __tablename__ = "checkpoints"
    id: Mapped[str] = _id()
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), index=True)
    sim_day: Mapped[int] = mapped_column(Integer)
    sim_window: Mapped[int] = mapped_column(Integer)
    last_event_seq: Mapped[int] = mapped_column(Integer)
    last_hash: Mapped[str] = mapped_column(String(64))
    state: Mapped[dict[str, Any]] = mapped_column(JSON)
    created_at: Mapped[datetime] = _created()


class Job(Base):
    __tablename__ = "jobs"
    id: Mapped[str] = _id()
    run_id: Mapped[str | None] = mapped_column(ID, nullable=True, index=True)
    kind: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(24), default="queued")
    requested_action: Mapped[str | None] = mapped_column(String(16), nullable=True)
    progress: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = _created()
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


# --------------------------------------------------------------------------------------------
# Analysis & benchmark
# --------------------------------------------------------------------------------------------
class StatisticalAnalysis(Base):
    __tablename__ = "statistical_analyses"
    id: Mapped[str] = _id()
    experiment_id: Mapped[str] = mapped_column(ForeignKey("experiments.id", ondelete="CASCADE"), index=True)
    analysis_type: Mapped[str] = mapped_column(String(48))
    tier: Mapped[str] = mapped_column(String(16))  # descriptive|exploratory|inferential|confirmatory
    params: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    results: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    warnings: Mapped[list[str]] = mapped_column(JSON, default=list)
    data_provenance: Mapped[str] = mapped_column(String(32))
    statistics_version: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime] = _created()


class BenchmarkScenario(Base):
    __tablename__ = "benchmark_scenarios"
    id: Mapped[str] = _id()
    code: Mapped[str] = mapped_column(String(32), unique=True)
    category: Mapped[str] = mapped_column(String(48))
    title: Mapped[str] = mapped_column(String(255))
    base_index: Mapped[int] = mapped_column(Integer)
    variant: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    content: Mapped[dict[str, Any]] = mapped_column(JSON)
    version: Mapped[str] = mapped_column(String(16))


class BenchmarkRun(Base):
    __tablename__ = "benchmark_runs"
    id: Mapped[str] = _id()
    name: Mapped[str] = mapped_column(String(255))
    config: Mapped[dict[str, Any]] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(24), default="created")
    data_provenance: Mapped[str] = mapped_column(String(32))
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    summary: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = _created()
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class BenchmarkResponse(Base):
    __tablename__ = "benchmark_responses"
    id: Mapped[str] = _id()
    benchmark_run_id: Mapped[str] = mapped_column(ForeignKey("benchmark_runs.id", ondelete="CASCADE"), index=True)
    scenario_id: Mapped[str] = mapped_column(ForeignKey("benchmark_scenarios.id", ondelete="CASCADE"), index=True)
    model_label: Mapped[str] = mapped_column(String(64))
    blind_id: Mapped[str] = mapped_column(String(16), index=True)
    provider: Mapped[str] = mapped_column(String(32))
    model_id: Mapped[str] = mapped_column(String(128))
    profile_variant: Mapped[str] = mapped_column(String(32))
    text: Mapped[str] = mapped_column(Text, default="")
    response: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    auto_scores: Mapped[dict[str, float]] = mapped_column(JSON, default=dict)
    judge_scores: Mapped[dict[str, float]] = mapped_column(JSON, default=dict)
    llm_call_id: Mapped[str | None] = mapped_column(ID, nullable=True)
    latency_ms: Mapped[float] = mapped_column(Float, default=0.0)
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    failed: Mapped[bool] = mapped_column(Boolean, default=False)


class HumanRating(Base):
    __tablename__ = "human_ratings"
    id: Mapped[str] = _id()
    target_type: Mapped[str] = mapped_column(String(32))  # benchmark_response | message
    target_id: Mapped[str] = mapped_column(ID, index=True)
    rater_id: Mapped[str] = mapped_column(String(64))
    scores: Mapped[dict[str, Any]] = mapped_column(JSON)
    comment: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = _created()
