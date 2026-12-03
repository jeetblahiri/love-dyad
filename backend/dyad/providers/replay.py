"""Replay provider: serves responses recorded in llm_calls for a source run (no API calls)."""
from __future__ import annotations

from typing import Any

from sqlalchemy import select

from dyad.db.base import session_scope
from dyad.db.models import LLMCall
from dyad.providers.base import LLMRequest, ProviderResponse, ReplayMissing


class ReplayProvider:
    name = "replay"

    def __init__(self, source_run_id: str, source_prefix: str, target_prefix: str):
        self.source_run_id = source_run_id
        self.source_prefix = source_prefix
        self.target_prefix = target_prefix

    def generate(self, req: LLMRequest, schema: dict[str, Any], settings: Any) -> ProviderResponse:
        key = req.call_key.replace(self.target_prefix, self.source_prefix, 1)
        with session_scope() as s:
            row = s.scalars(select(LLMCall).where(LLMCall.run_id == self.source_run_id, LLMCall.call_key == key,
                                                  LLMCall.success.is_(True)).order_by(LLMCall.created_at.desc())
                            ).first()
            if row is None or row.response is None:
                raise ReplayMissing(f"no recorded response for {key}")
            text = row.response.get("_text", "")
            return ProviderResponse(text=text, raw={"replayed_from": row.id}, model_served=row.model_served,
                                    stop_reason="replay", tokens_estimated=True)
