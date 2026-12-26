"""Source video, rights confirmation, analysis, and job schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class RightsConfirmationRequest(BaseModel):
    confirmed: bool
    rights_basis: Literal["owned", "explicit_permission", "creative_commons", "licensed"]
    rights_notes: str = Field(default="", max_length=1000)


class AnalyzeVideoRequest(BaseModel):
    language: str | None = Field(default=None, max_length=12)
    max_clips: int = Field(default=8, ge=1, le=10)
    min_clip_seconds: int = Field(default=15, ge=15, le=45)
    max_clip_seconds: int = Field(default=60, ge=20, le=60)
    caption_preset: Literal["modern", "minimal", "bold_viral", "podcast", "documentary"] | None = None
    auto_render: bool = False


class SourceVideoResponse(BaseModel):
    id: str
    discovered_video_id: str | None
    title: str
    source_type: str
    original_filename: str
    duration_seconds: float
    width: int
    height: int
    fps: float
    file_size_bytes: int
    codec: str
    has_audio: bool
    has_thumbnail: bool
    rights_confirmed: bool
    rights_basis: str
    rights_notes: str
    rights_confirmed_at: datetime | None
    status: str
    error_message: str
    transcript_segment_count: int
    transcript_preview: str
    whisper_engine: str
    analysis_engine: str
    analysis_summary: dict
    scene_cut_count: int
    clip_count: int
    created_at: datetime
    updated_at: datetime


class BackgroundJobResponse(BaseModel):
    id: str
    job_type: str
    entity_type: str
    entity_id: str
    status: str
    progress_percent: int
    step_message: str
    attempt_count: int
    max_attempts: int
    error_message: str
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


class ResumableUploadInitRequest(BaseModel):
    filename: str = Field(min_length=1, max_length=512)
    title: str = Field(default="", max_length=500)
    total_size_bytes: int = Field(gt=0)
    chunk_size_bytes: int = Field(default=5 * 1024 * 1024, ge=256 * 1024, le=20 * 1024 * 1024)
    discovered_video_id: str = Field(default="", max_length=36)


class ResumableUploadStatusResponse(BaseModel):
    session_id: str
    status: str
    total_size_bytes: int
    chunk_size_bytes: int
    received_bytes: int
    next_chunk_index: int
    progress_percent: float
