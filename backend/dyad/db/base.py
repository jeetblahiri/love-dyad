"""Engine / session factory. SQLite (WAL) by default, PostgreSQL via DYAD_DATABASE_URL."""
from __future__ import annotations

import uuid
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Iterator

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from dyad.settings import get_settings


class Base(DeclarativeBase):
    pass


def new_id() -> str:
    return str(uuid.uuid4())


def utcnow() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


_engine: Engine | None = None
_SessionLocal: sessionmaker[Session] | None = None


def _configure_sqlite(engine: Engine) -> None:
    @event.listens_for(engine, "connect")
    def _pragma(dbapi_conn, _):  # pragma: no cover - trivial
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA foreign_keys=ON")
        cur.execute("PRAGMA busy_timeout=30000")
        cur.execute("PRAGMA synchronous=NORMAL")
        cur.close()


def make_engine(url: str) -> Engine:
    kwargs: dict = {"future": True}
    if url.startswith("sqlite"):
        path = url.replace("sqlite:///", "")
        if path and path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        kwargs["connect_args"] = {"check_same_thread": False, "timeout": 30}
    eng = create_engine(url, **kwargs)
    if url.startswith("sqlite"):
        _configure_sqlite(eng)
    return eng


def init_engine(url: str | None = None) -> Engine:
    global _engine, _SessionLocal
    url = url or get_settings().database_url
    _engine = make_engine(url)
    _SessionLocal = sessionmaker(bind=_engine, expire_on_commit=False, future=True)
    return _engine


def get_engine() -> Engine:
    if _engine is None:
        init_engine()
    assert _engine is not None
    return _engine


def get_sessionmaker() -> sessionmaker[Session]:
    if _SessionLocal is None:
        init_engine()
    assert _SessionLocal is not None
    return _SessionLocal


@contextmanager
def session_scope() -> Iterator[Session]:
    s = get_sessionmaker()()
    try:
        yield s
        s.commit()
    except Exception:
        s.rollback()
        raise
    finally:
        s.close()


def create_all() -> None:
    """Create missing tables and stamp the Alembic head so later migrations apply cleanly."""
    from sqlalchemy import inspect

    from dyad.db import models  # noqa: F401  (register tables)

    eng = get_engine()
    fresh = "alembic_version" not in inspect(eng).get_table_names()
    Base.metadata.create_all(eng)
    if fresh:
        try:
            from alembic import command
            from alembic.config import Config

            ini = Path(__file__).resolve().parents[2] / "alembic.ini"
            if ini.exists():
                cfg = Config(str(ini))
                cfg.set_main_option("script_location", str(ini.parent / "alembic"))
                cfg.set_main_option("sqlalchemy.url", str(eng.url.render_as_string(hide_password=False)))
                with eng.begin() as conn:
                    cfg.attributes["connection"] = conn
                    command.stamp(cfg, "head")
        except Exception:  # pragma: no cover - stamping is best-effort
            pass
