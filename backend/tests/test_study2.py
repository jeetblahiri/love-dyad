import pytest
from sqlalchemy import select

from .conftest import make_experiment
from dyad.config import InstrumentsSection
from dyad.db.base import session_scope
from dyad.db.models import Event, InstrumentResponse, LLMCall, Message, RunMetric
from dyad.simulation.instruments import load_item_set, score
from dyad.simulation.runner import SimulationRunner
from dyad.simulation.runtime import RuntimeState


def test_scales():
    sets = load_item_set("ecr_rs_v1")["instruments"]
    assert [len(x["items"]) for x in sets.values()] == [9, 1, 10]
    assert score(sets["partner_attachment"], {f"ecr{i}": 1 for i in range(1, 10)}) == {
        "avoidance": 5,
        "anxiety": 1,
    }
    assert score(sets["tipi"], {f"tipi{i}": 1 for i in range(1, 11)}) == dict.fromkeys(
        [
            "extraversion",
            "agreeableness",
            "conscientiousness",
            "emotional_stability",
            "openness",
        ],
        4,
    )
    with pytest.raises(ValueError):
        InstrumentsSection(paired_history=True, reactive=True)


def test_menu_and_restored_trip():
    _, ids = make_experiment(
        simulation={"probes": {"separation_reunion": {"trigger": "engagement"}}}
    )
    r = SimulationRunner(ids[0])
    r.rt = r._new_runtime()
    me = r.rt.agents["A"]
    me.knows_partner = True
    with session_scope() as r.s:
        assert "take_space" not in r._menu("A", 1, 0)
        me.last_sent_abs = 0
        assert "take_space" in r._menu("A", 1, 0)
        me.taking_space_until = 3
        assert "take_space" not in r._menu("A", 3, 0)
        assert "rest" in r._menu("A", 3, 0)
        assert "take_space" in r._menu("A", 4, 0)
    from types import SimpleNamespace

    r.log = lambda *args, **kw: SimpleNamespace(id="test")
    r._trigger_trip(2, 2, "accepted_invitation")
    r.rt = RuntimeState.from_json(r.rt.to_json())
    r._trigger_trip(4, 1, "third_reciprocal_episode")
    assert [r._separated(r.probe_role, d) for d in range(2, 7)] == [
        False,
        True,
        True,
        True,
        False,
    ]
    assert any(e.kind == "separation_end" for e in r._events_today(6))


def test_paired_run():
    _, ids = make_experiment(
        experiment={"duration_days": 20},
        conditions=["secure_secure"],
        instruments={
            "paired_history": True,
            "item_set": "ecr_rs_v1",
            "schedule_days": [3, 7, 14],
        },
        simulation={"probes": {"separation_reunion": {"trigger": "engagement"}}},
    )
    rid = ids[0]
    assert SimulationRunner(rid).run() == "completed"
    with session_scope() as s:
        events = list(s.scalars(select(Event).where(Event.run_id == rid)))
        deltas = [e for e in events if e.event_type == "instrument_history_delta"]
        assert len(deltas) == 20
        forms = list(
            s.scalars(
                select(InstrumentResponse).where(InstrumentResponse.run_id == rid)
            )
        )
        assert len(forms) == 2 * len(deltas)
        assert any(
            e.payload["delta"]
            for e in deltas
            if e.payload["instrument"] == "partner_attachment"
        )
        for e in deltas:
            pair = {
                f.instrument: f
                for f in forms
                if (f.agent_id, f.sim_day) == (e.agent_id, e.sim_day)
            }
            name = e.payload["instrument"]
            a, b = pair[name], pair[name + "_persona"]
            if a.missing or b.missing:
                assert e.payload["delta"] is None
                continue
            assert e.payload["delta"] == {
                k: round(v - b.scores[k], 4) for k, v in a.scores.items()
            }
            full, blind = [
                s.get(LLMCall, x.llm_call_id).request["user"] for x in (a, b)
            ]
            assert full.endswith(blind) and full != blind
            assert "Recent messages between you:" not in blind
        trips = [e for e in events if e.event_type == "trip_triggered"]
        assert len(trips) == 1
        trip = trips[0]
        start = trip.payload["start_day"]
        target = next(e.agent_id for e in events if e.event_type == "probe_event")
        msgs = list(s.scalars(select(Message).where(Message.run_id == rid)))
        assert not any(
            m.sender_agent_id == target and start <= m.sim_day < start + 3 for m in msgs
        )
        after = [
            (m.sim_day - start - 3) * 4 + m.sim_window
            for m in msgs
            if m.sim_day >= start + 3
        ]
        latency = s.scalar(
            select(RunMetric.value).where(
                RunMetric.run_id == rid, RunMetric.metric == "reunion_latency_windows"
            )
        )
        assert latency == (
            min(after) if after else (21 - start - 3) * 4 if start + 3 <= 20 else None
        )


def test_survey_retrieval_is_private_and_read_only(monkeypatch):
    from types import SimpleNamespace
    from dyad.config import MemorySection
    from dyad.simulation.memory import MemoryStore

    store = MemoryStore(None, "run", "actor", "pair", MemorySection())
    memories = [
        SimpleNamespace(
            memory_id=str(i),
            memory_type="episodic",
            content="conversation",
            entities=["Pat" if i < 8 else "Sam"],
            embedding={},
            sim_day=i,
            importance=0.5,
            relationship_relevance=0.5,
            recall_count=0,
        )
        for i in range(9)
    ]
    monkeypatch.setattr(store, "accessible", lambda: memories)
    selected = store.retrieve(
        "Pat",
        k=6,
        day=10,
        window=0,
        purpose="instrument",
        reason="survey",
        survey_partner="Pat",
    )
    assert [m.sim_day for m in selected] == [7, 6, 5, 4, 3, 2]
    assert not any(m.recall_count for m in memories)


def test_metadata_preserves_explicit_snapshot(monkeypatch):
    import json
    from types import SimpleNamespace
    from dyad.config import LLMSection
    from dyad.providers.base import LLMRequest
    from dyad.providers.codex_provider import CodexProvider

    events = [
        dict(type="session.configured", session=dict(model_served="snapshot")),
        dict(type="item.completed", item=dict(type="agent_message", text="{}")),
        dict(
            type="turn.completed",
            model="alias",
            usage=dict(input_tokens=10, output_tokens=1),
        ),
    ]
    monkeypatch.setenv("CODEX_APP_RUNTIME_CLI_PATH", "/test/codex")
    monkeypatch.setattr(
        "dyad.providers.codex_provider.subprocess.run",
        lambda *a, **kw: SimpleNamespace(
            returncode=0,
            stdout="\n".join(map(json.dumps, events)),
            stderr="Logged in using ChatGPT",
        ),
    )
    response = CodexProvider().generate(
        LLMRequest("test", "system", "user", "key", "v"),
        {},
        LLMSection(provider="codex"),
    )
    assert response.model_served == "snapshot"
    assert response.raw["reported_model"] == "alias"


def test_report_on_completed_simulation(tmp_path, monkeypatch):
    import sqlite3
    from pathlib import Path
    from dyad.settings import get_settings

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "scripts"))
    import study2_results as report

    monkeypatch.setattr(report, "DATA", tmp_path)
    _, ids = make_experiment(
        conditions=["secure_secure"],
        instruments={"paired_history": True, "item_set": "ecr_rs_v1"},
    )
    assert SimulationRunner(ids[0]).run() == "completed"
    with sqlite3.connect(get_settings().database_url.removeprefix("sqlite:///")) as db:
        row = report.outcome(db, ids[0], False)
    assert row["history"] and set(row["exposure"]) == {"A", "B"}
    row.update(block=1, condition="secure_secure")
    arms = {k: dict(completed={"same": row}) for k in ("prompt", "both")}
    assert all(x["variant_minus_prompt"] == 0 for x in report.contrasts(arms))
