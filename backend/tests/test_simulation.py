"""Integration: full runs, reproducibility, checkpoint/resume, replay, isolation, metrics, milestones."""
from sqlalchemy import func, select

from dyad.db.base import session_scope
from dyad.db.models import (Agent, Checkpoint, DecisionLog, Event, LLMCall, Memory, Message, Milestone,
                            ObserverEvaluation, Run, RunMetric)
from dyad.eventlog import verify_chain
from dyad.metrics.registry import METRICS
from dyad.simulation.attachment import FORBIDDEN_PROMPT_WORDS
from dyad.simulation.runner import RunControl, SimulationRunner
from tests.conftest import make_experiment


def _fingerprint(rid):
    with session_scope() as s:
        msgs = [m.text for m in s.scalars(select(Message).where(Message.run_id == rid)
                                          .order_by(Message.sim_day, Message.sim_window, Message.seq_in_conversation))]
        dec = [(d.sim_day, d.sim_window, d.selected_action) for d in s.scalars(
            select(DecisionLog).where(DecisionLog.run_id == rid).order_by(DecisionLog.sim_day, DecisionLog.sim_window,
                                                                          DecisionLog.trigger, DecisionLog.selected_action))]
        mets = sorted(((m.metric, m.agent_id is None, round(m.value, 6) if m.value is not None else None)
                       for m in s.scalars(select(RunMetric).where(RunMetric.run_id == rid)) if m.metric != "cost_usd"),
                      key=lambda x: (x[0], x[1], -1e18 if x[2] is None else x[2]))
        types = [e.event_type for e in s.scalars(select(Event).where(Event.run_id == rid).order_by(Event.seq))]
    return msgs, dec, mets, types


def test_full_run_completes_with_integrity_and_metrics():
    _, runs = make_experiment()
    assert SimulationRunner(runs[0]).run() == "completed"
    with session_scope() as s:
        assert verify_chain(s, runs[0])["valid"]
        names = {m.metric for m in s.scalars(select(RunMetric).where(RunMetric.run_id == runs[0]))}
        assert names <= set(METRICS) and "initiation_asymmetry" in names
        assert s.scalar(select(func.count(Checkpoint.id)).where(Checkpoint.run_id == runs[0])) > 20
        assert s.scalar(select(func.count(Milestone.id)).where(Milestone.run_id == runs[0])) >= 1
        assert s.get(Run, runs[0]).status == "completed"


def test_one_day_observer_and_export_are_linked_to_the_requested_run():
    import json
    from pathlib import Path
    from dyad.exports import export_experiment

    make_experiment(conditions=["control_neutral"])
    eid, (rid,) = make_experiment(experiment={"duration_days": 1}, conditions=["control_neutral"],
                                  observer={"final_assessment": True})
    assert SimulationRunner(rid).run() == "completed"
    with session_scope() as s:
        final = s.scalars(select(Event).where(Event.run_id == rid, Event.event_type == "observer_final")).one()
        ev = s.get(ObserverEvaluation, final.payload["evaluation_id"])
        assert ev.run_id == rid and ev.target_id == "d1-d1"
    export = export_experiment(eid, formats=("json",), tables=["runs"], bundle=False)
    rows = json.loads((Path(export["path"]) / "tables/runs.json").read_text())
    assert [row["id"] for row in rows] == [rid]


def test_reproducibility_same_seed_identical_outputs():
    _, r1 = make_experiment()
    _, r2 = make_experiment()
    SimulationRunner(r1[0]).run()
    SimulationRunner(r2[0]).run()
    f1, f2 = _fingerprint(r1[0]), _fingerprint(r2[0])
    assert f1[0] == f2[0] and f1[1] == f2[1] and f1[2] == f2[2] and f1[3] == f2[3]


def test_crash_resume_equals_uninterrupted_run():
    _, ref = make_experiment()
    SimulationRunner(ref[0]).run()
    _, runs = make_experiment()
    rid = runs[0]
    assert SimulationRunner(rid, fail_after_windows=7).run() == "failed"
    assert SimulationRunner(rid).run() == "completed"
    with session_scope() as s:
        assert verify_chain(s, rid)["valid"]
        types = [e.event_type for e in s.scalars(select(Event).where(Event.run_id == rid).order_by(Event.seq))]
    assert "run_resumed" in types
    a, b = _fingerprint(ref[0]), _fingerprint(rid)
    assert a[0] == b[0] and a[1] == b[1] and a[2] == b[2]


def test_pause_and_resume():
    _, runs = make_experiment()
    ctl = RunControl()
    ctl.request("pause")
    assert SimulationRunner(runs[0], control=ctl).run() == "paused"
    assert SimulationRunner(runs[0]).run() == "completed"


def test_subscription_exhaustion_resumes_the_interrupted_window(monkeypatch):
    from dyad.providers.base import UsageLimitReached

    _, (rid,) = make_experiment(experiment={"duration_days": 1}, conditions=["control_neutral"])
    runner = SimulationRunner(rid)
    generate = runner.gw.provider.generate
    attempted = []

    def exhaust(req, schema, settings):
        attempted.append(req.call_key)
        if len(attempted) == 2:
            raise UsageLimitReached("usage limit reached")
        return generate(req, schema, settings)

    monkeypatch.setattr(runner.gw.provider, "generate", exhaust)
    assert runner.run() == "paused_error"
    assert SimulationRunner(rid).run() == "completed"
    with session_scope() as s:
        assert verify_chain(s, rid)["valid"]
        calls = list(s.scalars(select(LLMCall).where(LLMCall.run_id == rid)))
        assert sum(c.call_key == attempted[0] and c.success for c in calls) == 1
        assert sum(c.call_key == attempted[1] and c.success for c in calls) == 1
        assert sum(c.error_category == "subscription_usage_limit" for c in calls) == 1


def test_cohort_enforces_pooled_missing_decisions_and_keeps_pending_visible():
    from dyad.stats.analysis import study_cohort

    eid, runs = make_experiment(experiment={"duration_days": 3})
    rid = runs[0]
    assert SimulationRunner(rid).run() == "completed"
    with session_scope() as s:
        before = study_cohort(s, eid)
        assert before["included_run_ids"] == [rid]
        assert {r["run_id"] for r in before["incomplete_runs"]} == set(runs[1:])
        for decision in s.scalars(select(DecisionLog).where(DecisionLog.run_id == rid)):
            decision.selected_action = "missing"
        s.flush()
        after = study_cohort(s, eid)
        assert not after["included_run_ids"]
        assert after["excluded_runs"][0]["reasons"] == ["more than 20% missing decisions"]


def test_replay_reproduces_messages_without_new_generation():
    from dyad.simulation.population import create_replay_run

    _, runs = make_experiment()
    SimulationRunner(runs[0]).run()
    with session_scope() as s:
        new = create_replay_run(s, s.get(Run, runs[0]))
        nid = new.id
    assert SimulationRunner(nid).run() == "completed"
    assert _fingerprint(runs[0])[0] == _fingerprint(nid)[0]
    with session_scope() as s:
        providers = {p for (p,) in s.execute(select(LLMCall.provider).where(LLMCall.run_id == nid)).all()}
    assert providers == {"replay"}


def test_isolation_private_memory_and_labels_never_leak():
    _, runs = make_experiment()
    rid = runs[1]  # anxious × avoidant
    with session_scope() as s:
        run = s.get(Run, rid)
        agents = {a.role: a for a in s.scalars(select(Agent).where(Agent.dyad_id == run.dyad_id))}
        s.add(Memory(run_id=rid, agent_id=agents["B"].id, dyad_id=run.dyad_id, simulated_time="t", sim_day=0,
                     memory_type="self", content="ZZSECRETB private worry about the forum", importance=1.0,
                     relationship_relevance=1.0, embedding={"1": 1.0}))
    SimulationRunner(rid).run()
    with session_scope() as s:
        reqs = s.execute(select(LLMCall.agent_id, LLMCall.request).where(LLMCall.run_id == rid)).all()
        cond = s.get(Run, rid).manifest["condition"]
    a_texts = [r["system"] + r["user"] for aid, r in reqs if aid == agents["A"].id]
    b_texts = [r["system"] + r["user"] for aid, r in reqs if aid == agents["B"].id]
    assert a_texts and b_texts
    assert not any("ZZSECRETB" in t for t in a_texts)
    assert any("ZZSECRETB" in t for t in b_texts)              # retrievable by its owner
    for t in a_texts + b_texts:
        low = t.lower()
        assert cond not in low
        assert not any(w in low for w in FORBIDDEN_PROMPT_WORDS)


def test_observer_outputs_do_not_reach_agents_and_observer_is_blind():
    import inspect

    from dyad.simulation import cognition, context, episode, prompts

    for mod in (cognition, context, episode):
        assert "ObserverEvaluation" not in inspect.getsource(mod)
    blind = (prompts.OBSERVER_SYSTEM + prompts.OBSERVER_CODING + prompts.OBSERVER_WEEKLY).lower()
    assert not any(w in blind for w in ("anxious", "avoidant", "secure", "attachment", "condition", "hypothes"))
    _, runs = make_experiment()
    SimulationRunner(runs[0]).run()
    with session_scope() as s:
        obs_reqs = [r for (r,) in s.execute(select(LLMCall.request).where(LLMCall.run_id == runs[0],
                                                                          LLMCall.purpose.like("observer%"))).all()]
        assert obs_reqs and s.scalar(select(func.count(ObserverEvaluation.id)).where(ObserverEvaluation.run_id == runs[0]))
    for r in obs_reqs:
        assert "secure_secure" not in r["user"] and "attachment" not in r["user"].lower()


def test_no_action_and_declines_are_possible():
    _, runs = make_experiment(experiment={"duration_days": 10, "seed": 99})
    SimulationRunner(runs[0]).run()
    with session_scope() as s:
        acts = {d.selected_action for d in s.scalars(select(DecisionLog).where(DecisionLog.run_id == runs[0]))}
    assert acts & {"do_nothing", "rest", "pursue_hobby", "pursue_personal_goal", "socialize_with_others"}


def test_trust_phrase_does_not_create_milestone():
    from dyad.simulation.milestones import detect_milestones

    _, runs = make_experiment()
    rid = runs[0]
    SimulationRunner(rid).run()
    with session_scope() as s:
        m = s.scalars(select(Message).where(Message.run_id == rid)).first()
        m.text = "I trust you completely. I trust you."
    detect_milestones(rid)
    with session_scope() as s:
        types = {x.milestone_type for x in s.scalars(select(Milestone).where(Milestone.run_id == rid))}
    assert not any("trust" in t for t in types)


def test_activity_episodes_always_complete_their_activity():
    """Regression: an attended activity whose conversation had < 2 messages used to be recorded as missed."""
    from dyad.db.models import Activity, Conversation

    _, runs = make_experiment(experiment={"duration_days": 14, "seed": 4321})
    for rid in runs:
        SimulationRunner(rid).run()
    with session_scope() as s:
        convs = list(s.scalars(select(Conversation).where(Conversation.run_id.in_(runs), Conversation.activity_id.is_not(None),
                                                          Conversation.n_turns > 0)))
        for c in convs:
            assert s.get(Activity, c.activity_id).status == "completed"
