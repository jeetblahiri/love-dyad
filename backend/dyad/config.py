"""Experiment configuration schema (YAML <-> validated pydantic model).

Scientific guard-rails from the protocol are enforced here: any attempt to configure
forced relationship outcomes, message quotas or observer feedback is rejected.
"""
from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from dyad.rng import stable_hash

CONDITION_CODES = (
    "control_neutral",
    "secure_secure",
    "anxious_anxious",
    "avoidant_avoidant",
    "anxious_avoidant",
    "secure_anxious",
    "secure_avoidant",
)
DEFAULT_CONDITIONS = list(CONDITION_CODES)


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ExperimentSection(_Strict):
    name: str = "Project DYAD Initial Pilot"
    description: str = ""
    mode: Literal["mock", "llm", "replay"] = "mock"
    research_mode: Literal["development", "exploratory", "confirmatory"] = "development"
    duration_days: int = Field(30, ge=1, le=365)
    seed: int = 20261122
    matched_events: bool = True
    checkpoint_frequency: Literal["window", "daily"] = "window"
    allow_resume: bool = True
    pacing: Literal["fast", "realtime_like", "scheduled"] = "fast"
    seconds_per_window: float = Field(0.0, ge=0.0)


class AssignmentSection(_Strict):
    design: Literal["blocked_persona", "independent"] = "blocked_persona"
    blocks: int = Field(1, ge=1, le=500, description="Persona blocks = replications per condition")
    role_reversal_for_mixed_pairs: bool = True
    twin_runs: int = Field(1, ge=1, le=20, description="Independent executions of the same dyad")
    stratify_gender: bool = True


class AgentsSection(_Strict):
    adult_age_min: int = Field(25, ge=18)
    adult_age_max: int = Field(35, le=99)
    gender_mode: Literal["randomized", "stratified"] = "stratified"
    personality_randomized: bool = True
    biographies_randomized: bool = True
    forum_framing: str = ""
    shared_affinity_theme: str = "Human Experience Forum"
    topic_pool: Literal["forum_core", "broad"] = "broad"
    independent_goals: bool = True
    independent_daily_routines: bool = True

    @model_validator(mode="after")
    def _ages(self) -> "AgentsSection":
        if self.adult_age_min > self.adult_age_max:
            raise ValueError("adult_age_min must be <= adult_age_max")
        return self


class AttachmentSection(_Strict):
    channel: Literal["prompt", "engine", "both", "none"] = "prompt"
    prompt_style: Literal["behavioral", "explicit_label"] = "behavioral"
    paraphrase_sets: int = Field(3, ge=1, le=3)
    parameter_jitter_sd: float = Field(0.05, ge=0.0, le=0.2)


class SeparationProbe(_Strict):
    enabled: bool = True
    trigger: Literal["fixed", "engagement"] = "fixed"
    start_day: int = Field(12, ge=1)
    duration_days: int = Field(3, ge=1)
    counterbalance: bool = True


class ProbesSection(_Strict):
    separation_reunion: SeparationProbe = SeparationProbe()


class SimulationSection(_Strict):
    windows: list[Literal["morning", "afternoon", "evening", "night"]] = ["morning", "afternoon", "evening", "night"]
    autonomous_initiation: bool = True
    fixed_message_quota: bool = False
    forced_relationship_development: bool = False
    forced_romance: bool = False
    forced_conflict: bool = False
    forced_reconciliation: bool = False
    allow_no_action: bool = True
    allow_declining_activities: bool = True
    allow_relationship_termination: bool = True
    max_turns_per_episode: int = Field(14, ge=2, le=60)
    selection_temperature: float = Field(0.15, gt=0.0, le=5.0)
    community_events: bool = True
    first_contact: Literal["shared_thread", "free"] = "shared_thread"
    probes: ProbesSection = ProbesSection()

    @model_validator(mode="after")
    def _no_forced_outcomes(self) -> "SimulationSection":
        forced = {k: getattr(self, k) for k in (
            "fixed_message_quota", "forced_relationship_development", "forced_romance",
            "forced_conflict", "forced_reconciliation")}
        bad = [k for k, v in forced.items() if v]
        if bad:
            raise ValueError(f"Protocol violation: {bad} must be false (DYAD never predetermines outcomes)")
        if not self.allow_no_action:
            raise ValueError("Protocol violation: allow_no_action must be true")
        return self


class MemorySection(_Strict):
    enabled: bool = True
    mode: Literal["full", "none"] = "full"
    types: list[str] = ["working", "episodic", "semantic", "relationship", "self", "prospective"]
    consolidation_frequency: Literal["daily"] = "daily"
    decay_enabled: bool = True
    retrieval_logging: bool = True
    retrieval_k: int = Field(6, ge=1, le=30)
    importance_threshold: float = Field(0.35, ge=0.0, le=1.0)
    accessibility_threshold: float = Field(0.15, ge=0.0, le=1.0)
    half_life_days: dict[str, float] = {
        "episodic": 10.0, "semantic": 45.0, "relationship": 30.0, "self": 40.0, "prospective": 7.0,
    }
    working_memory_turns: int = Field(12, ge=2, le=60)


class StateSection(_Strict):
    homeostasis_rate: float = Field(0.15, ge=0.0, le=1.0)
    gain: float = Field(0.25, ge=0.0, le=1.0)


class InstrumentsSection(_Strict):
    enabled: bool = True
    schedule_days: list[int] = [0, 7, 14, 21, 28]
    administer_final: bool = True
    reactive: bool = False
    paired_history: bool = False

    @model_validator(mode="after")
    def independent_forks(self):
        if self.paired_history and self.reactive:
            raise ValueError("Paired surveys require non-reactive administration")
        return self

    item_set: str = "dyad_default_v1"


class ObserverSection(_Strict):
    enabled: bool = True
    blind_to_attachment: bool = True
    evidence_linked: bool = True
    feedback_to_agents: bool = False
    weekly_assessment: bool = True
    final_assessment: bool = False

    @field_validator("feedback_to_agents")
    @classmethod
    def _no_feedback(cls, v: bool) -> bool:
        if v:
            raise ValueError("Protocol violation: observer feedback to agents is not permitted")
        return v


class AnalysisSection(_Strict):
    descriptive: bool = True
    longitudinal: bool = True
    inferential: bool = False
    bootstrap: bool = True
    bootstrap_iterations: int = Field(2000, ge=100, le=100000)
    trajectory_classification: bool = True
    multiple_comparison: Literal["holm", "fdr_bh", "bonferroni", "none"] = "fdr_bh"
    min_dyads_per_condition_for_inference: int = 8


class LLMSection(_Strict):
    provider: Literal["mock", "anthropic", "openai", "codex", "replay"] = "mock"
    model: str = "mock-parametric-v1"
    effort: Literal["low", "medium", "high", "xhigh", "max"] | None = "low"
    temperature: float | None = None
    top_p: float | None = None
    max_output_tokens: int = Field(1500, ge=64, le=64000)
    timeout_s: float = 90.0
    max_retries: int = Field(4, ge=0, le=10)
    prompt_caching: bool = True
    allow_refusal_fallback: bool = False
    circuit_breaker_threshold: int = 5
    circuit_breaker_cooldown_s: float = 60.0

    @model_validator(mode="after")
    def _codex_sampling(self) -> "LLMSection":
        if self.provider == "codex" and (self.temperature is not None or self.top_p is not None):
            raise ValueError("The Codex CLI supports reasoning effort only for sampling configuration.")
        return self


class BudgetSection(_Strict):
    max_total_usd: float = Field(25.0, ge=0.0)
    per_run_usd: float | None = None
    per_sim_day_usd: float | None = None
    pause_at_limit: bool = True
    warning_threshold: float = Field(0.8, gt=0.0, le=1.0)


class LoggingSection(_Strict):
    log_every_llm_call: bool = True
    log_events: bool = True
    log_state_changes: bool = True
    log_memory_retrieval: bool = True
    log_prompt_versions: bool = True
    log_model_versions: bool = True


class ExperimentConfig(_Strict):
    experiment: ExperimentSection = ExperimentSection()
    conditions: list[str] = DEFAULT_CONDITIONS
    assignment: AssignmentSection = AssignmentSection()
    agents: AgentsSection = AgentsSection()
    attachment: AttachmentSection = AttachmentSection()
    simulation: SimulationSection = SimulationSection()
    memory: MemorySection = MemorySection()
    state: StateSection = StateSection()
    instruments: InstrumentsSection = InstrumentsSection()
    observer: ObserverSection = ObserverSection()
    analysis: AnalysisSection = AnalysisSection()
    llm: LLMSection = LLMSection()
    observer_llm: LLMSection | None = None
    budget: BudgetSection = BudgetSection()
    logging: LoggingSection = LoggingSection()

    @field_validator("conditions")
    @classmethod
    def _conditions(cls, v: list[str]) -> list[str]:
        unknown = [c for c in v if c not in CONDITION_CODES]
        if unknown:
            raise ValueError(f"Unknown condition codes: {unknown}. Valid: {CONDITION_CODES}")
        if len(set(v)) != len(v):
            raise ValueError("Duplicate condition codes")
        if not v:
            raise ValueError("At least one condition is required")
        return v

    @model_validator(mode="after")
    def _consistency(self) -> "ExperimentConfig":
        mode = self.experiment.mode
        if mode == "mock" and self.llm.provider not in ("mock",):
            raise ValueError("experiment.mode=mock requires llm.provider=mock")
        if mode == "llm" and self.llm.provider in ("mock", "replay"):
            raise ValueError("experiment.mode=llm requires a real provider (anthropic/openai/codex)")
        if self.memory.mode == "none":
            self.memory.enabled = False
        return self

    # ---- helpers ---------------------------------------------------------------------------
    @property
    def observer_llm_config(self) -> LLMSection:
        return self.observer_llm or self.llm

    def config_hash(self) -> str:
        return stable_hash(self.model_dump(mode="json"))

    def to_yaml(self) -> str:
        return yaml.safe_dump(self.model_dump(mode="json"), sort_keys=False)


def load_config(path: str | Path) -> ExperimentConfig:
    raw = yaml.safe_load(Path(path).read_text()) or {}
    # Accept the brief's `replications.per_condition` shorthand.
    if "replications" in raw:
        rep = raw.pop("replications") or {}
        a = raw.setdefault("assignment", {})
        if "per_condition" in rep:
            a.setdefault("blocks", rep["per_condition"])
        if "role_reversal_for_mixed_pairs" in rep:
            a.setdefault("role_reversal_for_mixed_pairs", rep["role_reversal_for_mixed_pairs"])
        if "twin_runs" in rep:
            a.setdefault("twin_runs", rep["twin_runs"])
    sim = raw.get("simulation") or {}
    if "probes" in raw:  # allow top-level probes section
        sim.setdefault("probes", raw.pop("probes"))
        raw["simulation"] = sim
    return ExperimentConfig.model_validate(raw)
