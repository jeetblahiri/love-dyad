"""Hierarchical agent memory: working, episodic, semantic, relationship, self, prospective.

* Creation is selective: candidate importance is combined with novelty (dissimilarity to
  existing accessible memories) and must pass `importance_threshold` (prospective memories
  with a due day are always kept).
* Retrieval is hybrid: lexical-semantic similarity (hashed TF-IDF-like vectors; pluggable),
  recency, importance, relationship relevance and type/goal boosts. Every retrieval is logged
  with all candidate scores and the ids injected into context.
* Forgetting changes *accessibility* only. Rows are never deleted; the archive is complete.
  accessibility = exp(−ln2 · age / (half_life · (1 + 0.6·importance) · (1 + 0.3·recalls))).
* Isolation: every query is filtered by (run_id, agent_id). There is no API to read another
  agent's memories from inside the simulation.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache

from sqlalchemy import select
from sqlalchemy.orm import Session

from dyad.config import MemorySection
from dyad.db.models import Memory, MemoryRetrieval
from dyad.rng import derive_seed

_STOP = set("""a an the and or but if then so to of in on at for with from by is are was were be been being i you he she
they we it this that these those my your his her their our me him them us as do does did not no yes just really very
can could would should will about into over after before up down out more most some any all have has had what when
where who how why which there here also too than its it's i'm you're""".split())
DIM = 1024
TYPE_BOOST = {"relationship": 0.08, "prospective": 0.1, "semantic": 0.05, "episodic": 0.0, "self": 0.0}


def tokenize(text: str) -> list[str]:
    toks = [t for t in re.findall(r"[a-z][a-z'\-]+", text.lower()) if t not in _STOP and len(t) > 2]
    return toks + [f"{a}_{b}" for a, b in zip(toks, toks[1:], strict=False)]


@lru_cache(maxsize=200_000)
def _bucket(tok: str) -> str:
    return str(derive_seed(0, tok) % DIM)


def embed(text: str) -> dict[str, float]:
    counts = Counter(tokenize(text))
    vec: dict[str, float] = {}
    for tok, c in counts.items():
        idx = _bucket(tok)
        vec[idx] = vec.get(idx, 0.0) + (1.0 + math.log(c))
    norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
    return {k: round(v / norm, 5) for k, v in vec.items()}


def cosine(a: dict[str, float] | None, b: dict[str, float] | None) -> float:
    if not a or not b:
        return 0.0
    if len(a) > len(b):
        a, b = b, a
    return float(sum(v * b.get(k, 0.0) for k, v in a.items()))


@dataclass
class RetrievedMemory:
    memory_id: str
    memory_type: str
    content: str
    score: float
    sim_day: int


class MemoryStore:
    def __init__(self, session: Session, run_id: str, agent_id: str, dyad_id: str, cfg: MemorySection):
        self.s = session
        self.run_id = run_id
        self.agent_id = agent_id
        self.dyad_id = dyad_id
        self.cfg = cfg

    def _q(self):
        return select(Memory).where(Memory.run_id == self.run_id, Memory.agent_id == self.agent_id)

    def accessible(self) -> list[Memory]:
        return list(self.s.scalars(self._q().where(Memory.accessible.is_(True))))

    def add_candidate(self, *, memory_type: str, content: str, importance: float, emotional_salience: float,
                      relationship_relevance: float, tags: list[str], unresolved: bool, day: int, timestamp: str,
                      source_event_ids: list[str], due_day: int | None = None, confidence: float = 0.8,
                      entities: list[str] | None = None) -> tuple[Memory | None, dict]:
        if not self.cfg.enabled or memory_type not in self.cfg.types:
            return None, {"stored": False, "reason": "memory disabled or type not enabled"}
        emb = embed(content)
        existing = self.accessible()
        max_sim = max((cosine(emb, m.embedding) for m in existing), default=0.0)
        novelty = round(1.0 - max_sim, 4)
        # Corroboration of semantic facts instead of duplication.
        if memory_type == "semantic" and max_sim >= 0.6:
            match = max(existing, key=lambda m: cosine(emb, m.embedding))
            if match.memory_type == "semantic":
                match.is_corroborated = True
                match.confidence = round(min(1.0, match.confidence + 0.1), 4)
                match.source_event_ids = list({*match.source_event_ids, *source_event_ids})
                return None, {"stored": False, "reason": "corroborated existing", "memory_id": match.memory_id}
        combined = 0.5 * importance + 0.2 * novelty + 0.15 * emotional_salience + 0.15 * relationship_relevance
        if unresolved:
            combined += 0.1
        if memory_type == "prospective" and due_day is not None:
            combined = max(combined, self.cfg.importance_threshold)
        decision = {"combined_importance": round(combined, 4), "novelty": novelty,
                    "threshold": self.cfg.importance_threshold}
        if combined < self.cfg.importance_threshold:
            decision.update(stored=False, reason="below importance threshold")
            return None, decision
        half = self.cfg.half_life_days.get(memory_type, 20.0)
        m = Memory(run_id=self.run_id, agent_id=self.agent_id, dyad_id=self.dyad_id, simulated_time=timestamp,
                   sim_day=day, memory_type=memory_type, source_event_ids=source_event_ids, content=content,
                   importance=round(min(1.0, combined), 4), emotional_salience=emotional_salience,
                   relationship_relevance=relationship_relevance, confidence=confidence, novelty=novelty,
                   tags=tags, entities=entities or [], embedding=emb, is_unresolved=unresolved,
                   decay_rate=round(math.log(2) / half, 5), due_day=due_day)
        self.s.add(m)
        decision.update(stored=True)
        return m, decision

    def retrieve(self, query: str, *, k: int, day: int, window: int, purpose: str, reason: str,
                 boost_types: tuple[str, ...] = (), survey_partner: str | None = None) -> list[RetrievedMemory]:
        if not self.cfg.enabled:
            return []
        qv = embed(query)
        cands = []
        for m in self.accessible():
            if m.memory_type == "prospective" and m.fulfilled:
                continue
            if survey_partner and survey_partner not in m.entities and survey_partner.casefold() not in m.content.casefold():
                continue
            sim = cosine(qv, m.embedding)
            age = max(0, day - m.sim_day)
            recency = math.exp(-age / 7.0)
            score = (0.45 * sim + 0.2 * recency + 0.2 * m.importance + 0.1 * m.relationship_relevance
                     + TYPE_BOOST.get(m.memory_type, 0.0) + (0.1 if m.memory_type in boost_types else 0.0)
                     + (0.15 if m.memory_type == "prospective" and m.due_day is not None and m.due_day <= day else 0.0))
            cands.append((score, sim, recency, m))
        cands.sort(key=lambda x: (-round(x[0], 9), x[3].sim_day, x[3].content))
        top = cands[:k]
        if survey_partner:
            # Reading a survey must never refresh recall, change decay or log an actor retrieval.
            return [RetrievedMemory(m.memory_id, m.memory_type, m.content, round(sc, 4), m.sim_day)
                    for sc, _, _, m in top]
        for _, _, _, m in top:
            m.recall_count += 1
            m.last_retrieved_day = day
            m.last_retrieved_at = f"{day}:{window}"
        if self.cfg.retrieval_logging:
            self.s.add(MemoryRetrieval(
                run_id=self.run_id, agent_id=self.agent_id, sim_day=day, sim_window=window, purpose=purpose,
                query=query[:2000], reason=reason,
                candidates=[{"memory_id": m.memory_id, "type": m.memory_type, "score": round(sc, 4),
                             "similarity": round(si, 4), "recency": round(rc, 4), "importance": m.importance}
                            for sc, si, rc, m in cands[:30]],
                retrieved_ids=[m.memory_id for _, _, _, m in top]))
        return [RetrievedMemory(m.memory_id, m.memory_type, m.content, round(sc, 4), m.sim_day) for sc, _, _, m in top]

    def due_prospective(self, day: int) -> list[Memory]:
        return [m for m in self.accessible() if m.memory_type == "prospective" and not m.fulfilled
                and m.due_day is not None and m.due_day <= day]

    def apply_decay(self, day: int) -> dict[str, int]:
        """Update accessibility of all memories of this agent (never deletes)."""
        if not self.cfg.decay_enabled:
            return {"changed": 0, "inaccessible": 0}
        changed = lost = 0
        for m in self.s.scalars(self._q()):
            half = self.cfg.half_life_days.get(m.memory_type, 20.0)
            last = m.last_retrieved_day if m.last_retrieved_day is not None else m.sim_day
            age = max(0, day - last)
            eff_half = half * (1 + 0.6 * m.importance) * (1 + 0.3 * min(m.recall_count, 10))
            acc = round(math.exp(-math.log(2) * age / eff_half), 4)
            if m.memory_type == "prospective" and m.fulfilled:
                acc = min(acc, 0.1)
            m.recency = round(math.exp(-max(0, day - m.sim_day) / 7.0), 4)
            if acc != m.accessibility:
                m.accessibility = acc
                changed += 1
            was = m.accessible
            m.accessible = acc >= self.cfg.accessibility_threshold
            if was and not m.accessible:
                lost += 1
        return {"changed": changed, "inaccessible": lost}
