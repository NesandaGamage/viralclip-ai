"""YouTube OAuth, upload, and scheduling schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class YouTubeConnectionResponse(BaseModel):
    connected: bool
    oauth_configured: bool
    channel_id: str = ""
    channel_title: str = ""
    channel_handle: str = ""
    channel_thumbnail_url: str = ""
    subscriber_count: int = 0
    video_count: int = 0
    scopes: list[str] = Field(default_factory=list)
    connected_at: datetime | None = None
    setup_instructions: str = ""


class CreateUploadRequest(BaseModel):
    clip_id: str
    title: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=5000)
    hashtags: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    privacy_status: Literal["private", "unlisted", "public"] = "private"
    mode: Literal["immediate", "schedule"] = "immediate"
    publish_at: datetime | None = None


class UpdateScheduledUploadRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=5000)
    privacy_status: Literal["private", "unlisted", "public"] | None = None
    publish_at: datetime | None = None


class UploadJobResponse(BaseModel):
    id: str
    clip_id: str
    clip_title: str
    youtube_video_id: str
    youtube_url: str
    title: str
    description: str
    tags: list[str]
    hashtags: list[str]
    privacy_status: str
    publish_at: datetime | None
    status: str
    progress_percent: int
    retry_count: int
    error_message: str
    uploaded_at: datetime | None
    created_at: datetime
    updated_at: datetime
