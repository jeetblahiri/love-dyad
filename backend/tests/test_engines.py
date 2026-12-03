"""State engine, relationship engine, selection, conflict, memory, event log."""
import random

import numpy as np
from sqlalchemy import select

from dyad.config import MemorySection
from dyad.db.base import session_scope
from dyad.db.models import Event, Memory, MemoryRetrieval
from dyad.eventlog import EventLogger, verify_chain
from dyad.simulation.conflict import ConflictTracker
from dyad.simulation.personality import sample_personality
from dyad.simulation.relationship import RelationshipEngine, initial_relationship
from dyad.simulation.selection import softmax_select
from dyad.simulation.state import StateEngine, saturating
from tests.conftest import make_experiment

P = sample_personality(np.random.default_rng(3))


def _rand_appraisal(rng):
    return {"valence": rng.uniform(-1, 1), "enjoyment": rng.random(), "felt_understood": rng.random(),
            "closeness_signal": rng.uniform(-1, 1), "rejection_signal": rng.random(), "pressure_signal": rng.random(),
            "conflict_signal": rng.random(), "repair_signal": rng.random(), "uncertainty_signal": rng.uniform(-1, 1),
            "confidence": rng.random(), "summary": "x"}


def test_state_bounds_under_random_updates():
    rng = random.Random(0)
    for channel_engine in (False, True):
        eng = StateEngine(P, "anxious", {k: rng.random() for k in ("rejection_sensitivity", "ambiguity_sensitivity",
                          "relationship_uncertainty_tolerance", "autonomy_preference", "closeness_comfort", "repair_orientation")},
                          engine_attachment=channel_engine)
        st = eng.initial()
        for _ in range(3000):
            eng.apply_appraisal(st, _rand_appraisal(rng), [])
            eng.life_event(st, rng.uniform(-1, 1), rng.random(), rng.uniform(-.3, .3), rng.uniform(-.3, .3), [])
            assert all(0.0 <= v <= 1.0 for v in st.values())


def test_saturation_prevents_unbounded_accumulation():
    x = 0.2
    for _ in range(500):
        x = saturating(x, 1.0, 0.25)
    assert x <= 1.0
    eng = RelationshipEngine("secure", {}, engine_attachment=False)
    r = initial_relationship(P)
    pos = {"valence": 1, "enjoyment": 1, "felt_understood": 1, "closeness_signal": 1, "rejection_signal": 0,
           "pressure_signal": 0, "conflict_signal": 0, "repair_signal": 0, "uncertainty_signal": -1, "confidence": 1, "summary": ""}
    for _ in range(200):
        eng.apply_episode(r, pos, own_acts=set(), partner_acts=set(), partner_initiation_share=0.5,
                          activity_completed=False, evidence=[])
    assert all(0 <= v <= 1 for v in r.values())


def test_homeostasis_returns_toward_baseline():
    eng = StateEngine(P, "secure", {}, engine_attachment=False)
    st = {k: 1.0 for k in eng.initial()}
    for _ in range(60):
        eng.daily_homeostasis(st, 0, [])
    assert all(abs(st[k] - eng.baseline[k]) < 0.05 for k in st)


def test_relationship_dimensions_not_mechanically_coupled():
    eng = RelationshipEngine("secure", {}, engine_attachment=False)
    r = initial_relationship(P)
    before = dict(r)
    conflict_only = {"valence": 0, "enjoyment": 0.4, "felt_understood": 0.4, "closeness_signal": 0, "rejection_signal": 0,
                     "pressure_signal": 0, "conflict_signal": 0.9, "repair_signal": 0, "uncertainty_signal": 0,
                     "confidence": 1, "summary": ""}
    eng.apply_episode(r, conflict_only, own_acts=set(), partner_acts=set(), partner_initiation_share=None,
                      activity_completed=False, evidence=[])
    assert r["intimacy"] == before["intimacy"]          # conflict alone does not move intimacy
    assert r["conflict"] > before["conflict"] and r["trust"] < before["trust"]


def test_engine_attachment_only_when_enabled():
    params = {k: 0.95 for k in ("rejection_sensitivity", "ambiguity_sensitivity", "relationship_uncertainty_tolerance",
                                "autonomy_preference", "closeness_comfort", "repair_orientation")}
    a = {"valence": -0.5, "enjoyment": .3, "felt_understood": .3, "closeness_signal": 0, "rejection_signal": .8,
         "pressure_signal": 0, "conflict_signal": 0, "repair_signal": 0, "uncertainty_signal": .5, "confidence": 1, "summary": ""}
    off = StateEngine(P, "anxious", params, engine_attachment=False)
    on = StateEngine(P, "anxious", params, engine_attachment=True)
    s_off, s_on = off.initial(), on.initial()
    off.apply_appraisal(s_off, a, [])
    on.apply_appraisal(s_on, a, [])
    assert s_on["reassurance_need"] > s_off["reassurance_need"]


def test_softmax_selection_and_missing():
    rng = random.Random(1)
    sel = softmax_select({"a": 0.9, "b": 0.1}, ["a", "b"], 0.15, rng)
    assert sel.probabilities["a"] > 0.99 and sel.source == "engine_softmax"
    counts = {"a": 0, "b": 0}
    for i in range(2000):
        counts[softmax_select({"a": 0.6, "b": 0.5}, ["a", "b"], 0.15, random.Random(i)).action] += 1
    assert 0.6 < counts["a"] / 2000 < 0.75
    assert softmax_select({}, ["a", "b"], 0.15, rng).action is None      # no fabricated decision


def test_event_chain_detects_tampering():
    _, runs = make_experiment()
    rid = runs[0]
    with session_scope() as s:
        from dyad.db.models import Run

        run = s.get(Run, rid)
        lg = EventLogger(s, rid, run.dyad_id)
        for i in range(5):
            lg.log("test", day=1, window=0, timestamp="t", payload={"i": i})
    with session_scope() as s:
        assert verify_chain(s, rid)["valid"]
        e = s.scalars(select(Event).where(Event.run_id == rid, Event.seq == 3)).one()
        e.payload = {"i": 999}
    with session_scope() as s:
        res = verify_chain(s, rid)
        assert not res["valid"] and res["broken_at_seq"] == 3


def test_memory_selective_retrieval_decay_isolation():
    from dyad.simulation.memory import MemoryStore

    _, runs = make_experiment()
    rid = runs[0]
    cfg = MemorySection()
    with session_scope() as s:
        a = MemoryStore(s, rid, "agent-A", "d", cfg)
        b = MemoryStore(s, rid, "agent-B", "d", cfg)
        m, dec = a.add_candidate(memory_type="episodic", content="trivial weather chat", importance=0.05,
                                 emotional_salience=0.0, relationship_relevance=0.0, tags=[], unresolved=False, day=1,
                                 timestamp="t", source_event_ids=[])
        assert m is None and dec["reason"] == "below importance threshold"
        a.add_candidate(memory_type="semantic", content="Partner loves Borges short stories and labyrinths", importance=0.8,
                        emotional_salience=0.3, relationship_relevance=0.9, tags=[], unresolved=False, day=1,
                        timestamp="t", source_event_ids=[])
        b.add_candidate(memory_type="episodic", content="SECRET-B private worry about Borges", importance=0.9,
                        emotional_salience=0.9, relationship_relevance=0.9, tags=[], unresolved=False, day=1,
                        timestamp="t", source_event_ids=[])
        s.flush()
        got = a.retrieve("Borges stories", k=5, day=2, window=0, purpose="test", reason="unit")
        assert got and all("SECRET-B" not in g.content for g in got)
        dup, dec2 = a.add_candidate(memory_type="semantic", content="Partner loves Borges short stories and labyrinths",
                                    importance=0.8, emotional_salience=0.3, relationship_relevance=0.9, tags=[],
                                    unresolved=False, day=3, timestamp="t", source_event_ids=["e"])
        assert dup is None and dec2["reason"] == "corroborated existing"
        assert s.scalar(select(MemoryRetrieval).where(MemoryRetrieval.agent_id == "agent-A")) is not None
        n_before = len(list(s.scalars(select(Memory).where(Memory.agent_id == "agent-A"))))
        a.apply_decay(400)
        mems = list(s.scalars(select(Memory).where(Memory.agent_id == "agent-A")))
        assert len(mems) == n_before and all(not m.accessible for m in mems)   # forgotten ≠ deleted


def test_conflict_requires_negative_affect():
    _, runs = make_experiment()
    with session_scope() as s:
        ct = ConflictTracker(s, runs[0])
        friendly = {"x": {"conflict_signal": 0.6, "valence": 0.5, "repair_signal": 0, "summary": ""}}
        assert not ct.process_episode(day=1, window=0, episode_event_ids=["e1"], first_event_id="e1",
                                      acts_by_agent={"x": {"disagree"}}, appraisals=friendly)
        hostile = {"x": {"conflict_signal": 0.7, "valence": -0.4, "repair_signal": 0, "summary": "upset"}}
        ch = ct.process_episode(day=1, window=1, episode_event_ids=["e2"], first_event_id="e2",
                                acts_by_agent={"x": {"express_frustration"}}, appraisals=hostile)
        assert ch and ch[0]["type"] == "opened"
        repaired = {"x": {"conflict_signal": 0.1, "valence": 0.5, "repair_signal": 0.6, "summary": ""},
                    "y": {"conflict_signal": 0.1, "valence": 0.4, "repair_signal": 0.5, "summary": ""}}
        ch2 = ct.process_episode(day=2, window=0, episode_event_ids=["e3"], first_event_id="e3",
                                 acts_by_agent={"x": {"apologize"}, "y": set()}, appraisals=repaired)
        types = [c["type"] for c in ch2]
        assert "repair_attempt" in types and "resolved" in types
