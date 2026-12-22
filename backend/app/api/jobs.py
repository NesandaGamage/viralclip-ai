"""Background job monitoring, retry, and cancellation routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.entities import BackgroundJob, User
from app.schemas.videos import BackgroundJobResponse

router = APIRouter(prefix="/api/jobs", tags=["jobs"])


def _serialize(job: BackgroundJob) -> BackgroundJobResponse:
    return BackgroundJobResponse(
        id=job.id,
        job_type=job.job_type,
        entity_type=job.entity_type,
        entity_id=job.entity_id,
        status=job.status,
        progress_percent=job.progress_percent,
        step_message=job.step_message,
        attempt_count=job.attempt_count,
        max_attempts=job.max_attempts,
        error_message=job.error_message,
        created_at=job.created_at,
        started_at=job.started_at,
        finished_at=job.finished_at,
    )


@router.get("", response_model=list[BackgroundJobResponse])
def list_jobs(
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=40, ge=1, le=200),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[BackgroundJobResponse]:
    stmt = select(BackgroundJob).where(BackgroundJob.user_id == user.id)
    if status_filter:
        stmt = stmt.where(BackgroundJob.status == status_filter)
    stmt = stmt.order_by(BackgroundJob.created_at.desc()).limit(limit)
    rows = db.execute(stmt).scalars().all()
    return [_serialize(r) for r in rows]


@router.get("/{job_id}", response_model=BackgroundJobResponse)
def get_job(
    job_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BackgroundJobResponse:
    job = db.get(BackgroundJob, job_id)
    if job is None or job.user_id != user.id:
        raise HTTPException(status_code=404, detail="Job not found.")
    return _serialize(job)


@router.post("/{job_id}/retry", response_model=BackgroundJobResponse)
def retry_job(
    job_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BackgroundJobResponse:
    job = db.get(BackgroundJob, job_id)
    if job is None or job.user_id != user.id:
        raise HTTPException(status_code=404, detail="Job not found.")
    if job.status not in ("failed", "canceled"):
        raise HTTPException(status_code=400, detail="Only failed or canceled jobs can be retried.")
    job.status = "queued"
    job.progress_percent = 0
    job.error_message = ""
    job.step_message = "Re-queued by user"
    job.finished_at = None
    db.commit()
    db.refresh(job)
    return _serialize(job)


@router.post("/{job_id}/cancel", response_model=BackgroundJobResponse)
def cancel_job(
    job_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BackgroundJobResponse:
    job = db.get(BackgroundJob, job_id)
    if job is None or job.user_id != user.id:
        raise HTTPException(status_code=404, detail="Job not found.")
    if job.status not in ("queued", "running"):
        raise HTTPException(status_code=400, detail="Job is already finished.")
    job.status = "canceled"
    job.step_message = "Canceled by user"
    db.commit()
    db.refresh(job)
    return _serialize(job)
