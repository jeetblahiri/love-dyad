import contextlib
import fcntl
import sqlite3
import threading
from pathlib import Path


def test_recovery_waits_for_worker_and_retries_offline(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "scripts"))
    import study2_recover as recovery

    monkeypatch.setattr(recovery, "DATA", tmp_path)
    folder = tmp_path / "prompt"
    folder.mkdir()
    db = sqlite3.connect(folder / "study.sqlite3")
    db.executescript(
        "create table runs(id,status); insert into runs values ('r','running'); create table messages(run_id);"
    )
    waiting = threading.Event()
    monkeypatch.setattr(recovery, "log", lambda *args: waiting.set())
    with (folder / "worker.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        thread = threading.Thread(
            target=recovery.wait_for_worker, args=(folder,), daemon=True
        )
        thread.start()
        try:
            assert waiting.wait(2) and thread.is_alive()
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)
    thread.join(2)
    assert not thread.is_alive()
    sleeps = []
    monkeypatch.setattr(recovery.time, "sleep", sleeps.append)

    def network(*args, **kwargs):
        if not sleeps:
            raise OSError("offline")
        return contextlib.nullcontext()

    monkeypatch.setattr(recovery.socket, "create_connection", network)
    commands = []

    def run(command, **kwargs):
        commands.append(command)
        if "worker" in command:
            db.execute("update runs set status='completed'")
            db.commit()

    monkeypatch.setattr(recovery.subprocess, "run", run)
    recovery.supervise("prompt")
    assert sleeps == [120]
    assert len(commands) == 2 and commands[0][-2:] == ["worker", "prompt"]
    db.execute("insert into messages values ('r')")
    db.commit()
    assert recovery.pending(folder) == "reviews"
    (tmp_path / "ratings").mkdir()
    for i in (1, 2):
        (tmp_path / "ratings" / f"r-{i}.json").write_text("{}")
    assert recovery.pending(folder) == "finished"
    db.close()


def test_eta_excludes_failed_calls_and_completed_runs(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "scripts"))
    import study2_eta

    with sqlite3.connect(":memory:") as db:
        db.executescript("""
            create table runs(id,status,current_day,current_window,duration_days);
            insert into runs values ('a','completed',31,0,30),('b','running',16,0,30);
            create table llm_calls(run_id,success,latency_ms);
            insert into llm_calls values ('a',1,3600000),('b',1,1800000),('b',0,500000);
            create table messages(run_id);
        """)
        result = study2_eta.estimate(db)
        assert result["minutes_per_simulation"] == 60
        assert result["remaining_active_hours"] == 0.6
