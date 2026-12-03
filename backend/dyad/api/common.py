"""Shared API helpers: serialization, pagination, session dependency."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Iterator

from fastapi import HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from dyad.db.base import get_sessionmaker


def get_db() -> Iterator[Session]:
    s = get_sessionmaker()()
    try:
        yield s
        s.commit()
    except Exception:
        s.rollback()
        raise
    finally:
        s.close()


def to_dict(obj: Any, exclude: tuple[str, ...] = ()) -> dict[str, Any]:
    out = {}
    for c in obj.__table__.columns:
        if c.name in exclude:
            continue
        v = getattr(obj, c.name)
        out[c.name] = v.isoformat() if isinstance(v, datetime) else v
    return out


class Page:
    def __init__(self, page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=1000)):
        self.page = page
        self.page_size = page_size


def paginate(s: Session, q, page: Page, exclude: tuple[str, ...] = (), mapper=None) -> dict[str, Any]:
    total = s.scalar(select(func.count()).select_from(q.order_by(None).subquery())) or 0
    rows = s.scalars(q.offset((page.page - 1) * page.page_size).limit(page.page_size)).all()
    items = [mapper(r) if mapper else to_dict(r, exclude) for r in rows]
    return {"items": items, "total": total, "page": page.page, "page_size": page.page_size}


def get_or_404(s: Session, model, id_: str):
    obj = s.get(model, id_)
    if obj is None:
        raise HTTPException(404, f"{model.__name__} {id_} not found")
    return obj
