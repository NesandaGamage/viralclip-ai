"""Health check and honest system/API readiness diagnostics."""

from __future__ import annotations

import shutil

from fastapi import APIRouter

from app.core.config import get_settings
from app.services.ai_analyzer import resolve_analysis_engine
from app.services.caption_service import CAPTION_PRESETS
from app.services.whisper_service import check_whisper_availability
from app.services.youtube_oauth import SETUP_INSTRUCTIONS

router = APIRouter(tags=["system"])


@router.get("/health")
def health_check() -> dict:
    return {"status": "ok", "service": "viralclip-ai-backend"}


@router.get("/api/config/status")
def config_status() -> dict:
    settings = get_settings()
    ffmpeg_ok = shutil.which(settings.ffmpeg_binary) is not None
    ffprobe_ok = shutil.which(settings.ffprobe_binary) is not None
    try:
        import cv2

        opencv_ok = True
        opencv_version = cv2.__version__
    except ImportError:
        opencv_ok = False
        opencv_version = ""

    whisper = check_whisper_availability()
    analysis_engine = resolve_analysis_engine()
    db_driver = "postgresql" if settings.database_url.startswith("postgres") else "sqlite"

    return {
        "app_name": settings.app_name,
        "environment": settings.app_env,
        "database_driver": db_driver,
        "media": {
            "ffmpeg_available": ffmpeg_ok,
            "ffprobe_available": ffprobe_ok,
            "opencv_available": opencv_ok,
            "opencv_version": opencv_version,
        },
        "ai": {
            "whisper": whisper,
            "analysis_engine": analysis_engine,
            "gemini_configured": settings.is_gemini_configured,
            "openai_configured": settings.is_openai_configured,
        },
        "youtube": {
            "discovery_api_configured": settings.is_youtube_discovery_configured,
            "oauth_configured": settings.is_google_oauth_configured,
            "daily_quota_limit": settings.youtube_daily_quota_limit,
            "oauth_redirect_uri": settings.google_oauth_redirect_uri,
            "setup_instructions": SETUP_INSTRUCTIONS,
        },
        "caption_presets": [
            {"id": key, "label": val["label"], "description": val["description"], "style": val}
            for key, val in CAPTION_PRESETS.items()
        ],
    }
