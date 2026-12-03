"""Process-level settings (environment variables). Experiment settings live in config.py."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="DYAD_", env_file=str(PROJECT_ROOT / ".env"), extra="ignore")

    database_url: str = f"sqlite:///{PROJECT_ROOT / 'data' / 'dyad.sqlite3'}"
    export_dir: Path = PROJECT_ROOT / "exports"
    data_dir: Path = PROJECT_ROOT / "data"
    log_level: str = "INFO"
    worker_threads: int = 2
    codex_bin: str | None = None
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    # Global safety net on top of per-experiment budgets.
    global_budget_usd: float = 500.0


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
