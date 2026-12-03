"""Test configuration: every test session uses a fresh temporary SQLite DB and data dirs."""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest

_TMP = Path(tempfile.mkdtemp(prefix="dyad_test_"))
os.environ["DYAD_DATABASE_URL"] = f"sqlite:///{_TMP / 'test.sqlite3'}"
os.environ["DYAD_DATA_DIR"] = str(_TMP / "data")
os.environ["DYAD_EXPORT_DIR"] = str(_TMP / "exports")
os.environ.pop("ANTHROPIC_API_KEY", None)


@pytest.fixture(scope="session", autouse=True)
def _db():
    from dyad.db.base import create_all, init_engine
    from dyad.settings import get_settings

    get_settings.cache_clear()
    init_engine(os.environ["DYAD_DATABASE_URL"])
    create_all()
    yield


@pytest.fixture(autouse=True)
def _reset_budget():
    from dyad.providers.gateway import BudgetTracker

    BudgetTracker.reset()
    yield


def make_experiment(**overrides):
    """Create + populate a mock experiment; returns (experiment_id, [run_ids])."""
    from dyad.config import ExperimentConfig
    from dyad.db.base import session_scope
    from dyad.simulation.population import create_experiment, generate_population

    base = {"experiment": {"duration_days": 6, "seed": 1234}, "conditions": ["secure_secure", "anxious_avoidant"],
            "observer": {"weekly_assessment": True}, "instruments": {"schedule_days": [0, 3]},
            "simulation": {"probes": {"separation_reunion": {"enabled": True, "start_day": 3, "duration_days": 2}}}}
    for k, v in overrides.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            base[k] = {**base[k], **v}
        else:
            base[k] = v
    cfg = ExperimentConfig.model_validate(base)
    with session_scope() as s:
        exp = create_experiment(s, cfg)
        runs = generate_population(s, exp)
        return exp.id, [r.id for r in runs]
