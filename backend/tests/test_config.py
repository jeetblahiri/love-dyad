import pytest
from pydantic import ValidationError

from dyad.config import ExperimentConfig, load_config


@pytest.mark.parametrize("flag", ["forced_romance", "forced_conflict", "forced_reconciliation",
                                  "forced_relationship_development", "fixed_message_quota"])
def test_forced_outcomes_rejected(flag):
    with pytest.raises(ValidationError):
        ExperimentConfig.model_validate({"simulation": {flag: True}})


def test_no_action_must_be_allowed():
    with pytest.raises(ValidationError):
        ExperimentConfig.model_validate({"simulation": {"allow_no_action": False}})


def test_observer_feedback_rejected():
    with pytest.raises(ValidationError):
        ExperimentConfig.model_validate({"observer": {"feedback_to_agents": True}})


def test_unknown_condition_rejected():
    with pytest.raises(ValidationError):
        ExperimentConfig.model_validate({"conditions": ["secure_secure", "romantic"]})


def test_mode_provider_consistency():
    with pytest.raises(ValidationError):
        ExperimentConfig.model_validate({"experiment": {"mode": "llm"}, "llm": {"provider": "mock"}})
    with pytest.raises(ValidationError):
        ExperimentConfig.model_validate({"experiment": {"mode": "mock"}, "llm": {"provider": "anthropic", "model": "x"}})


def test_pilot_yaml_loads_and_hash_stable(tmp_path):
    from dyad.settings import PROJECT_ROOT

    cfg = load_config(PROJECT_ROOT / "experiments" / "pilot_config.yaml")
    assert cfg.experiment.duration_days == 30 and len(cfg.conditions) == 7
    assert cfg.config_hash() == load_config(PROJECT_ROOT / "experiments" / "pilot_config.yaml").config_hash()


def test_brief_replications_shorthand(tmp_path):
    p = tmp_path / "c.yaml"
    p.write_text("replications:\n  per_condition: 3\n  role_reversal_for_mixed_pairs: false\n")
    cfg = load_config(p)
    assert cfg.assignment.blocks == 3 and cfg.assignment.role_reversal_for_mixed_pairs is False
