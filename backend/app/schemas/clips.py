"""Generated clip, caption editor, and metadata schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class CaptionWord(BaseModel):
    word: str
    start: float
    end: float
    highlight: bool = False


class CaptionSegment(BaseModel):
    id: str
    start: float
    end: float
    text: str
    words: list[CaptionWord] = Field(default_factory=list)


class CaptionStyle(BaseModel):
    font_family: str = "DejaVu Sans"
    font_size: int = Field(default=62, ge=28, le=120)
    primary_color: str = "#FFFFFF"
    highlight_color: str = "#FFD60A"
    outline_color: str = "#000000"
    outline_width: float = Field(default=4.0, ge=0.0, le=12.0)
    background_opacity: float = Field(default=0.35, ge=0.0, le=1.0)
    position: Literal["top_safe", "center", "bottom_safe"] = "bottom_safe"
    margin_v: int = Field(default=380, ge=180, le=900)
    uppercase: bool = False
    bold: bool = True
    animation: Literal["pop", "highlight", "fade", "none"] = "highlight"
    max_words_per_line: int = Field(default=4, ge=2, le=8)


class ClipCaptionUpdateRequest(BaseModel):
    caption_preset: Literal["modern", "minimal", "bold_viral", "podcast", "documentary"]
    caption_style: CaptionStyle
    captions: list[CaptionSegment]


class ClipMetadataUpdateRequest(BaseModel):
    youtube_title: str = Field(min_length=1, max_length=100)
    youtube_description: str = Field(default="", max_length=5000)
    hashtags: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    pinned_comment: str = Field(default="", max_length=1000)


class ClipRenderRequest(BaseModel):
    crop_mode: Literal["auto_track", "center", "face_focus"] = "auto_track"
    burn_captions: bool = True
    caption_preset: Literal["modern", "minimal", "bold_viral", "podcast", "documentary"] | None = None
    start_seconds: float | None = Field(default=None, ge=0.0)
    end_seconds: float | None = Field(default=None, gt=0.0)


class GeneratedClipResponse(BaseModel):
    id: str
    source_video_id: str
    source_video_title: str
    title: str
    start_seconds: float
    end_seconds: float
    duration_seconds: float
    hook_text: str
    hook_score: float
    retention_score: float
    viral_score: float
    score_engine: str
    rationale: str
    story_complete: bool
    has_thumbnail: bool
    is_rendered: bool
    render_status: str
    render_error: str
    width: int
    height: int
    crop_mode: str
    caption_preset: str
    caption_style: dict
    captions: list[dict]
    youtube_title: str
    youtube_description: str
    hashtags: list[str]
    tags: list[str]
    pinned_comment: str
    metadata_engine: str
    is_approved: bool
    created_at: datetime
    updated_at: datetime
