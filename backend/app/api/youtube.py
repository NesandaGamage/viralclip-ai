"""YouTube OAuth 2.0 connection, direct uploads, and scheduled publishing routes."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.database import get_db
from app.models.entities import GeneratedClip, UploadJob, User, YouTubeConnection
from app.schemas.youtube import (
    CreateUploadRequest,
    UpdateScheduledUploadRequest,
    UploadJobResponse,
    YouTubeConnectionResponse,
)
from app.services.job_queue import enqueue_job
from app.services.storage import log_activity
from app.services.youtube_oauth import (
    SETUP_INSTRUCTIONS,
    complete_oauth_callback,
    create_authorization_url,
    disconnect_youtube,
)

router = APIRouter(prefix="/api/youtube", tags=["youtube"])


def _serialize_upload(u: UploadJob, clip_title: str = "") -> UploadJobResponse:
    return UploadJobResponse(
        id=u.id,
        clip_id=u.clip_id,
        clip_title=clip_title or u.title,
        youtube_video_id=u.youtube_video_id,
        youtube_url=u.youtube_url,
        title=u.title,
        description=u.description,
        tags=u.tags_json or [],
        hashtags=u.hashtags_json or [],
        privacy_status=u.privacy_status,
        publish_at=u.publish_at,
        status=u.status,
        progress_percent=u.progress_percent,
        retry_count=u.retry_count,
        error_message=u.error_message,
        uploaded_at=u.uploaded_at,
        created_at=u.created_at,
        updated_at=u.updated_at,
    )


@router.get("/status", response_model=YouTubeConnectionResponse)
def youtube_status(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> YouTubeConnectionResponse:
    settings = get_settings()
    conn = db.execute(
        select(YouTubeConnection).where(YouTubeConnection.user_id == user.id)
    ).scalar_one_or_none()

    if conn is None:
        return YouTubeConnectionResponse(
            connected=False,
            oauth_configured=settings.is_google_oauth_configured,
            setup_instructions=SETUP_INSTRUCTIONS if not settings.is_google_oauth_configured else "",
        )

    return YouTubeConnectionResponse(
        connected=True,
        oauth_configured=settings.is_google_oauth_configured,
        channel_id=conn.channel_id,
        channel_title=conn.channel_title,
        channel_handle=conn.channel_handle,
        channel_thumbnail_url=conn.channel_thumbnail_url,
        subscriber_count=conn.subscriber_count,
        video_count=conn.video_count,
        scopes=[s for s in (conn.scopes or "").split() if s],
        connected_at=conn.connected_at,
        setup_instructions="",
    )


@router.post("/oauth/start")
def oauth_start(
    redirect_after: str = Query(default="/settings"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    try:
        auth_url = create_authorization_url(db, user_id=user.id, redirect_after=redirect_after)
        return {"authorization_url": auth_url}
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc


@router.get("/oauth/callback")
async def oauth_callback(
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    frontend = get_settings().frontend_url.rstrip("/")
    if error:
        return RedirectResponse(url=f"{frontend}/settings?youtube_error={quote(error)}")
    if not code or not state:
        return RedirectResponse(url=f"{frontend}/settings?youtube_error=missing_oauth_code_or_state")

    try:
        _conn, redirect_after = await complete_oauth_callback(db, code=code, state=state)
        return RedirectResponse(url=f"{frontend}{redirect_after}?youtube_connected=1")
    except Exception as exc:
        return RedirectResponse(url=f"{frontend}/settings?youtube_error={quote(str(exc)[:180])}")


@router.delete("/disconnect")
async def disconnect(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    removed = await disconnect_youtube(db, user.id)
    if not removed:
        raise HTTPException(status_code=404, detail="No YouTube channel is currently connected.")
    return {"disconnected": True}


@router.get("/uploads", response_model=list[UploadJobResponse])
def list_uploads(
    status_filter: str | None = Query(default=None, alias="status"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[UploadJobResponse]:
    stmt = select(UploadJob).where(UploadJob.user_id == user.id)
    if status_filter:
        statuses = [s.strip() for s in status_filter.split(",") if s.strip()]
        stmt = stmt.where(UploadJob.status.in_(statuses))
    stmt = stmt.order_by(UploadJob.created_at.desc())
    rows = db.execute(stmt).scalars().all()
    clip_titles = {
        c.id: c.title
        for c in db.execute(select(GeneratedClip).where(GeneratedClip.user_id == user.id)).scalars().all()
    }
    return [_serialize_upload(r, clip_titles.get(r.clip_id, "")) for r in rows]


@router.post("/uploads", response_model=UploadJobResponse, status_code=status.HTTP_202_ACCEPTED)
def create_upload(
    payload: CreateUploadRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UploadJobResponse:
    conn = db.execute(
        select(YouTubeConnection).where(YouTubeConnection.user_id == user.id)
    ).scalar_one_or_none()
    if conn is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Connect your YouTube channel in Settings before uploading Shorts.",
        )

    clip = db.get(GeneratedClip, payload.clip_id)
    if clip is None or clip.user_id != user.id:
        raise HTTPException(status_code=404, detail="Clip not found.")
    if not clip.rendered_path or not Path(clip.rendered_path).exists():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This clip has not been rendered to 1080×1920 MP4 yet. Render it first.",
        )

    publish_at_utc: datetime | None = None
    if payload.mode == "schedule":
        if payload.publish_at is None:
            raise HTTPException(status_code=400, detail="Choose a scheduled publish date and time.")
        pub = payload.publish_at if payload.publish_at.tzinfo else payload.publish_at.replace(tzinfo=UTC)
        if pub <= datetime.now(UTC):
            raise HTTPException(status_code=400, detail="Scheduled publish time must be in the future.")
        publish_at_utc = pub
        initial_status = "scheduled"
    else:
        initial_status = "pending"

    clean_hashtags = [h.strip() if h.strip().startswith("#") else f"#{h.strip()}" for h in payload.hashtags if h.strip()]
    clean_tags = [t.strip().lstrip("#") for t in payload.tags if t.strip()]

    upload_job = UploadJob(
        user_id=user.id,
        clip_id=clip.id,
        title=payload.title.strip()[:100],
        description=payload.description.strip()[:5000],
        hashtags_json=clean_hashtags[:10],
        tags_json=clean_tags[:20],
        privacy_status=payload.privacy_status,
        publish_at=publish_at_utc,
        status=initial_status,
        progress_percent=0,
    )
    db.add(upload_job)
    db.commit()
    db.refresh(upload_job)

    if initial_status == "pending":
        enqueue_job(
            db,
            user_id=user.id,
            job_type="upload_youtube",
            entity_type="upload_job",
            entity_id=upload_job.id,
            step_message=f"Queued direct YouTube upload for '{upload_job.title[:45]}'",
        )
        log_activity(db, user.id, "upload.queued", f"Queued immediate upload for '{upload_job.title}'.", entity_type="upload_job", entity_id=upload_job.id)
    else:
        log_activity(
            db,
            user.id,
            "upload.scheduled",
            f"Scheduled Short '{upload_job.title}' for {publish_at_utc.strftime('%Y-%m-%d %H:%M UTC')}.",
            entity_type="upload_job",
            entity_id=upload_job.id,
        )

    return _serialize_upload(upload_job, clip.title)


@router.patch("/uploads/{upload_id}", response_model=UploadJobResponse)
def update_scheduled_upload(
    upload_id: str,
    payload: UpdateScheduledUploadRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UploadJobResponse:
    uj = db.get(UploadJob, upload_id)
    if uj is None or uj.user_id != user.id:
        raise HTTPException(status_code=404, detail="Upload job not found.")
    if uj.status not in ("scheduled", "pending", "failed"):
        raise HTTPException(status_code=400, detail=f"Cannot modify upload in status '{uj.status}'.")

    if payload.title is not None:
        uj.title = payload.title.strip()[:100]
    if payload.description is not None:
        uj.description = payload.description.strip()[:5000]
    if payload.privacy_status is not None:
        uj.privacy_status = payload.privacy_status
    if payload.publish_at is not None:
        pub = payload.publish_at if payload.publish_at.tzinfo else payload.publish_at.replace(tzinfo=UTC)
        if pub <= datetime.now(UTC):
            raise HTTPException(status_code=400, detail="Scheduled publish time must be in the future.")
        uj.publish_at = pub
        uj.status = "scheduled"
    db.commit()
    db.refresh(uj)
    clip = db.get(GeneratedClip, uj.clip_id)
    return _serialize_upload(uj, clip.title if clip else "")


@router.post("/uploads/{upload_id}/retry", response_model=UploadJobResponse)
def retry_upload(
    upload_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UploadJobResponse:
    uj = db.get(UploadJob, upload_id)
    if uj is None or uj.user_id != user.id:
        raise HTTPException(status_code=404, detail="Upload job not found.")
    if uj.status not in ("failed", "canceled"):
        raise HTTPException(status_code=400, detail="Only failed or canceled uploads can be retried.")
    uj.status = "pending"
    uj.error_message = ""
    uj.progress_percent = 0
    db.commit()
    enqueue_job(
        db,
        user_id=user.id,
        job_type="upload_youtube",
        entity_type="upload_job",
        entity_id=uj.id,
        step_message=f"Retrying YouTube upload for '{uj.title[:45]}'",
    )
    clip = db.get(GeneratedClip, uj.clip_id)
    return _serialize_upload(uj, clip.title if clip else "")


@router.post("/uploads/{upload_id}/cancel", response_model=UploadJobResponse)
def cancel_upload(
    upload_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UploadJobResponse:
    uj = db.get(UploadJob, upload_id)
    if uj is None or uj.user_id != user.id:
        raise HTTPException(status_code=404, detail="Upload job not found.")
    if uj.status == "uploaded":
        raise HTTPException(status_code=400, detail="Already uploaded to YouTube.")
    uj.status = "canceled"
    db.commit()
    db.refresh(uj)
    clip = db.get(GeneratedClip, uj.clip_id)
    return _serialize_upload(uj, clip.title if clip else "")
