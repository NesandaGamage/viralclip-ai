"""Scheduler dispatching due scheduled Shorts uploads to the background worker."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select

from app.core.database import SessionLocal
from app.core.logging import logger
from app.models.entities import BackgroundJob, UploadJob
from app.services.job_queue import enqueue_job


def dispatch_due_scheduled_uploads() -> int:
    """Enqueue any scheduled UploadJob records whose publish_at timestamp has passed."""
    db = SessionLocal()
    dispatched = 0
    try:
        now = datetime.now(UTC)
        due_jobs = db.execute(
            select(UploadJob).where(
                UploadJob.status == "scheduled",
                UploadJob.publish_at.is_not(None),
                UploadJob.publish_at <= now,
            )
        ).scalars().all()

        for uj in due_jobs:
            # Ensure we don't duplicate an already-queued background upload job
            existing = db.execute(
                select(BackgroundJob).where(
                    BackgroundJob.job_type == "upload_youtube",
                    BackgroundJob.entity_id == uj.id,
                    BackgroundJob.status.in_(["queued", "running"]),
                )
            ).scalar_one_or_none()
            if existing is None:
                uj.status = "pending"
                db.commit()
                enqueue_job(
                    db,
                    user_id=uj.user_id,
                    job_type="upload_youtube",
                    entity_type="upload_job",
                    entity_id=uj.id,
                    step_message="Scheduled time reached — uploading to YouTube...",
                )
                dispatched += 1
                logger.info("Dispatched scheduled upload %s ('%s')", uj.id, uj.title)
        return dispatched
    finally:
        db.close()
