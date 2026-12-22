"""Trend discovery schemas."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class DiscoverySearchRequest(BaseModel):
    niche: str = Field(default="AUTO DISCOVERY", max_length=64)
    max_results: int = Field(default=12, ge=1, le=25)
    min_duration_seconds: int = Field(default=240, ge=60, le=7200)
    query_override: str | None = Field(default=None, max_length=120)


class DiscoveredVideoResponse(BaseModel):
    id: str
    youtube_video_id: str
    niche: str
    discovery_mode: str
    title: str
    channel_id: str
    channel_title: str
    thumbnail_url: str
    duration_seconds: int
    published_at: datetime
    views: int
    likes: int
    comments: int
    channel_subscriber_count: int
    channel_avg_views: float
    view_velocity_per_hour: float
    engagement_rate: float
    relative_performance_ratio: float
    viral_score: float
    measured_score_component: float
    ai_prediction_component: float
    score_breakdown: dict
    score_explanation: str
    source_url: str
    is_bookmarked: bool
    discovered_at: datetime


class QuotaStatusResponse(BaseModel):
    day_key: str
    used_units: int
    daily_limit: int
    remaining_units: int
    percent_used: float


class DiscoverySearchResponse(BaseModel):
    videos: list[DiscoveredVideoResponse]
    niche: str
    discovery_mode: str
    quota_units_consumed: int
    quota: QuotaStatusResponse
    fetched_at: datetime
