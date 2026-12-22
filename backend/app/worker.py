"""Standalone background worker process for production video-processing deployments."""

from __future__ import annotations

import signal
import sys
import time

from app.core.config import get_settings
from app.core.database import init_db
from app.core.logging import logger, setup_logging
from app.services.job_queue import process_next_queued_job
from app.services.scheduler import dispatch_due_scheduled_uploads

_running = True


def _handle_stop(signum, _frame):
    global _running
    logger.info("Received signal %s; shutting down worker gracefully...", signum)
    _running = False


def main() -> None:
    settings = get_settings()
    setup_logging(debug=settings.app_debug)
    init_db()

    signal.signal(signal.SIGINT, _handle_stop)
    signal.signal(signal.SIGTERM, _handle_stop)

    poll = max(1, settings.worker_poll_interval_seconds)
    sched_interval = max(10, settings.scheduler_interval_seconds)
    last_sched = 0.0

    logger.info("ViralClip AI standalone worker started.")
    while _running:
        now = time.monotonic()
        if now - last_sched >= sched_interval:
            try:
                dispatch_due_scheduled_uploads()
            except Exception as exc:
                logger.warning("Scheduler tick error: %s", exc)
            last_sched = now

        did_work = process_next_queued_job()
        if not did_work:
            time.sleep(poll)

    logger.info("Worker stopped cleanly.")
    sys.exit(0)


if __name__ == "__main__":
    main()
