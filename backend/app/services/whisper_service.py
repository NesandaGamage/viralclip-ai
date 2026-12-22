"""Audio extraction (FFmpeg) and Whisper AI transcription service."""

from __future__ import annotations

import subprocess
import uuid
from pathlib import Path
from typing import Any

import httpx

from app.core.config import get_settings
from app.core.logging import logger
from app.services.storage import ensure_subdir

_MODEL_CACHE: dict[str, Any] = {}


def check_whisper_availability() -> dict[str, Any]:
    """Inspect available transcription engines without downloading models."""
    settings = get_settings()
    has_faster_whisper = False
    try:
        import faster_whisper  # noqa: F401

        has_faster_whisper = True
    except ImportError:
        pass

    has_openai_api = settings.is_openai_configured
    active = "none"
    if settings.whisper_provider == "disabled":
        active = "disabled"
    elif settings.whisper_provider == "openai_api" and has_openai_api:
        active = "openai_whisper_api"
    elif settings.whisper_provider == "faster_whisper" and has_faster_whisper:
        active = f"faster_whisper:{settings.whisper_model_size}"
    elif settings.whisper_provider == "auto":
        if has_openai_api:
            active = "openai_whisper_api"
        elif has_faster_whisper:
            active = f"faster_whisper:{settings.whisper_model_size}"

    return {
        "configured_provider": settings.whisper_provider,
        "faster_whisper_installed": has_faster_whisper,
        "openai_api_configured": has_openai_api,
        "active_engine": active,
    }


def extract_audio_wav(video_path: str, output_dir: Path | None = None) -> Path:
    """Extract 16 kHz mono WAV audio track from an authorised source video via FFmpeg."""
    settings = get_settings()
    dest_dir = output_dir or ensure_subdir("audio")
    wav_path = dest_dir / f"{uuid.uuid4().hex}.wav"

    cmd = [
        settings.ffmpeg_binary,
        "-y",
        "-i",
        video_path,
        "-vn",
        "-acodec",
        "pcm_s16le",
        "-ar",
        "16000",
        "-ac",
        "1",
        str(wav_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    if proc.returncode != 0 or not wav_path.exists():
        raise RuntimeError(f"FFmpeg audio extraction failed: {proc.stderr[-500:]}")
    return wav_path


def _transcribe_with_faster_whisper(audio_path: Path, language: str | None = None) -> tuple[list[dict[str, Any]], str]:
    from faster_whisper import WhisperModel

    settings = get_settings()
    cache_key = f"{settings.whisper_model_size}:{settings.whisper_device}:{settings.whisper_compute_type}"
    if cache_key not in _MODEL_CACHE:
        logger.info("Loading faster-whisper model '%s' (%s)...", settings.whisper_model_size, settings.whisper_compute_type)
        _MODEL_CACHE[cache_key] = WhisperModel(
            settings.whisper_model_size,
            device=settings.whisper_device,
            compute_type=settings.whisper_compute_type,
        )
    model = _MODEL_CACHE[cache_key]
    segments_iter, info = model.transcribe(
        str(audio_path),
        language=language or None,
        word_timestamps=True,
        vad_filter=True,
    )
    segments: list[dict[str, Any]] = []
    for idx, seg in enumerate(segments_iter):
        words = [
            {
                "word": (w.word or "").strip(),
                "start": round(float(w.start), 3),
                "end": round(float(w.end), 3),
            }
            for w in (seg.words or [])
            if (w.word or "").strip()
        ]
        text = (seg.text or "").strip()
        if not text:
            continue
        segments.append(
            {
                "id": f"seg-{idx}",
                "start": round(float(seg.start), 3),
                "end": round(float(seg.end), 3),
                "text": text,
                "words": words,
            }
        )
    logger.info("Transcribed %d segments (language=%s).", len(segments), getattr(info, "language", "unknown"))
    return segments, f"faster_whisper:{settings.whisper_model_size}"


def _transcribe_with_openai_api(audio_path: Path, language: str | None = None) -> tuple[list[dict[str, Any]], str]:
    settings = get_settings()
    headers = {"Authorization": f"Bearer {settings.openai_api_key}"}
    data: dict[str, Any] = {
        "model": "whisper-1",
        "response_format": "verbose_json",
        "timestamp_granularities[]": ["word", "segment"],
    }
    if language:
        data["language"] = language

    with audio_path.open("rb") as audio_file:
        files = {"file": (audio_path.name, audio_file, "audio/wav")}
        resp = httpx.post(
            "https://api.openai.com/v1/audio/transcriptions",
            headers=headers,
            data=data,
            files=files,
            timeout=300.0,
        )
    if resp.status_code != 200:
        raise RuntimeError(f"OpenAI Whisper API failed (HTTP {resp.status_code}): {resp.text[:300]}")

    payload = resp.json()
    raw_words = payload.get("words") or []
    raw_segments = payload.get("segments") or []

    segments: list[dict[str, Any]] = []
    for idx, seg in enumerate(raw_segments):
        s_start = float(seg.get("start", 0.0))
        s_end = float(seg.get("end", s_start))
        matched_words = [
            {
                "word": str(w.get("word", "")).strip(),
                "start": round(float(w.get("start", s_start)), 3),
                "end": round(float(w.get("end", s_end)), 3),
            }
            for w in raw_words
            if float(w.get("start", -1)) >= s_start - 0.15 and float(w.get("end", 999999)) <= s_end + 0.15
        ]
        text = str(seg.get("text", "")).strip()
        if text:
            segments.append(
                {
                    "id": f"seg-{idx}",
                    "start": round(s_start, 3),
                    "end": round(s_end, 3),
                    "text": text,
                    "words": matched_words,
                }
            )
    return segments, "openai_whisper_api"


def transcribe_video(video_path: str, language: str | None = None) -> tuple[list[dict[str, Any]], str, str]:
    """
    Extract audio and transcribe using configured Whisper engine.
    Returns (segments, full_text, engine_name).
    Never fabricates fake transcripts.
    """
    status = check_whisper_availability()
    if status["active_engine"] in ("none", "disabled"):
        raise RuntimeError(
            "No Whisper transcription engine is available. Install 'faster-whisper' or configure OPENAI_API_KEY."
        )

    audio_path = extract_audio_wav(video_path)
    try:
        if status["active_engine"] == "openai_whisper_api":
            segments, engine = _transcribe_with_openai_api(audio_path, language=language)
        else:
            segments, engine = _transcribe_with_faster_whisper(audio_path, language=language)
    finally:
        audio_path.unlink(missing_ok=True)

    full_text = " ".join(seg["text"] for seg in segments).strip()
    return segments, full_text, engine
