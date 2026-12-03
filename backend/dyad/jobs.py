"""In-process background job manager (thread pool) for simulation runs.

SQLite allows a single writer and a simulation window holds a write transaction while it waits
for LLM calls, so with SQLite runs execute one at a time. With PostgreSQL, set
DYAD_WORKER_THREADS > 1 for parallel dyads. Pause/stop are cooperative (window boundaries).
"""
from __future__ import annotations

import logging
import threading
from concurrent.futures import Future, ThreadPoolExecutor

from sqlalchemy import select

from dyad.db.base import session_scope, utcnow
from dyad.db.models import Job, Run
from dyad.settings import get_settings
from dyad.simulation.runner import RunControl, SimulationRunner

log = logging.getLogger("dyad.jobs")
RESUMABLE = ("created", "paused", "paused_budget", "paused_error", "failed", "interrupted", "stopped", "queued")


class JobManager:
    def __init__(self, workers: int | None = None):
        url = get_settings().database_url
        n = workers or get_settings().worker_threads
        if url.startswith("sqlite"):
            n = 1
        self.executor = ThreadPoolExecutor(max_workers=n, thread_name_prefix="dyad-run")
        self.controls: dict[str, RunControl] = {}
        self.futures: dict[str, Future] = {}
        self.lock = threading.Lock()

    def recover_interrupted(self) -> int:
        """Runs left 'running' by a crashed/stopped process become 'interrupted' (resumable)."""
        n = 0
        with session_scope() as s:
            for r in s.scalars(select(Run).where(Run.status.in_(("running", "queued")))):
                r.status = "interrupted"
                n += 1
        return n

    def _run(self, run_id: str, job_id: str) -> str:
        with session_scope() as s:
            j = s.get(Job, job_id)
            j.status, j.started_at = "running", utcnow()
        try:
            status = SimulationRunner(run_id, control=self.controls[run_id]).run()
        except Exception as e:  # noqa: BLE001
            log.exception("job crashed")
            status = "failed"
            with session_scope() as s:
                r = s.get(Run, run_id)
                r.status, r.error = "failed", f"{type(e).__name__}: {e}"
        with session_scope() as s:
            j = s.get(Job, job_id)
            j.status, j.finished_at, j.progress = status, utcnow(), {"final_status": status}
        return status

    def submit(self, run_id: str) -> str:
        with self.lock:
            fut = self.futures.get(run_id)
            if fut is not None and not fut.done():
                raise RuntimeError("run already queued or running")
            with session_scope() as s:
                run = s.get(Run, run_id)
                if run is None:
                    raise ValueError("run not found")
                if run.status not in RESUMABLE:
                    raise ValueError(f"run status '{run.status}' cannot be started")
                run.status = "queued"
                job = Job(run_id=run_id, kind="simulation", status="queued")
                s.add(job)
                s.flush()
                job_id = job.id
            self.controls[run_id] = RunControl()
            self.futures[run_id] = self.executor.submit(self._run, run_id, job_id)
            return job_id

    def request(self, run_id: str, action: str) -> bool:
        ctl = self.controls.get(run_id)
        if ctl is None:
            return False
        ctl.request(action)
        return True

    def active(self) -> list[str]:
        return [rid for rid, f in self.futures.items() if not f.done()]

    def shutdown(self) -> None:
        for ctl in self.controls.values():
            ctl.request("pause")
        self.executor.shutdown(wait=True, cancel_futures=True)


_manager: JobManager | None = None


def get_manager() -> JobManager:
    global _manager
    if _manager is None:
        _manager = JobManager()
    return _manager
