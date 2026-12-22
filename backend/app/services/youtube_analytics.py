"""Fetch real Shorts analytics from YouTube Data API v3 and update scoring feedback weights."""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.rate_limit import has_quota_for, record_quota_usage
from app.models.entities import (
    DEFAULT_SCORING_WEIGHTS,
    ClipAnalyticsSnapshot,
    GeneratedClip,
    UploadJob,
    User,
    YouTubeConnection,
)
from app.services.storage import log_activity
from app.services.youtube_oauth import get_valid_access_token

YOUTUBE_VIDEOS_URL = "https://www.googleapis.com/youtube/v3/videos"


def sync_uploaded_shorts_analytics(db: Session, user_id: str) -> dict:
    """Pull live views, likes, and comments for all uploaded Shorts using YouTube Data API v3."""
    conn = db.execute(
        select(YouTubeConnection).where(YouTubeConnection.user_id == user_id)
    ).scalar_one_or_none()
    if conn is None:
        raise RuntimeError("Connect your YouTube channel before syncing live Shorts analytics.")

    uploaded = db.execute(
        select(UploadJob).where(
            UploadJob.user_id == user_id,
            UploadJob.status == "uploaded",
            UploadJob.youtube_video_id != "",
        )
    ).scalars().all()

    if not uploaded:
        return {"synced_count": 0, "message": "No uploaded Shorts found to sync."}

    if not has_quota_for(db, user_id, "videos.list", 1):
        raise RuntimeError("Insufficient daily YouTube API quota to refresh analytics.")

    access_token = get_valid_access_token(db, conn)
    by_yt_id = {u.youtube_video_id: u for u in uploaded}
    ids = list(by_yt_id.keys())
    now = datetime.now(UTC)
    synced = 0

    with httpx.Client(timeout=20.0) as client:
        for i in range(0, len(ids), 50):
            batch = ids[i : i + 50]
            resp = client.get(
                YOUTUBE_VIDEOS_URL,
                params={"part": "statistics", "id": ",".join(batch)},
                headers={"Authorization": f"Bearer {access_token}"},
            )
            if resp.status_code != 200:
                raise RuntimeError(f"YouTube analytics fetch failed (HTTP {resp.status_code}).")
            record_quota_usage(db, user_id, "videos.list", 1)

            for item in resp.json().get("items") or []:
                yt_id = item.get("id", "")
                job = by_yt_id.get(yt_id)
                if not job:
                    continue
                stats = item.get("statistics") or {}
                views = int(stats.get("viewCount") or 0)
                likes = int(stats.get("likeCount") or 0)
                comments = int(stats.get("commentCount") or 0)
                eng_rate = round(((likes + comments * 2.0) / views) * 100.0, 3) if views > 0 else 0.0

                db.add(
                    ClipAnalyticsSnapshot(
                        user_id=user_id,
                        upload_job_id=job.id,
                        youtube_video_id=yt_id,
                        views=views,
                        likes=likes,
                        comments=comments,
                        engagement_rate=eng_rate,
                        captured_at=now,
                    )
                )
                synced += 1

    db.commit()
    recompute_feedback_weights(db, user_id)

    log_activity(
        db,
        user_id=user_id,
        action="analytics.synced",
        level="success",
        message=f"Synced live YouTube metrics for {synced} uploaded Short(s).",
    )
    return {"synced_count": synced, "captured_at": now.isoformat()}


def recompute_feedback_weights(db: Session, user_id: str) -> dict[str, float]:
    """
    Use observed Shorts engagement to gently calibrate clip selection weights.
    Requires at least 3 uploaded Shorts with views before adjusting from defaults.
    """
    user = db.get(User, user_id)
    if user is None:
        return dict(DEFAULT_SCORING_WEIGHTS)

    jobs = db.execute(
        select(UploadJob).where(UploadJob.user_id == user_id, UploadJob.status == "uploaded")
    ).scalars().all()

    paired: list[tuple[GeneratedClip, ClipAnalyticsSnapshot]] = []
    for job in jobs:
        snap = db.execute(
            select(ClipAnalyticsSnapshot)
            .where(ClipAnalyticsSnapshot.upload_job_id == job.id)
            .order_by(ClipAnalyticsSnapshot.captured_at.desc())
            .limit(1)
        ).scalar_one_or_none()
        clip = db.get(GeneratedClip, job.clip_id)
        if snap and clip and snap.views > 0:
            paired.append((clip, snap))

    if len(paired) < 3:
        return dict(user.scoring_weights_json or DEFAULT_SCORING_WEIGHTS)

    avg_eng = sum(s.engagement_rate for _, s in paired) / len(paired)
    high_hook_eng = [s.engagement_rate for c, s in paired if c.hook_score >= 75]
    high_ret_eng = [s.engagement_rate for c, s in paired if c.retention_score >= 75]

    weights = dict(DEFAULT_SCORING_WEIGHTS)
    if high_hook_eng and (sum(high_hook_eng) / len(high_hook_eng)) > avg_eng:
        weights["hook_strength"] += 0.06
    if high_ret_eng and (sum(high_ret_eng) / len(high_ret_eng)) > avg_eng:
        weights["story_completeness"] += 0.05

    total = sum(weights.values())
    normalized = {k: round(v / total, 3) for k, v in weights.items()}
    user.scoring_weights_json = normalized
    db.commit()
    return normalized


def build_analytics_overview(db: Session, user_id: str) -> dict:
    user = db.get(User, user_id)
    jobs = db.execute(
        select(UploadJob).where(UploadJob.user_id == user_id).order_by(UploadJob.created_at.desc())
    ).scalars().all()

    uploaded_jobs = [j for j in jobs if j.status == "uploaded"]
    failed_jobs = [j for j in jobs if j.status == "failed"]
    terminal_count = len(uploaded_jobs) + len(failed_jobs)
    success_rate = round((len(uploaded_jobs) / terminal_count) * 100.0, 1) if terminal_count > 0 else 0.0

    shorts: list[dict] = []
    preset_totals: dict[str, dict[str, float]] = defaultdict(lambda: {"views": 0.0, "count": 0.0})
    total_views = 0
    total_likes = 0
    total_comments = 0
    eng_rates: list[float] = []

    for job in uploaded_jobs:
        clip = db.get(GeneratedClip, job.clip_id)
        snap = db.execute(
            select(ClipAnalyticsSnapshot)
            .where(ClipAnalyticsSnapshot.upload_job_id == job.id)
            .order_by(ClipAnalyticsSnapshot.captured_at.desc())
            .limit(1)
        ).scalar_one_or_none()
        views = snap.views if snap else 0
        likes = snap.likes if snap else 0
        comments = snap.comments if snap else 0
        eng = snap.engagement_rate if snap else 0.0
        preset = clip.caption_preset if clip else "modern"

        total_views += views
        total_likes += likes
        total_comments += comments
        if snap and views > 0:
            eng_rates.append(eng)

        preset_totals[preset]["views"] += views
        preset_totals[preset]["count"] += 1

        shorts.append(
            {
                "upload_job_id": job.id,
                "clip_id": job.clip_id,
                "youtube_video_id": job.youtube_video_id,
                "youtube_url": job.youtube_url,
                "title": job.title,
                "privacy_status": job.privacy_status,
                "caption_preset": preset,
                "duration_seconds": clip.duration_seconds if clip else 0.0,
                "viral_score_predicted": clip.viral_score if clip else 0.0,
                "views": views,
                "likes": likes,
                "comments": comments,
                "engagement_rate": eng,
                "uploaded_at": job.uploaded_at,
                "last_captured_at": snap.captured_at if snap else None,
            }
        )

    views_by_preset = [
        {"preset": k, "views": int(v["views"]), "shorts_count": int(v["count"])}
        for k, v in sorted(preset_totals.items())
    ]

    note = (
        "Scoring weights are automatically tuned from your live Shorts engagement once 3+ Shorts have recorded views."
        if len([s for s in shorts if s["views"] > 0]) < 3
        else "Scoring weights have been updated using your live Shorts performance snapshots."
    )

    return {
        "total_uploaded": len(uploaded_jobs),
        "total_failed": len(failed_jobs),
        "upload_success_rate": success_rate,
        "total_views": total_views,
        "total_likes": total_likes,
        "total_comments": total_comments,
        "avg_engagement_rate": round(sum(eng_rates) / len(eng_rates), 2) if eng_rates else 0.0,
        "shorts": shorts,
        "views_by_preset": views_by_preset,
        "score_weights": dict(user.scoring_weights_json or DEFAULT_SCORING_WEIGHTS) if user else dict(DEFAULT_SCORING_WEIGHTS),
        "feedback_note": note,
    }
