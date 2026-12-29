"""Background worker: claims queued agent runs and executes them. `python -m app.worker`."""
from __future__ import annotations

import signal
import time

from app.db import SessionLocal
from app.logging import configure_logging, get_logger
from app.services.trips import claim_next_run, execute_run, requeue_stuck_runs
from app.telemetry import configure_telemetry, shutdown_telemetry

log = get_logger(__name__)
_stop = False


def _handle_stop(*_):
    global _stop
    _stop = True


def main(poll_seconds: float = 1.0) -> None:
    configure_logging()
    configure_telemetry()
    signal.signal(signal.SIGINT, _handle_stop)
    signal.signal(signal.SIGTERM, _handle_stop)
    log.info("worker.start")
    last_sweep = 0.0
    while not _stop:
        with SessionLocal() as db:
            if time.time() - last_sweep > 60:
                n = requeue_stuck_runs(db)
                if n:
                    log.warning("worker.stuck_runs_failed", count=n)
                last_sweep = time.time()
            run_id = claim_next_run(db)
        if run_id is None:
            time.sleep(poll_seconds)
            continue
        log.info("worker.claimed", run_id=run_id)
        execute_run(run_id)
    log.info("worker.stop")
    shutdown_telemetry()


if __name__ == "__main__":
    main()
