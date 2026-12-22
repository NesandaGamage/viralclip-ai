"""DB-backed background job queue processor with progress updates, retries, and auto-publish support."""

from __future__ import annotations

import traceback
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.logging import logger
from app.models.entities import BackgroundJob, GeneratedClip, SourceVideo, UploadJob, User
from app.services.ai_analyzer import analyze_transcript_for_clips
from app.services.caption_service import build_clip_captions, get_preset_style
from app.services.metadata_service import generate_clip_metadata
from app.services.scene_detector import detect_scene_cuts
from app.services.storage import log_activity
from app.services.video_processor import render_vertical_short
from app.services.whisper_service import transcribe_video
from app.services.youtube_analytics import sync_uploaded_shorts_analytics
from app.services.youtube_upload import execute_youtube_upload


def enqueue_job(
    db: Session,
    *,
    user_id: str,
    job_type: str,
    entity_type: str,
    entity_id: str,
    payload: dict | None = None,
    step_message: str = "Queued",
) -> BackgroundJob:
    settings = get_settings()
    job = BackgroundJob(
        user_id=user_id,
        job_type=job_type,
        entity_type=entity_type,
        entity_id=entity_id,
        payload_json=payload or {},
        status="queued",
        progress_percent=0,
        step_message=step_message,
        max_attempts=settings.worker_max_retries,
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


def _update_progress(db: Session, job: BackgroundJob, percent: int, message: str) -> None:
    job.progress_percent = max(0, min(100, percent))
    job.step_message = message[:500]
    db.commit()


def _handle_transcribe_analyze(db: Session, job: BackgroundJob) -> None:
    video = db.get(SourceVideo, job.entity_id)
    if video is None:
        raise RuntimeError("Source video record not found.")
    if not video.rights_confirmed:
        raise RuntimeError("Copyright & permissions confirmation is required before processing.")
    if not Path(video.storage_path).exists():
        raise RuntimeError("Source video file is missing from storage.")

    user = db.get(User, video.user_id)
    payload = job.payload_json or {}
    language = payload.get("language")
    max_clips = int(payload.get("max_clips", 8))
    min_clip_seconds = int(payload.get("min_clip_seconds", 15))
    max_clip_seconds = int(payload.get("max_clip_seconds", 60))
    caption_preset = payload.get("caption_preset") or (user.default_caption_preset if user else "modern")
    auto_render = bool(payload.get("auto_render", False))

    video.status = "transcribing"
    video.error_message = ""
    db.commit()
    _update_progress(db, job, 10, "Extracting audio and running Whisper transcription...")

    if video.has_audio:
        segments, full_text, whisper_engine = transcribe_video(video.storage_path, language=language)
        video.transcript_json = segments
        video.transcript_text = full_text
        video.whisper_engine = whisper_engine
        db.commit()
    else:
        segments = []
        video.transcript_json = []
        video.transcript_text = ""
        video.whisper_engine = "no_audio_track"
        db.commit()

    _update_progress(db, job, 45, "Detecting visual scene transitions with OpenCV...")
    video.status = "analyzing"
    db.commit()
    scene_cuts = detect_scene_cuts(video.storage_path)
    video.scene_cuts_json = scene_cuts
    db.commit()

    _update_progress(db, job, 65, "Identifying hooks, stories, and optimal Shorts boundaries...")
    candidates, summary, analysis_engine = analyze_transcript_for_clips(
        segments=segments,
        scene_cuts=scene_cuts,
        video_duration=video.duration_seconds,
        max_clips=max_clips,
        min_clip_seconds=min_clip_seconds,
        max_clip_seconds=max_clip_seconds,
        scoring_weights=user.scoring_weights_json if user else None,
    )
    video.analysis_json = summary
    video.analysis_engine = analysis_engine
    db.commit()

    _update_progress(db, job, 80, f"Generating metadata & captions for {len(candidates)} candidate clip(s)...")
    style = get_preset_style(caption_preset)

    # Remove previously unrendered candidate clips for clean re-analysis
    existing_candidates = db.execute(
        select(GeneratedClip).where(
            GeneratedClip.source_video_id == video.id,
            GeneratedClip.render_status == "candidate",
        )
    ).scalars().all()
    for old_clip in existing_candidates:
        db.delete(old_clip)
    db.commit()

    created_clips: list[GeneratedClip] = []
    for cand in candidates:
        c_start = float(cand["start_seconds"])
        c_end = float(cand["end_seconds"])
        captions = build_clip_captions(
            segments,
            clip_start=c_start,
            clip_end=c_end,
            max_words_per_line=style["max_words_per_line"],
        )
        snippet_txt = " ".join(c["text"] for c in captions)
        meta = generate_clip_metadata(
            clip_title=cand["title"],
            hook_text=cand["hook_text"],
            transcript_snippet=snippet_txt,
            source_title=video.title,
        )
        clip = GeneratedClip(
            user_id=video.user_id,
            source_video_id=video.id,
            title=cand["title"],
            start_seconds=c_start,
            end_seconds=c_end,
            duration_seconds=round(c_end - c_start, 2),
            hook_text=cand["hook_text"],
            hook_score=cand["hook_score"],
            retention_score=cand["retention_score"],
            viral_score=cand["viral_score"],
            score_engine=analysis_engine,
            rationale=cand["rationale"],
            story_complete=cand["story_complete"],
            caption_preset=caption_preset,
            caption_style_json=style,
            captions_json=captions,
            youtube_title=meta["youtube_title"],
            youtube_description=meta["youtube_description"],
            hashtags_json=meta["hashtags"],
            tags_json=meta["tags"],
            pinned_comment=meta["pinned_comment"],
            metadata_engine=meta["metadata_engine"],
            render_status="candidate",
        )
        db.add(clip)
        created_clips.append(clip)

    video.status = "analyzed" if created_clips else "ready"
    db.commit()

    if auto_render and created_clips:
        for clip in created_clips:
            clip.render_status = "queued"
            enqueue_job(
                db,
                user_id=video.user_id,
                job_type="render_clip",
                entity_type="generated_clip",
                entity_id=clip.id,
                payload={"crop_mode": "auto_track", "burn_captions": True},
                step_message=f"Queued vertical render for '{clip.title[:40]}'",
            )
        db.commit()

    log_activity(
        db,
        user_id=video.user_id,
        action="video.analyzed",
        level="success",
        entity_type="source_video",
        entity_id=video.id,
        message=(
            f"Analyzed '{video.title}' with {video.whisper_engine} + {analysis_engine}: "
            f"found {len(created_clips)} clip candidate(s)."
        ),
    )
    _update_progress(db, job, 100, f"Completed with {len(created_clips)} candidate clip(s).")


def _handle_render_clip(db: Session, job: BackgroundJob) -> None:
    clip = db.get(GeneratedClip, job.entity_id)
    if clip is None:
        raise RuntimeError("Generated clip record not found.")
    source = db.get(SourceVideo, clip.source_video_id)
    if source is None or not Path(source.storage_path).exists():
        raise RuntimeError("Parent source video file is missing.")
    if not source.rights_confirmed:
        raise RuntimeError("Rights confirmation is required before rendering clips.")

    payload = job.payload_json or {}
    crop_mode = payload.get("crop_mode", clip.crop_mode or "auto_track")
    burn_captions = bool(payload.get("burn_captions", True))

    clip.render_status = "rendering"
    clip.render_error = ""
    clip.crop_mode = crop_mode
    db.commit()

    _update_progress(db, job, 20, "Tracking speaker subject & rendering 1080×1920 vertical Short...")
    rendered_path, thumb_path = render_vertical_short(
        source_path=source.storage_path,
        start_seconds=clip.start_seconds,
        end_seconds=clip.end_seconds,
        crop_mode=crop_mode,
        captions=clip.captions_json or [],
        caption_style=clip.caption_style_json or get_preset_style(clip.caption_preset),
        burn_captions=burn_captions,
    )

    clip.rendered_path = str(rendered_path)
    clip.thumbnail_path = str(thumb_path)
    clip.width = 1080
    clip.height = 1920
    clip.render_status = "rendered"
    clip.render_error = ""
    db.commit()

    # Optional auto-publish mode only if user explicitly enabled it & connected YouTube
    user = db.get(User, clip.user_id)
    if user and user.auto_publish_enabled and clip.is_approved:
        existing_upload = db.execute(
            select(UploadJob).where(UploadJob.clip_id == clip.id, UploadJob.status.in_(["pending", "uploading", "uploaded"]))
        ).scalar_one_or_none()
        if existing_upload is None:
            up = UploadJob(
                user_id=clip.user_id,
                clip_id=clip.id,
                title=clip.youtube_title or clip.title[:100],
                description=clip.youtube_description,
                hashtags_json=clip.hashtags_json or ["#Shorts"],
                tags_json=clip.tags_json or [],
                privacy_status=user.default_privacy_status or "private",
                status="pending",
            )
            db.add(up)
            db.commit()
            db.refresh(up)
            enqueue_job(
                db,
                user_id=clip.user_id,
                job_type="upload_youtube",
                entity_type="upload_job",
                entity_id=up.id,
                step_message="Auto-publish queued for YouTube upload",
            )

    log_activity(
        db,
        user_id=clip.user_id,
        action="clip.rendered",
        level="success",
        entity_type="generated_clip",
        entity_id=clip.id,
        message=f"Rendered 1080×1920 Short '{clip.title}' ({clip.duration_seconds:.0f}s, {clip.caption_preset}).",
    )
    _update_progress(db, job, 100, "Vertical 1080×1920 Short rendered and ready.")


def _handle_upload_youtube(db: Session, job: BackgroundJob) -> None:
    upload_job = db.get(UploadJob, job.entity_id)
    if upload_job is None:
        raise RuntimeError("Upload job record not found.")
    if upload_job.status == "canceled":
        _update_progress(db, job, 100, "Upload was canceled.")
        return

    _update_progress(db, job, 10, "Starting official YouTube Data API v3 resumable upload...")

    def progress_cb(pct: int, msg: str) -> None:
        _update_progress(db, job, pct, msg)

    execute_youtube_upload(db, upload_job, on_progress=progress_cb)
    _update_progress(db, job, 100, f"Uploaded to YouTube: {upload_job.youtube_url}")


def _handle_sync_analytics(db: Session, job: BackgroundJob) -> None:
    _update_progress(db, job, 25, "Fetching live Shorts statistics from YouTube Data API v3...")
    result = sync_uploaded_shorts_analytics(db, job.user_id)
    _update_progress(db, job, 100, f"Synced {result.get('synced_count', 0)} Short(s).")


def process_next_queued_job() -> bool:
    """Claim and run a single queued background job. Returns True if a job was processed."""
    db = SessionLocal()
    job: BackgroundJob | None = None
    try:
        job = db.execute(
            select(BackgroundJob)
            .where(BackgroundJob.status == "queued")
            .order_by(BackgroundJob.created_at.asc())
            .limit(1)
        ).scalar_one_or_none()
        if job is None:
            return False

        job.status = "running"
        job.started_at = datetime.now(UTC)
        job.attempt_count += 1
        job.error_message = ""
        db.commit()

        logger.info("Running job %s (%s, entity=%s)", job.id, job.job_type, job.entity_id)
        if job.job_type == "transcribe_analyze":
            _handle_transcribe_analyze(db, job)
        elif job.job_type == "render_clip":
            _handle_render_clip(db, job)
        elif job.job_type == "upload_youtube":
            _handle_upload_youtube(db, job)
        elif job.job_type == "sync_analytics":
            _handle_sync_analytics(db, job)
        else:
            raise RuntimeError(f"Unknown job type: {job.job_type}")

        job.status = "completed"
        job.progress_percent = 100
        job.finished_at = datetime.now(UTC)
        db.commit()
        return True
    except Exception as exc:
        logger.error("Job failed: %s\n%s", exc, traceback.format_exc(limit=5))
        if job is not None:
            db.rollback()
            job = db.get(BackgroundJob, job.id)
            if job is not None:
                job.error_message = str(exc)[:1000]
                if job.entity_type == "source_video":
                    sv = db.get(SourceVideo, job.entity_id)
                    if sv:
                        sv.status = "failed"
                        sv.error_message = str(exc)[:1000]
                elif job.entity_type == "generated_clip":
                    cl = db.get(GeneratedClip, job.entity_id)
                    if cl:
                        cl.render_status = "failed"
                        cl.render_error = str(exc)[:1000]
                elif job.entity_type == "upload_job":
                    uj = db.get(UploadJob, job.entity_id)
                    if uj and uj.status != "canceled":
                        uj.status = "failed"
                        uj.error_message = str(exc)[:1000]

                if job.attempt_count < job.max_attempts and job.job_type in ("upload_youtube", "sync_analytics"):
                    job.status = "queued"
                    job.step_message = f"Retrying ({job.attempt_count}/{job.max_attempts}): {str(exc)[:140]}"
                else:
                    job.status = "failed"
                    job.step_message = f"Failed: {str(exc)[:180]}"
                    job.finished_at = datetime.now(UTC)
                db.commit()
                log_activity(
                    db,
                    user_id=job.user_id,
                    action=f"job.{job.job_type}.failed",
                    level="error",
                    entity_type=job.entity_type,
                    entity_id=job.entity_id,
                    message=str(exc)[:500],
                )
        return True
    finally:
        db.close()
