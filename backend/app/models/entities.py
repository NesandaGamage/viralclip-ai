"""SQLAlchemy ORM entities for ViralClip AI (PostgreSQL & SQLite compatible)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _now() -> datetime:
    return datetime.now(UTC)


DEFAULT_SCORING_WEIGHTS = {
    "hook_strength": 0.30,
    "curiosity_gap": 0.20,
    "information_density": 0.20,
    "emotional_resonance": 0.15,
    "story_completeness": 0.15,
}


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(512), nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False, default="Creator")
    auto_publish_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    default_caption_preset: Mapped[str] = mapped_column(String(40), default="modern", nullable=False)
    default_privacy_status: Mapped[str] = mapped_column(String(20), default="private", nullable=False)
    preferred_niche: Mapped[str] = mapped_column(String(60), default="AUTO DISCOVERY", nullable=False)
    scoring_weights_json: Mapped[dict] = mapped_column(JSON, default=lambda: dict(DEFAULT_SCORING_WEIGHTS))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now, nullable=False)

    youtube_connection: Mapped[YouTubeConnection | None] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    source_videos: Mapped[list[SourceVideo]] = relationship(back_populates="user", cascade="all, delete-orphan")


class OAuthState(Base):
    __tablename__ = "oauth_states"

    state: Mapped[str] = mapped_column(String(128), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    redirect_after: Mapped[str] = mapped_column(String(512), default="/settings", nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    token_hash: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    device_name: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)


class ResumableUploadSession(Base):
    __tablename__ = "resumable_upload_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    filename: Mapped[str] = mapped_column(String(512), nullable=False)
    title: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    total_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    chunk_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    received_bytes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    next_chunk_index: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    temp_path: Mapped[str] = mapped_column(String(1024), nullable=False)
    discovered_video_id: Mapped[str] = mapped_column(String(36), default="", nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="uploading", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now, nullable=False)


class YouTubeConnection(Base):
    __tablename__ = "youtube_connections"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    channel_id: Mapped[str] = mapped_column(String(128), nullable=False)
    channel_title: Mapped[str] = mapped_column(String(255), nullable=False)
    channel_handle: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    channel_thumbnail_url: Mapped[str] = mapped_column(String(1024), default="", nullable=False)
    subscriber_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    video_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    access_token_enc: Mapped[str] = mapped_column(Text, nullable=False)
    refresh_token_enc: Mapped[str] = mapped_column(Text, default="", nullable=False)
    token_expiry: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    scopes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    connected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now, nullable=False)

    user: Mapped[User] = relationship(back_populates="youtube_connection")


class DiscoveredVideo(Base):
    __tablename__ = "discovered_videos"
    __table_args__ = (
        UniqueConstraint("user_id", "youtube_video_id", name="uq_user_discovered_yt_video"),
        Index("ix_discovered_user_score", "user_id", "viral_score"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    youtube_video_id: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    niche: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    discovery_mode: Mapped[str] = mapped_column(String(32), default="niche", nullable=False)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    channel_id: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    channel_title: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    thumbnail_url: Mapped[str] = mapped_column(String(1024), default="", nullable=False)
    duration_seconds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    views: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    likes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    comments: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    channel_subscriber_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    channel_avg_views: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    view_velocity_per_hour: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    engagement_rate: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    relative_performance_ratio: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    viral_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    measured_score_component: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    ai_prediction_component: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    score_breakdown_json: Mapped[dict] = mapped_column(JSON, default=dict)
    score_explanation: Mapped[str] = mapped_column(Text, default="", nullable=False)
    source_url: Mapped[str] = mapped_column(String(512), nullable=False)
    is_bookmarked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    discovered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)


class SourceVideo(Base):
    __tablename__ = "source_videos"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    discovered_video_id: Mapped[str | None] = mapped_column(
        ForeignKey("discovered_videos.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    source_type: Mapped[str] = mapped_column(String(32), default="upload", nullable=False)
    original_filename: Mapped[str] = mapped_column(String(512), default="", nullable=False)
    storage_path: Mapped[str] = mapped_column(String(1024), nullable=False)
    thumbnail_path: Mapped[str] = mapped_column(String(1024), default="", nullable=False)
    duration_seconds: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    width: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    height: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    fps: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    codec: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    has_audio: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    rights_confirmed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    rights_basis: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    rights_notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    rights_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    status: Mapped[str] = mapped_column(String(32), default="uploaded", index=True, nullable=False)
    error_message: Mapped[str] = mapped_column(Text, default="", nullable=False)
    transcript_json: Mapped[list] = mapped_column(JSON, default=list)
    transcript_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    whisper_engine: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    analysis_engine: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    analysis_json: Mapped[dict] = mapped_column(JSON, default=dict)
    scene_cuts_json: Mapped[list] = mapped_column(JSON, default=list)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now, nullable=False)

    user: Mapped[User] = relationship(back_populates="source_videos")
    clips: Mapped[list[GeneratedClip]] = relationship(back_populates="source_video", cascade="all, delete-orphan")


class GeneratedClip(Base):
    __tablename__ = "generated_clips"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    source_video_id: Mapped[str] = mapped_column(
        ForeignKey("source_videos.id", ondelete="CASCADE"), index=True, nullable=False
    )
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    start_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    end_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    duration_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    hook_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    hook_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    retention_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    viral_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    score_engine: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    rationale: Mapped[str] = mapped_column(Text, default="", nullable=False)
    story_complete: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    thumbnail_path: Mapped[str] = mapped_column(String(1024), default="", nullable=False)
    rendered_path: Mapped[str] = mapped_column(String(1024), default="", nullable=False)
    render_status: Mapped[str] = mapped_column(String(32), default="candidate", index=True, nullable=False)
    render_error: Mapped[str] = mapped_column(Text, default="", nullable=False)
    width: Mapped[int] = mapped_column(Integer, default=1080, nullable=False)
    height: Mapped[int] = mapped_column(Integer, default=1920, nullable=False)
    crop_mode: Mapped[str] = mapped_column(String(32), default="auto_track", nullable=False)

    caption_preset: Mapped[str] = mapped_column(String(32), default="modern", nullable=False)
    caption_style_json: Mapped[dict] = mapped_column(JSON, default=dict)
    captions_json: Mapped[list] = mapped_column(JSON, default=list)

    youtube_title: Mapped[str] = mapped_column(String(100), default="", nullable=False)
    youtube_description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    hashtags_json: Mapped[list] = mapped_column(JSON, default=list)
    tags_json: Mapped[list] = mapped_column(JSON, default=list)
    pinned_comment: Mapped[str] = mapped_column(Text, default="", nullable=False)
    metadata_engine: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    is_approved: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now, nullable=False)

    source_video: Mapped[SourceVideo] = relationship(back_populates="clips")
    uploads: Mapped[list[UploadJob]] = relationship(back_populates="clip", cascade="all, delete-orphan")


class UploadJob(Base):
    __tablename__ = "upload_jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    clip_id: Mapped[str] = mapped_column(ForeignKey("generated_clips.id", ondelete="CASCADE"), index=True, nullable=False)
    youtube_video_id: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    youtube_url: Mapped[str] = mapped_column(String(512), default="", nullable=False)
    title: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    tags_json: Mapped[list] = mapped_column(JSON, default=list)
    hashtags_json: Mapped[list] = mapped_column(JSON, default=list)
    privacy_status: Mapped[str] = mapped_column(String(20), default="private", nullable=False)
    publish_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(32), default="pending", index=True, nullable=False)
    progress_percent: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_message: Mapped[str] = mapped_column(Text, default="", nullable=False)
    uploaded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now, nullable=False)

    clip: Mapped[GeneratedClip] = relationship(back_populates="uploads")
    snapshots: Mapped[list[ClipAnalyticsSnapshot]] = relationship(
        back_populates="upload_job", cascade="all, delete-orphan"
    )


class ClipAnalyticsSnapshot(Base):
    __tablename__ = "clip_analytics_snapshots"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    upload_job_id: Mapped[str] = mapped_column(
        ForeignKey("upload_jobs.id", ondelete="CASCADE"), index=True, nullable=False
    )
    youtube_video_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    views: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    likes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    comments: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    engagement_rate: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)

    upload_job: Mapped[UploadJob] = relationship(back_populates="snapshots")


class BackgroundJob(Base):
    __tablename__ = "background_jobs"
    __table_args__ = (Index("ix_bg_jobs_status_created", "status", "created_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    job_type: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    payload_json: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(32), default="queued", index=True, nullable=False)
    progress_percent: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    step_message: Mapped[str] = mapped_column(String(500), default="Queued", nullable=False)
    attempt_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_attempts: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    error_message: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ActivityLog(Base):
    __tablename__ = "activity_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    level: Mapped[str] = mapped_column(String(16), default="info", nullable=False)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    entity_type: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    entity_id: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True, nullable=False)


class QuotaUsage(Base):
    __tablename__ = "quota_usage"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    day_key: Mapped[str] = mapped_column(String(16), index=True, nullable=False)
    operation: Mapped[str] = mapped_column(String(64), nullable=False)
    units: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)
