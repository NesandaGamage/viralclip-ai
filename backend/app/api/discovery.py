"""Weekly YouTube trend discovery endpoints."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.rate_limit import get_daily_quota_usage
from app.models.entities import DiscoveredVideo, User
from app.schemas.discovery import (
    DiscoveredVideoResponse,
    DiscoverySearchRequest,
    DiscoverySearchResponse,
    QuotaStatusResponse,
)
from app.services.youtube_discovery import NICHES, discover_trending_videos

router = APIRouter(prefix="/api/discovery", tags=["discovery"])


def _serialize(row: DiscoveredVideo) -> DiscoveredVideoResponse:
    return DiscoveredVideoResponse(
        id=row.id,
        youtube_video_id=row.youtube_video_id,
        niche=row.niche,
        discovery_mode=row.discovery_mode,
        title=row.title,
        channel_id=row.channel_id,
        channel_title=row.channel_title,
        thumbnail_url=row.thumbnail_url,
        duration_seconds=row.duration_seconds,
        published_at=row.published_at,
        views=row.views,
        likes=row.likes,
        comments=row.comments,
        channel_subscriber_count=row.channel_subscriber_count,
        channel_avg_views=row.channel_avg_views,
        view_velocity_per_hour=row.view_velocity_per_hour,
        engagement_rate=row.engagement_rate,
        relative_performance_ratio=row.relative_performance_ratio,
        viral_score=row.viral_score,
        measured_score_component=row.measured_score_component,
        ai_prediction_component=row.ai_prediction_component,
        score_breakdown=row.score_breakdown_json or {},
        score_explanation=row.score_explanation,
        source_url=row.source_url,
        is_bookmarked=row.is_bookmarked,
        discovered_at=row.discovered_at,
    )


@router.get("/niches")
def list_niches() -> dict:
    return {"niches": [{"id": n["id"], "label": n["label"]} for n in NICHES]}


@router.get("/quota", response_model=QuotaStatusResponse)
def quota_status(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> QuotaStatusResponse:
    return QuotaStatusResponse(**get_daily_quota_usage(db, user_id=None))


@router.get("/videos", response_model=list[DiscoveredVideoResponse])
def list_discovered_videos(
    niche: str | None = Query(default=None),
    bookmarked_only: bool = Query(default=False),
    limit: int = Query(default=50, ge=1, le=200),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[DiscoveredVideoResponse]:
    stmt = select(DiscoveredVideo).where(DiscoveredVideo.user_id == user.id)
    if niche and niche.upper() != "ALL":
        stmt = stmt.where(DiscoveredVideo.niche == niche)
    if bookmarked_only:
        stmt = stmt.where(DiscoveredVideo.is_bookmarked.is_(True))
    stmt = stmt.order_by(DiscoveredVideo.viral_score.desc(), DiscoveredVideo.discovered_at.desc()).limit(limit)
    rows = db.execute(stmt).scalars().all()
    return [_serialize(r) for r in rows]


@router.post("/search", response_model=DiscoverySearchResponse)
async def search_trends(
    payload: DiscoverySearchRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DiscoverySearchResponse:
    try:
        videos, spent, mode = await discover_trending_videos(
            db=db,
            user_id=user.id,
            niche=payload.niche,
            max_results=payload.max_results,
            min_duration_seconds=payload.min_duration_seconds,
            query_override=payload.query_override,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc

    quota = QuotaStatusResponse(**get_daily_quota_usage(db, user_id=None))
    return DiscoverySearchResponse(
        videos=[_serialize(v) for v in videos],
        niche=payload.niche,
        discovery_mode=mode,
        quota_units_consumed=spent,
        quota=quota,
        fetched_at=datetime.now(UTC),
    )


@router.post("/videos/{video_id}/bookmark", response_model=DiscoveredVideoResponse)
def toggle_bookmark(
    video_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DiscoveredVideoResponse:
    row = db.get(DiscoveredVideo, video_id)
    if row is None or row.user_id != user.id:
        raise HTTPException(status_code=404, detail="Discovered video not found.")
    row.is_bookmarked = not row.is_bookmarked
    db.commit()
    db.refresh(row)
    return _serialize(row)
