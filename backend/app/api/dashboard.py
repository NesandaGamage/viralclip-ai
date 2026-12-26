"""Dashboard aggregate metrics and recent activity (100% real database records)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.entities import (
    ActivityLog,
    BackgroundJob,
    ClipAnalyticsSnapshot,
    DiscoveredVideo,
    GeneratedClip,
    SourceVideo,
    UploadJob,
    User,
)
from app.schemas.analytics import ActivityLogResponse, DashboardSummaryResponse

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("/summary", response_model=DashboardSummaryResponse)
def dashboard_summary(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DashboardSummaryResponse:
    week_ago = datetime.now(UTC) - timedelta(days=7)

    discovered_week = int(
        db.execute(
            select(func.count(DiscoveredVideo.id)).where(
                DiscoveredVideo.user_id == user.id,
                DiscoveredVideo.discovered_at >= week_ago,
            )
        ).scalar_one()
        or 0
    )
    videos_total = int(
        db.execute(select(func.count(SourceVideo.id)).where(SourceVideo.user_id == user.id)).scalar_one() or 0
    )
    videos_analyzed = int(
        db.execute(
            select(func.count(SourceVideo.id)).where(
                SourceVideo.user_id == user.id,
                SourceVideo.status.in_(["analyzed", "ready"]),
            )
        ).scalar_one()
        or 0
    )
    clips_generated = int(
        db.execute(select(func.count(GeneratedClip.id)).where(GeneratedClip.user_id == user.id)).scalar_one() or 0
    )
    clips_rendered = int(
        db.execute(
            select(func.count(GeneratedClip.id)).where(
                GeneratedClip.user_id == user.id,
                GeneratedClip.render_status == "rendered",
            )
        ).scalar_one()
        or 0
    )
    clips_approved = int(
        db.execute(
            select(func.count(GeneratedClip.id)).where(
                GeneratedClip.user_id == user.id,
                GeneratedClip.is_approved.is_(True),
            )
        ).scalar_one()
        or 0
    )
    shorts_uploaded = int(
        db.execute(
            select(func.count(UploadJob.id)).where(
                UploadJob.user_id == user.id,
                UploadJob.status == "uploaded",
            )
        ).scalar_one()
        or 0
    )
    shorts_failed = int(
        db.execute(
            select(func.count(UploadJob.id)).where(
                UploadJob.user_id == user.id,
                UploadJob.status == "failed",
            )
        ).scalar_one()
        or 0
    )
    scheduled_uploads = int(
        db.execute(
            select(func.count(UploadJob.id)).where(
                UploadJob.user_id == user.id,
                UploadJob.status == "scheduled",
            )
        ).scalar_one()
        or 0
    )
    active_jobs = int(
        db.execute(
            select(func.count(BackgroundJob.id)).where(
                BackgroundJob.user_id == user.id,
                BackgroundJob.status.in_(["queued", "running"]),
            )
        ).scalar_one()
        or 0
    )

    # Latest view snapshot per uploaded Short
    uploaded_ids = db.execute(
        select(UploadJob.id).where(UploadJob.user_id == user.id, UploadJob.status == "uploaded")
    ).scalars().all()
    total_views = 0
    for uid in uploaded_ids:
        latest_views = db.execute(
            select(ClipAnalyticsSnapshot.views)
            .where(ClipAnalyticsSnapshot.upload_job_id == uid)
            .order_by(ClipAnalyticsSnapshot.captured_at.desc())
            .limit(1)
        ).scalar_one_or_none()
        if latest_views:
            total_views += int(latest_views)

    terminal_uploads = shorts_uploaded + shorts_failed
    success_rate = round((shorts_uploaded / terminal_uploads) * 100.0, 1) if terminal_uploads > 0 else 0.0

    activity_rows = db.execute(
        select(ActivityLog)
        .where(ActivityLog.user_id == user.id)
        .order_by(ActivityLog.created_at.desc())
        .limit(20)
    ).scalars().all()

    viral_opportunities = int(
        db.execute(
            select(func.count(DiscoveredVideo.id)).where(
                DiscoveredVideo.user_id == user.id,
                DiscoveredVideo.viral_score >= 70.0,
            )
        ).scalar_one()
        or 0
    )
    clips_awaiting_approval = int(
        db.execute(
            select(func.count(GeneratedClip.id)).where(
                GeneratedClip.user_id == user.id,
                GeneratedClip.is_approved.is_(False),
            )
        ).scalar_one()
        or 0
    )

    return DashboardSummaryResponse(
        videos_discovered_this_week=discovered_week,
        viral_opportunities=viral_opportunities,
        videos_analyzed=videos_analyzed,
        clips_generated=clips_generated,
        clips_awaiting_approval=clips_awaiting_approval,
        shorts_uploaded=shorts_uploaded,
        scheduled_uploads=scheduled_uploads,
        total_views_on_shorts=total_views,
        upload_success_rate=success_rate,
        active_jobs_count=active_jobs,
        recent_activity=[
            ActivityLogResponse(
                id=a.id,
                level=a.level,
                action=a.action,
                message=a.message,
                entity_type=a.entity_type,
                entity_id=a.entity_id,
                created_at=a.created_at,
            )
            for a in activity_rows
        ],
        workflow_counts={
            "discover": discovered_week,
            "analyse": videos_analyzed,
            "select": videos_total,
            "generate": clips_generated,
            "caption": clips_generated,
            "optimise": clips_generated,
            "preview": clips_rendered,
            "publish": shorts_uploaded + scheduled_uploads,
            "track": len(uploaded_ids),
            "approved": clips_approved,
        },
    )
