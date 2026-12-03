import numpy as np
from sqlalchemy import select

from dyad.config import ExperimentConfig
from dyad.db.base import session_scope
from dyad.db.models import Agent, Dyad
from dyad.simulation.attachment import PARAMS, check_no_labels, render_tendencies, sample_attachment
from dyad.simulation.conditions import generate_design
from dyad.simulation.personality import ALL_TRAITS, BIG_FIVE, sample_personality, validate_personality
from tests.conftest import make_experiment


def test_design_counts_with_role_reversal():
    cfg = ExperimentConfig()  # 7 conditions incl. control, 3 mixed pairs reversed
    specs = generate_design(cfg)
    assert len(specs) == 10
    assert {s.orientation for s in specs if s.condition_code == "secure_anxious"} == {"AB", "BA"}
    cfg2 = ExperimentConfig.model_validate({"assignment": {"blocks": 3}})
    assert len(generate_design(cfg2)) == 30


def test_blocked_persona_shared_within_block_distinct_across():
    eid, _ = make_experiment(assignment={"blocks": 2}, conditions=["secure_secure", "anxious_anxious"])
    with session_scope() as s:
        agents = list(s.scalars(select(Agent).where(Agent.experiment_id == eid)))
        dyads = {d.id: d for d in s.scalars(select(Dyad).where(Dyad.experiment_id == eid))}
    by_block = {}
    for a in agents:
        by_block.setdefault((dyads[a.dyad_id].block_index, a.role), set()).add((a.name, tuple(sorted(a.personality.items()))))
    assert all(len(v) == 1 for v in by_block.values())          # same persona across conditions in a block
    assert by_block[(0, "A")] != by_block[(1, "A")]             # different personas across blocks


def test_population_deterministic_for_same_seed():
    e1, _ = make_experiment()
    e2, _ = make_experiment()
    with session_scope() as s:
        a1 = sorted((a.role, a.name, a.attachment_style, tuple(sorted(a.attachment_params.items())))
                    for a in s.scalars(select(Agent).where(Agent.experiment_id == e1)))
        a2 = sorted((a.role, a.name, a.attachment_style, tuple(sorted(a.attachment_params.items())))
                    for a in s.scalars(select(Agent).where(Agent.experiment_id == e2)))
    assert a1 == a2


def test_personality_bounds_and_not_extreme():
    rng = np.random.default_rng(0)
    samples = [sample_personality(rng) for _ in range(300)]
    for p in samples:
        assert set(ALL_TRAITS) <= set(p) and all(0.0 <= v <= 1.0 for v in p.values())
    share_extreme = np.mean([sum(p[t] < 0.15 or p[t] > 0.85 for t in BIG_FIVE) >= 2 for p in samples])
    assert share_extreme < 0.1
    assert sum(bool(validate_personality(p)) for p in samples) < 15


def test_attachment_prototypes_ordered():
    rng = np.random.default_rng(1)
    sec = sample_attachment("secure", rng)[1]
    anx = sample_attachment("anxious", rng)[1]
    avo = sample_attachment("avoidant", rng)[1]
    assert anx["reassurance_seeking"] > sec["reassurance_seeking"]
    assert avo["autonomy_preference"] > sec["autonomy_preference"]
    assert avo["closeness_comfort"] < sec["closeness_comfort"]
    latent, neutral = sample_attachment("neutral", rng)
    assert latent is None and set(neutral.values()) == {0.5}


def test_behavioral_prompts_contain_no_labels():
    for style in ("secure", "anxious", "avoidant"):
        for v in range(3):
            for level in (0.1, 0.5, 0.9):
                lines = render_tendencies(style, {p: level for p in PARAMS}, prompt_style="behavioral", variant=v)
                assert len(lines) == len(PARAMS)
                assert not check_no_labels(" ".join(lines)), (style, v, level)
    assert check_no_labels(" ".join(render_tendencies("anxious", {p: .5 for p in PARAMS}, prompt_style="explicit_label", variant=0)))
    assert render_tendencies("neutral", {p: .5 for p in PARAMS}, prompt_style="behavioral", variant=0) == []
