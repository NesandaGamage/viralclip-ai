"""Dashboard and analytics schemas."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class ActivityLogResponse(BaseModel):
    id: str
    level: str
    action: str
    message: str
    entity_type: str
    entity_id: str
    created_at: datetime


class DashboardSummaryResponse(BaseModel):
    videos_discovered_this_week: int
    viral_opportunities: int = 0
    videos_analyzed: int
    clips_generated: int
    clips_awaiting_approval: int = 0
    shorts_uploaded: int
    scheduled_uploads: int
    total_views_on_shorts: int
    upload_success_rate: float
    active_jobs_count: int
    recent_activity: list[ActivityLogResponse]
    workflow_counts: dict[str, int]


class ShortPerformanceItem(BaseModel):
    upload_job_id: str
    clip_id: str
    youtube_video_id: str
    youtube_url: str
    title: str
    privacy_status: str
    caption_preset: str
    duration_seconds: float
    viral_score_predicted: float
    views: int
    likes: int
    comments: int
    engagement_rate: float
    uploaded_at: datetime | None
    last_captured_at: datetime | None


class AnalyticsOverviewResponse(BaseModel):
    total_uploaded: int
    total_failed: int
    upload_success_rate: float
    total_views: int
    total_likes: int
    total_comments: int
    avg_engagement_rate: float
    shorts: list[ShortPerformanceItem]
    views_by_preset: list[dict]
    score_weights: dict[str, float]
    feedback_note: str
