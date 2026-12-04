"""Transcription worker: `python -m app.worker`.

Claims queued jobs from PostgreSQL one at a time and runs the pipeline. Run as many worker
processes or containers as the machine allows; they coordinate through row locks. A
background thread keeps the job's heartbeat fresh during long stages, and stale jobs from
crashed workers are re-queued. SIGTERM/SIGINT stop the worker after the current job.
"""

import logging
import os
import signal
import socket
import threading
import time
import uuid
from types import FrameType

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models.enums import JobStatus
from app.pipeline.runner import run_job
from app.services import transcriptions as svc

log = logging.getLogger("app.worker")


class Heartbeat(threading.Thread):
    def __init__(self, job_id: uuid.UUID, interval: float) -> None:
        super().__init__(daemon=True)
        self.job_id = job_id
        self.interval = interval
        self.stop_event = threading.Event()

    def run(self) -> None:
        while not self.stop_event.wait(self.interval):
            try:
                with SessionLocal() as db:
                    svc.heartbeat(db, self.job_id)
            except Exception:
                log.exception("Heartbeat failed for %s", self.job_id)

    def stop(self) -> None:
        self.stop_event.set()


def worker_id() -> str:
    return f"{socket.gethostname()}:{os.getpid()}"


def process_one(wid: str | None = None) -> tuple[uuid.UUID, JobStatus] | None:
    """Claim and run one queued job. Returns (job id, final status) or None if idle."""
    wid = wid or worker_id()
    with SessionLocal() as db:
        job_id = svc.claim_next_job(db, wid)
    if job_id is None:
        return None
    beat = Heartbeat(job_id, get_settings().worker_heartbeat_seconds)
    beat.start()
    try:
        status = run_job(job_id, SessionLocal)
    finally:
        beat.stop()
    log.info("Job %s finished: %s", job_id, status.value)
    return job_id, status


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    settings = get_settings()
    wid = worker_id()
    stopping = threading.Event()

    def stop(signum: int, _: FrameType | None) -> None:
        log.info("Signal %s received; stopping after the current job", signum)
        stopping.set()

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)

    # Load the note-transcription model once, before taking work.
    from app.pipeline.notes import _model

    _model()
    log.info("Worker %s ready", wid)
    last_recovery = 0.0
    while not stopping.is_set():
        try:
            if time.monotonic() - last_recovery > 30:
                with SessionLocal() as db:
                    if recovered := svc.recover_stale_jobs(db):
                        log.warning("Recovered %d stale job(s)", recovered)
                last_recovery = time.monotonic()
            if process_one(wid) is None:
                stopping.wait(settings.worker_poll_seconds)
        except Exception:
            log.exception("Worker loop error")
            stopping.wait(5)
    log.info("Worker %s stopped", wid)


if __name__ == "__main__":
    main()
