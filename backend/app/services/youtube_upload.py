"""Official YouTube Data API v3 resumable Shorts uploader with quota accounting and retries."""

from __future__ import annotations

import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.logging import logger
from app.core.rate_limit import has_quota_for, record_quota_usage
from app.models.entities import GeneratedClip, UploadJob, YouTubeConnection
from app.services.storage import log_activity
from app.services.youtube_oauth import get_valid_access_token


def build_youtube_description(description: str, hashtags: list[str]) -> str:
    base = (description or "").strip()
    tags = [h if h.startswith("#") else f"#{h}" for h in (hashtags or []) if h.strip()]
    if "#Shorts" not in tags and "#shorts" not in base.lower():
        tags.insert(0, "#Shorts")
    missing = [h for h in tags if h.lower() not in base.lower()]
    if missing:
        base = (base + "\n\n" + " ".join(missing)).strip()
    return base[:5000]


def execute_youtube_upload(
    db: Session,
    upload_job: UploadJob,
    on_progress: Callable[[int, str], None] | None = None,
) -> UploadJob:
    """
    Upload a rendered 9:16 Short directly to the user's connected YouTube channel via
    official YouTube Data API v3 resumable upload.
    Never simulates uploads.
    """
    conn = db.execute(
        select(YouTubeConnection).where(YouTubeConnection.user_id == upload_job.user_id)
    ).scalar_one_or_none()
    if conn is None:
        raise RuntimeError("No YouTube channel is connected. Connect your YouTube account in Settings first.")

    clip = db.get(GeneratedClip, upload_job.clip_id)
    if clip is None or not clip.rendered_path or not Path(clip.rendered_path).exists():
        raise RuntimeError("Rendered vertical Short file is missing. Render the clip before uploading.")

    if not has_quota_for(db, upload_job.user_id, "videos.insert", 1600):
        raise RuntimeError(
            "Insufficient daily YouTube API quota remaining (videos.insert costs ~1,600 units)."
        )

    access_token = get_valid_access_token(db, conn)
    creds = Credentials(token=access_token)
    youtube = build("youtube", "v3", credentials=creds, cache_discovery=False)

    # YouTube requires privacyStatus='private' when setting publishAt for scheduled publishing
    status_body: dict = {"selfDeclaredMadeForKids": False}
    now = datetime.now(UTC)
    if upload_job.publish_at is not None:
        pub_at = upload_job.publish_at
        if pub_at.tzinfo is None:
            pub_at = pub_at.replace(tzinfo=UTC)
        if pub_at > now:
            status_body["privacyStatus"] = "private"
            status_body["publishAt"] = pub_at.strftime("%Y-%m-%dT%H:%M:%SZ")
        else:
            status_body["privacyStatus"] = upload_job.privacy_status
    else:
        status_body["privacyStatus"] = upload_job.privacy_status

    clean_tags = [t.strip().lstrip("#") for t in (upload_job.tags_json or []) if t.strip()][:20]
    body = {
        "snippet": {
            "title": upload_job.title[:100],
            "description": build_youtube_description(upload_job.description, upload_job.hashtags_json or []),
            "tags": clean_tags,
            "categoryId": "22",  # People & Blogs / general creator Shorts default
        },
        "status": status_body,
    }

    upload_job.status = "uploading"
    upload_job.progress_percent = 5
    upload_job.error_message = ""
    db.commit()

    media = MediaFileUpload(
        clip.rendered_path,
        mimetype="video/mp4",
        chunksize=4 * 1024 * 1024,
        resumable=True,
    )
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)

    response = None
    retries = 0
    max_chunk_retries = 4

    while response is None:
        try:
            status_chunk, response = request.next_chunk()
            if status_chunk is not None:
                pct = int(min(95, max(10, round(status_chunk.progress() * 100))))
                upload_job.progress_percent = pct
                db.commit()
                if on_progress:
                    on_progress(pct, f"Uploading to YouTube ({pct}%)...")
        except HttpError as exc:
            if exc.resp.status in (500, 502, 503, 504) and retries < max_chunk_retries:
                retries += 1
                backoff = min(16, 2 ** retries)
                logger.warning("Transient YouTube HTTP %s, retrying chunk in %ss...", exc.resp.status, backoff)
                time.sleep(backoff)
                continue
            upload_job.status = "failed"
            upload_job.retry_count += 1
            upload_job.error_message = f"YouTube API HTTP {exc.resp.status}: {str(exc)[:400]}"
            db.commit()
            raise RuntimeError(upload_job.error_message) from exc

    record_quota_usage(db, upload_job.user_id, "videos.insert", 1600)

    yt_video_id = str(response.get("id", ""))
    upload_job.youtube_video_id = yt_video_id
    upload_job.youtube_url = f"https://youtube.com/shorts/{yt_video_id}" if yt_video_id else ""
    upload_job.status = "uploaded"
    upload_job.progress_percent = 100
    upload_job.uploaded_at = datetime.now(UTC)
    upload_job.error_message = ""
    db.commit()
    db.refresh(upload_job)

    log_activity(
        db,
        user_id=upload_job.user_id,
        action="youtube.uploaded",
        level="success",
        entity_type="upload_job",
        entity_id=upload_job.id,
        message=f"Uploaded Short '{upload_job.title}' ({upload_job.privacy_status}) to YouTube.",
    )
    return upload_job
