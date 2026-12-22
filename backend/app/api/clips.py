"""Generated clip management, caption editing, subtitle export, metadata updates, and vertical rendering."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse, PlainTextResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_current_user_media
from app.core.database import get_db
from app.models.entities import GeneratedClip, SourceVideo, User
from app.schemas.clips import (
    ClipCaptionUpdateRequest,
    ClipMetadataUpdateRequest,
    ClipRenderRequest,
    GeneratedClipResponse,
)
from app.schemas.videos import BackgroundJobResponse
from app.services.caption_service import (
    build_clip_captions,
    get_preset_style,
    render_ass_subtitles,
    render_srt_subtitles,
    render_vtt_subtitles,
)
from app.services.job_queue import enqueue_job
from app.services.metadata_service import generate_clip_metadata
from app.services.storage import log_activity, remove_file_safe, validate_media_path

router = APIRouter(prefix="/api/clips", tags=["clips"])


def _serialize_clip(clip: GeneratedClip, source_title: str = "") -> GeneratedClipResponse:
    return GeneratedClipResponse(
        id=clip.id,
        source_video_id=clip.source_video_id,
        source_video_title=source_title,
        title=clip.title,
        start_seconds=clip.start_seconds,
        end_seconds=clip.end_seconds,
        duration_seconds=clip.duration_seconds,
        hook_text=clip.hook_text,
        hook_score=clip.hook_score,
        retention_score=clip.retention_score,
        viral_score=clip.viral_score,
        score_engine=clip.score_engine,
        rationale=clip.rationale,
        story_complete=clip.story_complete,
        has_thumbnail=bool(clip.thumbnail_path and Path(clip.thumbnail_path).exists()),
        is_rendered=bool(clip.rendered_path and Path(clip.rendered_path).exists()),
        render_status=clip.render_status,
        render_error=clip.render_error,
        width=clip.width,
        height=clip.height,
        crop_mode=clip.crop_mode,
        caption_preset=clip.caption_preset,
        caption_style=clip.caption_style_json or get_preset_style(clip.caption_preset),
        captions=clip.captions_json or [],
        youtube_title=clip.youtube_title,
        youtube_description=clip.youtube_description,
        hashtags=clip.hashtags_json or [],
        tags=clip.tags_json or [],
        pinned_comment=clip.pinned_comment,
        metadata_engine=clip.metadata_engine,
        is_approved=clip.is_approved,
        created_at=clip.created_at,
        updated_at=clip.updated_at,
    )


@router.get("", response_model=list[GeneratedClipResponse])
def list_clips(
    source_video_id: str | None = Query(default=None),
    render_status: str | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[GeneratedClipResponse]:
    stmt = select(GeneratedClip).where(GeneratedClip.user_id == user.id)
    if source_video_id:
        stmt = stmt.where(GeneratedClip.source_video_id == source_video_id)
    if render_status:
        stmt = stmt.where(GeneratedClip.render_status == render_status)
    stmt = stmt.order_by(GeneratedClip.viral_score.desc(), GeneratedClip.created_at.desc())
    clips = db.execute(stmt).scalars().all()

    source_titles = {
        sv.id: sv.title
        for sv in db.execute(select(SourceVideo).where(SourceVideo.user_id == user.id)).scalars().all()
    }
    return [_serialize_clip(c, source_titles.get(c.source_video_id, "")) for c in clips]


@router.get("/{clip_id}", response_model=GeneratedClipResponse)
def get_clip(
    clip_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GeneratedClipResponse:
    clip = db.get(GeneratedClip, clip_id)
    if clip is None or clip.user_id != user.id:
        raise HTTPException(status_code=404, detail="Clip not found.")
    source = db.get(SourceVideo, clip.source_video_id)
    return _serialize_clip(clip, source.title if source else "")


@router.put("/{clip_id}/captions", response_model=GeneratedClipResponse)
def update_clip_captions(
    clip_id: str,
    payload: ClipCaptionUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GeneratedClipResponse:
    clip = db.get(GeneratedClip, clip_id)
    if clip is None or clip.user_id != user.id:
        raise HTTPException(status_code=404, detail="Clip not found.")
    clip.caption_preset = payload.caption_preset
    clip.caption_style_json = payload.caption_style.model_dump()
    clip.captions_json = [seg.model_dump() for seg in payload.captions]
    db.commit()
    db.refresh(clip)
    source = db.get(SourceVideo, clip.source_video_id)
    log_activity(db, user.id, "clip.captions_updated", f"Updated captions ({clip.caption_preset}) for '{clip.title}'.", entity_type="generated_clip", entity_id=clip.id)
    return _serialize_clip(clip, source.title if source else "")


@router.put("/{clip_id}/metadata", response_model=GeneratedClipResponse)
def update_clip_metadata(
    clip_id: str,
    payload: ClipMetadataUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GeneratedClipResponse:
    clip = db.get(GeneratedClip, clip_id)
    if clip is None or clip.user_id != user.id:
        raise HTTPException(status_code=404, detail="Clip not found.")
    clip.youtube_title = payload.youtube_title.strip()[:100]
    clip.youtube_description = payload.youtube_description.strip()[:5000]
    clip.hashtags_json = [h.strip() if h.strip().startswith("#") else f"#{h.strip()}" for h in payload.hashtags if h.strip()][:10]
    clip.tags_json = [t.strip().lstrip("#") for t in payload.tags if t.strip()][:20]
    clip.pinned_comment = payload.pinned_comment.strip()[:1000]
    db.commit()
    db.refresh(clip)
    source = db.get(SourceVideo, clip.source_video_id)
    return _serialize_clip(clip, source.title if source else "")


@router.post("/{clip_id}/regenerate-metadata", response_model=GeneratedClipResponse)
def regenerate_metadata(
    clip_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GeneratedClipResponse:
    clip = db.get(GeneratedClip, clip_id)
    if clip is None or clip.user_id != user.id:
        raise HTTPException(status_code=404, detail="Clip not found.")
    source = db.get(SourceVideo, clip.source_video_id)
    snippet = " ".join(c.get("text", "") for c in (clip.captions_json or []))
    meta = generate_clip_metadata(
        clip_title=clip.title,
        hook_text=clip.hook_text,
        transcript_snippet=snippet,
        source_title=source.title if source else clip.title,
    )
    clip.youtube_title = meta["youtube_title"]
    clip.youtube_description = meta["youtube_description"]
    clip.hashtags_json = meta["hashtags"]
    clip.tags_json = meta["tags"]
    clip.pinned_comment = meta["pinned_comment"]
    clip.metadata_engine = meta["metadata_engine"]
    db.commit()
    db.refresh(clip)
    return _serialize_clip(clip, source.title if source else "")


@router.post("/{clip_id}/approve", response_model=GeneratedClipResponse)
def toggle_approve(
    clip_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GeneratedClipResponse:
    clip = db.get(GeneratedClip, clip_id)
    if clip is None or clip.user_id != user.id:
        raise HTTPException(status_code=404, detail="Clip not found.")
    clip.is_approved = not clip.is_approved
    db.commit()
    db.refresh(clip)
    source = db.get(SourceVideo, clip.source_video_id)
    return _serialize_clip(clip, source.title if source else "")


@router.post("/{clip_id}/render", response_model=BackgroundJobResponse, status_code=status.HTTP_202_ACCEPTED)
def render_clip(
    clip_id: str,
    payload: ClipRenderRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BackgroundJobResponse:
    clip = db.get(GeneratedClip, clip_id)
    if clip is None or clip.user_id != user.id:
        raise HTTPException(status_code=404, detail="Clip not found.")
    source = db.get(SourceVideo, clip.source_video_id)
    if source is None or not source.rights_confirmed:
        raise HTTPException(status_code=403, detail="Rights confirmation required before rendering clips.")

    # Allow fine-tuning start/end timestamps before render
    if payload.start_seconds is not None or payload.end_seconds is not None:
        new_start = payload.start_seconds if payload.start_seconds is not None else clip.start_seconds
        new_end = payload.end_seconds if payload.end_seconds is not None else clip.end_seconds
        if source.duration_seconds > 0:
            new_end = min(source.duration_seconds, new_end)
        dur = new_end - new_start
        if dur < 5.0 or dur > 60.0:
            raise HTTPException(status_code=400, detail="Clip duration must be between 5 and 60 seconds.")
        clip.start_seconds = round(new_start, 2)
        clip.end_seconds = round(new_end, 2)
        clip.duration_seconds = round(dur, 2)
        style = clip.caption_style_json or get_preset_style(clip.caption_preset)
        if source.transcript_json:
            clip.captions_json = build_clip_captions(
                source.transcript_json,
                clip_start=clip.start_seconds,
                clip_end=clip.end_seconds,
                max_words_per_line=int(style.get("max_words_per_line", 4)),
            )

    if payload.caption_preset is not None:
        clip.caption_preset = payload.caption_preset
        clip.caption_style_json = get_preset_style(payload.caption_preset)

    clip.crop_mode = payload.crop_mode
    clip.render_status = "queued"
    clip.render_error = ""
    db.commit()

    job = enqueue_job(
        db,
        user_id=user.id,
        job_type="render_clip",
        entity_type="generated_clip",
        entity_id=clip.id,
        payload={"crop_mode": payload.crop_mode, "burn_captions": payload.burn_captions},
        step_message=f"Queued 1080×1920 vertical render for '{clip.title[:40]}'",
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


@router.get("/{clip_id}/export-subtitles")
def export_subtitles(
    clip_id: str,
    fmt: str = Query(default="srt", pattern="^(srt|vtt|ass)$"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PlainTextResponse:
    clip = db.get(GeneratedClip, clip_id)
    if clip is None or clip.user_id != user.id:
        raise HTTPException(status_code=404, detail="Clip not found.")
    style = clip.caption_style_json or get_preset_style(clip.caption_preset)
    captions = clip.captions_json or []

    if fmt == "ass":
        content = render_ass_subtitles(captions, style)
        media_type = "text/plain; charset=utf-8"
    elif fmt == "vtt":
        content = render_vtt_subtitles(captions, uppercase=bool(style.get("uppercase", False)))
        media_type = "text/vtt; charset=utf-8"
    else:
        content = render_srt_subtitles(captions, uppercase=bool(style.get("uppercase", False)))
        media_type = "application/x-subrip; charset=utf-8"

    return PlainTextResponse(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="clip-{clip.id[:8]}.{fmt}"'},
    )


@router.get("/{clip_id}/stream")
def stream_rendered_clip(
    clip_id: str,
    user: User = Depends(get_current_user_media),
    db: Session = Depends(get_db),
) -> FileResponse:
    clip = db.get(GeneratedClip, clip_id)
    if clip is None or clip.user_id != user.id:
        raise HTTPException(status_code=404, detail="Clip not found.")
    path = validate_media_path(clip.rendered_path)
    return FileResponse(path, media_type="video/mp4")


@router.get("/{clip_id}/thumbnail")
def get_clip_thumbnail(
    clip_id: str,
    user: User = Depends(get_current_user_media),
    db: Session = Depends(get_db),
) -> FileResponse:
    clip = db.get(GeneratedClip, clip_id)
    if clip is None or clip.user_id != user.id:
        raise HTTPException(status_code=404, detail="Clip not found.")
    path = validate_media_path(clip.thumbnail_path)
    return FileResponse(path, media_type="image/jpeg")


@router.delete("/{clip_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_clip(
    clip_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    clip = db.get(GeneratedClip, clip_id)
    if clip is None or clip.user_id != user.id:
        raise HTTPException(status_code=404, detail="Clip not found.")
    remove_file_safe(clip.rendered_path)
    remove_file_safe(clip.thumbnail_path)
    db.delete(clip)
    db.commit()
