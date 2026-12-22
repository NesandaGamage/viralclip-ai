"""FastAPI entrypoint for ViralClip AI with security headers, rate limiting, and optional embedded worker."""

from __future__ import annotations

import threading
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import analytics, auth, clips, dashboard, discovery, health, jobs, videos, youtube
from app.core.config import get_settings
from app.core.database import init_db
from app.core.logging import logger, setup_logging
from app.core.rate_limit import api_rate_limiter
from app.services.job_queue import process_next_queued_job
from app.services.scheduler import dispatch_due_scheduled_uploads

_stop_event = threading.Event()


def _embedded_worker_loop() -> None:
    settings = get_settings()
    poll = max(1, settings.worker_poll_interval_seconds)
    sched_interval = max(10, settings.scheduler_interval_seconds)
    last_sched = 0.0

    logger.info("Embedded background worker started (poll=%ss, scheduler=%ss)", poll, sched_interval)
    while not _stop_event.is_set():
        now = time.monotonic()
        if now - last_sched >= sched_interval:
            try:
                dispatch_due_scheduled_uploads()
            except Exception as exc:
                logger.warning("Scheduler tick error: %s", exc)
            last_sched = now
        try:
            did_work = process_next_queued_job()
        except Exception as exc:
            logger.error("Worker tick error: %s", exc)
            did_work = False
        if not did_work:
            _stop_event.wait(timeout=poll)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    setup_logging(debug=settings.app_debug)
    init_db()
    logger.info("ViralClip AI initialized (env=%s)", settings.app_env)

    worker_thread: threading.Thread | None = None
    if settings.run_embedded_worker and settings.app_env != "test":
        _stop_event.clear()
        worker_thread = threading.Thread(target=_embedded_worker_loop, daemon=True, name="viralclip-worker")
        worker_thread.start()

    try:
        yield
    finally:
        _stop_event.set()
        if worker_thread is not None:
            worker_thread.join(timeout=3.0)


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="ViralClip AI API",
        version="1.0.0",
        description="Automated YouTube Shorts discovery, analysis, clipping, captioning, and publishing API.",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def security_and_rate_limit(request: Request, call_next):
        if settings.app_env != "test":
            client_ip = request.client.host if request.client else "unknown"
            if not api_rate_limiter.allow(client_ip):
                return JSONResponse(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    content={"detail": "Rate limit exceeded. Please slow down."},
                )
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return response

    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(dashboard.router)
    app.include_router(discovery.router)
    app.include_router(videos.router)
    app.include_router(clips.router)
    app.include_router(youtube.router)
    app.include_router(jobs.router)
    app.include_router(analytics.router)
    return app


app = create_app()
