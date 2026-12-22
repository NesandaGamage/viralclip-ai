"""Authorised source video upload, rights confirmation, analysis triggers, and media streaming."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_current_user_media
from app.core.database import get_db
from app.models.entities import GeneratedClip, SourceVideo, User
from app.schemas.videos import (
    AnalyzeVideoRequest,
    BackgroundJobResponse,
    RightsConfirmationRequest,
    SourceVideoResponse,
)
from app.services.job_queue import enqueue_job
from app.services.storage import (
    log_activity,
    remove_file_safe,
    save_upload_file,
    validate_media_path,
)
from app.services.video_processor import extract_thumbnail, probe_video_metadata

router = APIRouter(prefix="/api/videos", tags=["videos"])


def _serialize_video(video: SourceVideo, clip_count: int) -> SourceVideoResponse:
    transcript_segments = video.transcript_json or []
    preview = (video.transcript_text or "")[:360]
    return SourceVideoResponse(
        id=video.id,
        discovered_video_id=video.discovered_video_id,
        title=video.title,
        source_type=video.source_type,
        original_filename=video.original_filename,
        duration_seconds=video.duration_seconds,
        width=video.width,
        height=video.height,
        fps=video.fps,
        file_size_bytes=video.file_size_bytes,
        codec=video.codec,
        has_audio=video.has_audio,
        has_thumbnail=bool(video.thumbnail_path and Path(video.thumbnail_path).exists()),
        rights_confirmed=video.rights_confirmed,
        rights_basis=video.rights_basis,
        rights_notes=video.rights_notes,
        rights_confirmed_at=video.rights_confirmed_at,
        status=video.status,
        error_message=video.error_message,
        transcript_segment_count=len(transcript_segments),
        transcript_preview=preview,
        whisper_engine=video.whisper_engine,
        analysis_engine=video.analysis_engine,
        analysis_summary=video.analysis_json or {},
        scene_cut_count=len(video.scene_cuts_json or []),
        clip_count=clip_count,
        created_at=video.created_at,
        updated_at=video.updated_at,
    )


def _clip_counts(db: Session, user_id: str) -> dict[str, int]:
    rows = db.execute(
        select(GeneratedClip.source_video_id, func.count(GeneratedClip.id))
        .where(GeneratedClip.user_id == user_id)
        .group_by(GeneratedClip.source_video_id)
    ).all()
    return {str(src_id): int(cnt) for src_id, cnt in rows}


@router.get("", response_model=list[SourceVideoResponse])
def list_source_videos(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[SourceVideoResponse]:
    rows = db.execute(
        select(SourceVideo)
        .where(SourceVideo.user_id == user.id)
        .order_by(SourceVideo.created_at.desc())
    ).scalars().all()
    counts = _clip_counts(db, user.id)
    return [_serialize_video(v, counts.get(v.id, 0)) for v in rows]


@router.post("/upload", response_model=SourceVideoResponse, status_code=status.HTTP_201_CREATED)
async def upload_source_video(
    file: UploadFile = File(...),
    title: str = Form(default=""),
    discovered_video_id: str = Form(default=""),
    rights_confirmed: bool = Form(default=False),
    rights_basis: str = Form(default=""),
    rights_notes: str = Form(default=""),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SourceVideoResponse:
    dest_path, size_bytes, original_name = await save_upload_file(file, user.id)
    try:
        meta = probe_video_metadata(str(dest_path))
    except Exception as exc:
        dest_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail=f"Invalid video file: {exc}") from exc

    thumb_path = ""
    try:
        thumb = extract_thumbnail(str(dest_path), timestamp_seconds=min(2.0, meta["duration_seconds"] * 0.15))
        thumb_path = str(thumb)
    except Exception:
        thumb_path = ""

    clean_title = title.strip() or Path(original_name).stem.replace("_", " ").replace("-", " ").title()
    valid_basis = rights_basis if rights_basis in {"owned", "explicit_permission", "creative_commons", "licensed"} else ""
    confirmed = bool(rights_confirmed and valid_basis)

    video = SourceVideo(
        user_id=user.id,
        discovered_video_id=discovered_video_id.strip() or None,
        title=clean_title[:500],
        source_type="upload",
        original_filename=original_name,
        storage_path=str(dest_path),
        thumbnail_path=thumb_path,
        duration_seconds=meta["duration_seconds"],
        width=meta["width"],
        height=meta["height"],
        fps=meta["fps"],
        file_size_bytes=size_bytes,
        codec=meta["codec"],
        has_audio=meta["has_audio"],
        rights_confirmed=confirmed,
        rights_basis=valid_basis if confirmed else "",
        rights_notes=rights_notes.strip()[:1000],
        rights_confirmed_at=datetime.now(UTC) if confirmed else None,
        status="uploaded",
    )
    db.add(video)
    db.commit()
    db.refresh(video)

    log_activity(
        db,
        user_id=user.id,
        action="video.uploaded",
        level="success",
        entity_type="source_video",
        entity_id=video.id,
        message=f"Uploaded authorised source video '{video.title}' ({video.duration_seconds:.1f}s, {video.width}×{video.height}).",
    )
    return _serialize_video(video, 0)


@router.get("/{video_id}", response_model=SourceVideoResponse)
def get_source_video(
    video_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SourceVideoResponse:
    video = db.get(SourceVideo, video_id)
    if video is None or video.user_id != user.id:
        raise HTTPException(status_code=404, detail="Source video not found.")
    count = int(
        db.execute(
            select(func.count(GeneratedClip.id)).where(GeneratedClip.source_video_id == video.id)
        ).scalar_one()
        or 0
    )
    return _serialize_video(video, count)


@router.get("/{video_id}/transcript")
def get_video_transcript(
    video_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    video = db.get(SourceVideo, video_id)
    if video is None or video.user_id != user.id:
        raise HTTPException(status_code=404, detail="Source video not found.")
    return {
        "video_id": video.id,
        "whisper_engine": video.whisper_engine,
        "analysis_engine": video.analysis_engine,
        "segments": video.transcript_json or [],
        "text": video.transcript_text or "",
        "scene_cuts": video.scene_cuts_json or [],
    }


@router.post("/{video_id}/confirm-rights", response_model=SourceVideoResponse)
def confirm_rights(
    video_id: str,
    payload: RightsConfirmationRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SourceVideoResponse:
    video = db.get(SourceVideo, video_id)
    if video is None or video.user_id != user.id:
        raise HTTPException(status_code=404, detail="Source video not found.")
    if not payload.confirmed:
        raise HTTPException(status_code=400, detail="You must explicitly confirm copyright and permissions.")

    video.rights_confirmed = True
    video.rights_basis = payload.rights_basis
    video.rights_notes = payload.rights_notes.strip()
    video.rights_confirmed_at = datetime.now(UTC)
    db.commit()
    db.refresh(video)

    log_activity(
        db,
        user_id=user.id,
        action="rights.confirmed",
        level="info",
        entity_type="source_video",
        entity_id=video.id,
        message=f"Confirmed reuse rights ({payload.rights_basis}) for '{video.title}'.",
    )
    count = int(
        db.execute(select(func.count(GeneratedClip.id)).where(GeneratedClip.source_video_id == video.id)).scalar_one()
        or 0
    )
    return _serialize_video(video, count)


@router.post("/{video_id}/analyze", response_model=BackgroundJobResponse, status_code=status.HTTP_202_ACCEPTED)
def trigger_analyze(
    video_id: str,
    payload: AnalyzeVideoRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BackgroundJobResponse:
    video = db.get(SourceVideo, video_id)
    if video is None or video.user_id != user.id:
        raise HTTPException(status_code=404, detail="Source video not found.")
    if not video.rights_confirmed:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Copyright and permissions confirmation is required before analyzing this video.",
        )

    video.status = "queued"
    video.error_message = ""
    db.commit()

    job = enqueue_job(
        db,
        user_id=user.id,
        job_type="transcribe_analyze",
        entity_type="source_video",
        entity_id=video.id,
        payload=payload.model_dump(),
        step_message=f"Queued Whisper & AI analysis for '{video.title[:50]}'",
    )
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


@router.get("/{video_id}/stream")
def stream_source_video(
    video_id: str,
    user: User = Depends(get_current_user_media),
    db: Session = Depends(get_db),
) -> FileResponse:
    video = db.get(SourceVideo, video_id)
    if video is None or video.user_id != user.id:
        raise HTTPException(status_code=404, detail="Source video not found.")
    path = validate_media_path(video.storage_path)
    return FileResponse(path, media_type="video/mp4")


@router.get("/{video_id}/thumbnail")
def get_source_thumbnail(
    video_id: str,
    user: User = Depends(get_current_user_media),
    db: Session = Depends(get_db),
) -> FileResponse:
    video = db.get(SourceVideo, video_id)
    if video is None or video.user_id != user.id:
        raise HTTPException(status_code=404, detail="Source video not found.")
    path = validate_media_path(video.thumbnail_path)
    return FileResponse(path, media_type="image/jpeg")


@router.delete("/{video_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_source_video(
    video_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    video = db.get(SourceVideo, video_id)
    if video is None or video.user_id != user.id:
        raise HTTPException(status_code=404, detail="Source video not found.")
    clips = db.execute(select(GeneratedClip).where(GeneratedClip.source_video_id == video.id)).scalars().all()
    for clip in clips:
        remove_file_safe(clip.rendered_path)
        remove_file_safe(clip.thumbnail_path)
    remove_file_safe(video.storage_path)
    remove_file_safe(video.thumbnail_path)
    title = video.title
    db.delete(video)
    db.commit()
    log_activity(db, user.id, "video.deleted", f"Deleted source video '{title}' and its generated clips.")
