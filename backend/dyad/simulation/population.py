"""Experiment creation, population generation (dyads, agents, runs) and run manifests."""
from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from dyad.config import ExperimentConfig
from dyad.db.base import utcnow
from dyad.db.models import Agent, ConfigVersion, Dyad, Experiment, Protocol, Run
from dyad.rng import derive_seed, np_rng, stable_hash
from dyad.simulation import prompts
from dyad.simulation.attachment import sample_attachment
from dyad.simulation.biography import generate_persona
from dyad.simulation.conditions import generate_design
from dyad.simulation.personality import sample_personality, validate_personality
from dyad.versions import all_versions, code_hash

DEFAULT_PROTOCOL: dict[str, Any] = {
    "research_question": ("How do attachment-related behavioural configurations influence longitudinal interaction "
                          "patterns, relationship representations, memory, reciprocity, conflict, autonomy and "
                          "trajectories of autonomous LLM agent dyads?"),
    "hypotheses": [
        {"id": "H1", "text": "Initiation asymmetry is largest in anxious × avoidant dyads (anxious partner pursues).", "primary": True},
        {"id": "H2", "text": "After the matched separation probe, anxious agents recontact faster and seek more reassurance; avoidant agents recontact later with lower disclosure.", "primary": True},
        {"id": "H3", "text": "Partner-specific attachment self-reports track configuration; a secure partner reduces the actor's attachment anxiety over time (partner effect).", "primary": True},
        {"id": "H4", "text": "Secure dyads show more and faster repair after conflict; avoidant dyads leave more conflicts unresolved.", "primary": True},
        {"id": "H5", "text": "Subjective closeness divergence |A−B| is largest in mixed anxious × avoidant dyads.", "primary": True},
    ],
    "primary_outcomes": ["initiation_asymmetry", "reunion_latency_windows", "sr_partner_attachment_anxiety_final",
                         "sr_partner_attachment_avoidance_final", "repair_rate", "sr_closeness_divergence_final"],
    "secondary_outcomes": ["all other registered metrics (exploratory, FDR-controlled)"],
    "exclusion_criteria": ["runs with >20% missing LLM decisions", "runs failing integrity verification"],
    "sample_size": "see assignment.blocks; justify by simulation-based power analysis on pilot variance",
    "statistical_analysis_plan": "docs/statistical_analysis_plan.md",
    "randomization_plan": "blocked persona design; seeds derived from experiment.seed (docs/reproducibility.md)",
    "deviations": [],
}


def next_experiment_code(s: Session) -> str:
    n = s.scalar(select(func.count(Experiment.id))) or 0
    return f"DYAD-EXP-{n + 1:03d}"


def create_experiment(s: Session, cfg: ExperimentConfig, code: str | None = None) -> Experiment:
    exp = Experiment(code=code or next_experiment_code(s), name=cfg.experiment.name,
                     description=cfg.experiment.description, config=cfg.model_dump(mode="json"),
                     config_hash=cfg.config_hash(), mode=cfg.experiment.mode,
                     research_mode=cfg.experiment.research_mode, status="draft")
    s.add(exp)
    s.flush()
    s.add(ConfigVersion(experiment_id=exp.id, version=1, config=exp.config, config_hash=exp.config_hash,
                        note="initial"))
    s.add(Protocol(experiment_id=exp.id, content=dict(DEFAULT_PROTOCOL)))
    return exp


def update_config(s: Session, exp: Experiment, cfg: ExperimentConfig, note: str = "") -> Experiment:
    prot = s.scalar(select(Protocol).where(Protocol.experiment_id == exp.id))
    if prot is not None and prot.locked:
        raise PermissionError("Protocol is locked; configuration changes must be recorded as deviations.")
    if exp.population_generated:
        raise PermissionError("Population already generated; create a new experiment to change the configuration.")
    exp.config_version += 1
    exp.config = cfg.model_dump(mode="json")
    exp.config_hash = cfg.config_hash()
    exp.name = cfg.experiment.name
    exp.mode = cfg.experiment.mode
    exp.research_mode = cfg.experiment.research_mode
    s.add(ConfigVersion(experiment_id=exp.id, version=exp.config_version, config=exp.config,
                        config_hash=exp.config_hash, note=note))
    return exp


def _persona(seed: int, slot: int, gender: str, cfg: ExperimentConfig, used: set[str]) -> dict[str, Any]:
    personality = sample_personality(np_rng(seed, "personality", slot))
    issues = validate_personality(personality)
    k = 0
    while issues and k < 20:
        k += 1
        personality = sample_personality(np_rng(seed, "personality", slot, k))
        issues = validate_personality(personality)
    p = generate_persona(seed, slot, gender, personality, cfg.agents.adult_age_min, cfg.agents.adult_age_max, used)
    p["personality"] = personality
    p["resample_count"] = k
    return p


def build_manifest(exp: Experiment, cfg: ExperimentConfig, dyad: Dyad, run: Run) -> dict[str, Any]:
    v = all_versions()
    return {
        "experiment_id": exp.code, "experiment_uuid": exp.id, "run_id": run.id, "dyad_id": dyad.id,
        "dyad_code": dyad.code, "protocol_version": v["protocol_version"],
        "simulation_engine_version": v["simulation_engine_version"],
        "agent_architecture_version": v["agent_architecture_version"],
        "memory_architecture_version": v["memory_architecture_version"], "metric_version": v["metric_version"],
        "observer_version": v["observer_version"], "component_versions": v, "code_hash": code_hash(),
        "model_provider": cfg.llm.provider, "model_id": cfg.llm.model,
        "observer_model": f"{cfg.observer_llm_config.provider}/{cfg.observer_llm_config.model}",
        "prompt_versions": prompts.PROMPT_VERSIONS, "prompt_template_hash": prompts.template_hash(),
        "generation_parameters": {"effort": cfg.llm.effort, "temperature": cfg.llm.temperature, "top_p": cfg.llm.top_p,
                                  "max_output_tokens": None if cfg.llm.provider == "codex" else cfg.llm.max_output_tokens,
                                  "allow_refusal_fallback": cfg.llm.allow_refusal_fallback},
        "random_seed": run.seed, "experiment_seed": cfg.experiment.seed, "dyad_seed": dyad.seed,
        "condition": dyad.condition_code, "orientation": dyad.orientation, "block": dyad.block_index,
        "twin_index": run.twin_index, "agent_a_attachment": dyad.agent_a_style, "agent_b_attachment": dyad.agent_b_style,
        "attachment_channel": cfg.attachment.channel, "attachment_prompt_style": cfg.attachment.prompt_style,
        "duration_days": run.duration_days, "event_schedule_version": v["event_schedule_version"],
        "matched_events": cfg.experiment.matched_events, "probe_target_role": dyad.probe_target_role,
        "memory_config": cfg.memory.model_dump(mode="json"), "state_config": cfg.state.model_dump(mode="json"),
        "config_hash": exp.config_hash, "data_provenance": run.data_provenance,
        "created_at": utcnow().isoformat(), "started_at": None, "completed_at": None, "status": "created",
    }


def generate_population(s: Session, exp: Experiment) -> list[Run]:
    if exp.population_generated:
        raise ValueError("population already generated")
    cfg = ExperimentConfig.model_validate(exp.config)
    specs = generate_design(cfg)
    provenance = {"synthetic_mock": "synthetic_mock"}.get(cfg.llm.provider, "llm")
    if cfg.llm.provider == "mock":
        provenance = "synthetic_mock"
    personas: dict[tuple[str, int], dict[str, Any]] = {}
    runs: list[Run] = []
    for spec in specs:
        dyad = Dyad(experiment_id=exp.id, code=spec.code, condition_code=spec.condition_code,
                    agent_a_style=spec.style_a, agent_b_style=spec.style_b, orientation=spec.orientation,
                    distinguishable=spec.distinguishable, block_index=spec.block_index,
                    replicate_index=spec.replicate_index, seed=spec.dyad_seed, persona_pair_id=spec.persona_pair_id,
                    gender_composition=f"{spec.gender_a}/{spec.gender_b}", probe_target_role=spec.probe_target_role)
        s.add(dyad)
        s.flush()
        used: set[str] = set()
        for slot, (role, style, gender) in enumerate((("A", spec.style_a, spec.gender_a), ("B", spec.style_b, spec.gender_b))):
            key = (spec.persona_pair_id, slot)
            if key not in personas:
                personas[key] = _persona(spec.persona_seed, slot, gender, cfg, used)
            p = personas[key]
            used.add(p["biography"]["first_name"])
            att_seed = derive_seed(cfg.experiment.seed, "attachment", spec.code, role)
            latent, params = sample_attachment(style, np_rng(att_seed), cfg.attachment.parameter_jitter_sd)
            variant = derive_seed(cfg.experiment.seed, "paraphrase", spec.code, role) % cfg.attachment.paraphrase_sets
            s.add(Agent(dyad_id=dyad.id, experiment_id=exp.id, role=role,
                        persona_id=f"{spec.persona_pair_id}-{slot + 1}", name=p["biography"]["name"],
                        age=p["biography"]["age"], gender=gender, attachment_style=style,
                        attachment_latent=latent or {}, attachment_params=params, attachment_prompt_variant=variant,
                        personality=p["personality"], biography=p["biography"], routine=p["routine"], goals=p["goals"],
                        provenance={"persona_seed": spec.persona_seed, "slot": slot, "attachment_seed": att_seed,
                                    "personality_resamples": p["resample_count"],
                                    "biography_generator": all_versions()["biography_generator_version"],
                                    "personality_sampler": all_versions()["personality_sampler_version"],
                                    "attachment_parameter_version": all_versions()["attachment_parameter_version"],
                                    "persona_hash": stable_hash(p["biography"])}))
        for twin in range(cfg.assignment.twin_runs):
            run = Run(dyad_id=dyad.id, experiment_id=exp.id, twin_index=twin, mode=cfg.experiment.mode,
                      data_provenance=provenance, seed=derive_seed(spec.dyad_seed, "run", twin) % (2**31 - 1),
                      duration_days=cfg.experiment.duration_days, model_provider=cfg.llm.provider,
                      model_id=cfg.llm.model, status="created")
            s.add(run)
            s.flush()
            run.manifest = build_manifest(exp, cfg, dyad, run)
            runs.append(run)
    exp.population_generated = True
    exp.status = "population_generated"
    return runs


def create_replay_run(s: Session, source: Run) -> Run:
    run = Run(dyad_id=source.dyad_id, experiment_id=source.experiment_id, twin_index=source.twin_index,
              mode="replay", data_provenance="replay", seed=source.seed, duration_days=source.duration_days,
              model_provider="replay", model_id=source.model_id, replay_of_run_id=source.id, status="created")
    s.add(run)
    s.flush()
    run.manifest = {**source.manifest, "run_id": run.id, "data_provenance": "replay", "replay_of_run_id": source.id}
    return run
