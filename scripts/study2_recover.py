"""macOS checkpoint recovery. One launchd job per arm, with the collector's lock as authority."""

import argparse
import fcntl
import os
import plistlib
import socket
import sqlite3
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/study2"
PYTHON = ROOT / "backend/.venv/bin/python"
ARMS = ("prompt", "both", "engine", "high", "sol", "singles")
LABEL = "org.dyad.study2.recover."
LOGS = Path.home() / "Library/Logs/DYAD"
AGENTS = Path.home() / "Library/LaunchAgents"


def log(*args):
    print(datetime.now(timezone.utc).isoformat(timespec="seconds"), *args, flush=True)


def pending(folder):
    with sqlite3.connect(
        (folder / "study.sqlite3").as_uri() + "?mode=ro", uri=True
    ) as db:
        rows = db.execute("select id,status from runs").fetchall()
        if not rows:
            raise RuntimeError("No enrolled runs")
        if any(state != "completed" for _, state in rows):
            return "worker"
        for rid, _ in rows:
            if db.execute(
                "select 1 from messages where run_id=? limit 1", (rid,)
            ).fetchone():
                if any(
                    not (folder.parent / "ratings" / f"{rid}-{i}.json").exists()
                    for i in (1, 2)
                ):
                    return "reviews"
    return "finished"


def wait_for_worker(folder):
    with (folder / "worker.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            log("Existing worker active. Waiting for its lock.")
            fcntl.flock(lock, fcntl.LOCK_EX)
    # The collector reacquires this same lock non-blockingly before running a simulation.


def supervise(arm):
    folder = DATA / arm
    log("Recovery started", arm)
    delay = 120
    while True:
        wait_for_worker(folder)
        action = pending(folder)
        if action == "finished":
            subprocess.run(
                [PYTHON, ROOT / "scripts/study2_results.py"], cwd=ROOT, check=True
            )
            log("Collection and reviews complete", arm)
            return
        try:
            with socket.create_connection(("chatgpt.com", 443), timeout=15):
                pass
        except OSError as exc:
            log("Offline. Checking again in 120 seconds.", exc)
            time.sleep(120)
            continue
        command = (
            [PYTHON, "-u", ROOT / "scripts/study2.py", "worker", arm]
            if action == "worker"
            else [PYTHON, "-u", ROOT / "scripts/study2_results.py", arm]
        )
        log("Resuming", action, arm)
        started = time.monotonic()
        with (folder / "progress.log").open("a") as out:
            result = subprocess.run(
                command, cwd=ROOT, stdout=out, stderr=subprocess.STDOUT
            )
        if pending(folder) == "finished":
            continue
        if time.monotonic() - started > 1800:
            delay = 120
        log("Unfinished after exit", result.returncode, "retry in seconds", delay)
        time.sleep(delay)
        delay = min(delay * 2, 600)


def job(arm):
    label = LABEL + arm
    return dict(
        Label=label,
        ProgramArguments=[
            str(PYTHON),
            "-u",
            str(Path(__file__).resolve()),
            "watch",
            arm,
        ],
        WorkingDirectory=str(ROOT),
        RunAtLoad=True,
        KeepAlive=dict(SuccessfulExit=False),
        ThrottleInterval=120,
        ProcessType="Background",
        StandardOutPath=str(LOGS / (arm + ".log")),
        StandardErrorPath=str(LOGS / (arm + ".err")),
        EnvironmentVariables={
            "PATH": "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
        },
    )


def install(arm):
    LOGS.mkdir(parents=True, exist_ok=True)
    AGENTS.mkdir(parents=True, exist_ok=True)
    path = AGENTS / (LABEL + arm + ".plist")
    content = plistlib.dumps(job(arm))
    if path.exists() and path.read_bytes() != content:
        raise RuntimeError(f"Existing launcher differs: {path}")
    path.write_bytes(content)
    path.chmod(0o644)
    domain = f"gui/{os.getuid()}"
    target = domain + "/" + LABEL + arm
    if subprocess.run(["launchctl", "print", target], capture_output=True).returncode:
        subprocess.run(["launchctl", "bootstrap", domain, path], check=True)
    print(target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["install", "watch"])
    parser.add_argument("arm", choices=ARMS, nargs="?")
    args = parser.parse_args()
    if args.action == "install":
        for arm in [args.arm] if args.arm else ARMS:
            install(arm)
    elif args.arm:
        supervise(args.arm)
    else:
        parser.error("watch needs an arm")
