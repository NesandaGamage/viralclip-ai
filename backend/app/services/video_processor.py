"""FFmpeg video probing, thumbnail extraction, and 9:16 (1080x1920) vertical rendering pipeline."""

from __future__ import annotations

import json
import subprocess
import uuid
from pathlib import Path
from typing import Any

from app.core.config import get_settings
from app.core.logging import logger
from app.services.caption_service import render_ass_subtitles
from app.services.scene_detector import track_subject_crop_x
from app.services.storage import ensure_subdir


def probe_video_metadata(video_path: str) -> dict[str, Any]:
    """Read accurate container, dimension, fps, duration, codec, and audio metadata via ffprobe."""
    settings = get_settings()
    cmd = [
        settings.ffprobe_binary,
        "-v",
        "quiet",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        video_path,
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    if proc.returncode != 0:
        raise RuntimeError(f"ffprobe failed to inspect video: {proc.stderr[-300:]}")

    data = json.loads(proc.stdout or "{}")
    streams = data.get("streams") or []
    fmt = data.get("format") or {}

    video_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if not video_stream:
        raise RuntimeError("Uploaded file does not contain a valid video stream.")

    width = int(video_stream.get("width") or 0)
    height = int(video_stream.get("height") or 0)
    fps = 30.0
    raw_fps = str(video_stream.get("avg_frame_rate") or video_stream.get("r_frame_rate") or "30/1")
    if "/" in raw_fps:
        num_s, den_s = raw_fps.split("/", 1)
        try:
            den = float(den_s)
            fps = float(num_s) / den if den > 0 else 30.0
        except ValueError:
            fps = 30.0

    duration = float(fmt.get("duration") or video_stream.get("duration") or 0.0)
    return {
        "duration_seconds": round(duration, 2),
        "width": width,
        "height": height,
        "fps": round(fps, 2),
        "codec": str(video_stream.get("codec_name") or ""),
        "has_audio": audio_stream is not None,
    }


def extract_thumbnail(video_path: str, timestamp_seconds: float = 1.0, output_dir: Path | None = None) -> Path:
    """Capture a crisp JPEG thumbnail frame via FFmpeg."""
    settings = get_settings()
    dest_dir = output_dir or ensure_subdir("thumbnails")
    thumb_path = dest_dir / f"{uuid.uuid4().hex}.jpg"
    cmd = [
        settings.ffmpeg_binary,
        "-y",
        "-ss",
        f"{max(0.0, timestamp_seconds):.2f}",
        "-i",
        video_path,
        "-vframes",
        "1",
        "-q:v",
        "3",
        str(thumb_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    if proc.returncode != 0 or not thumb_path.exists():
        # Retry at t=0 for ultra-short videos
        cmd[3] = "0.00"
        proc2 = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        if proc2.returncode != 0 or not thumb_path.exists():
            raise RuntimeError(f"FFmpeg thumbnail extraction failed: {proc2.stderr[-300:]}")
    return thumb_path


def _escape_ffmpeg_filter_path(path: Path) -> str:
    """Escape a file path for FFmpeg libass/subtitles filter."""
    s = str(path.resolve())
    return s.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")


def render_vertical_short(
    *,
    source_path: str,
    start_seconds: float,
    end_seconds: float,
    crop_mode: str = "auto_track",
    captions: list[dict[str, Any]] | None = None,
    caption_style: dict[str, Any] | None = None,
    burn_captions: bool = True,
    target_width: int = 1080,
    target_height: int = 1920,
    output_dir: Path | None = None,
) -> tuple[Path, Path]:
    """
    Render a 9:16 vertical MP4 Short (1080x1920) with zero black bars,
    intelligent OpenCV face/subject reframing, synchronized audio, and optional ASS captions.
    Returns (rendered_mp4_path, thumbnail_jpg_path).
    """
    settings = get_settings()
    meta = probe_video_metadata(source_path)
    src_w = meta["width"]
    src_h = meta["height"]
    duration = max(0.5, float(end_seconds) - float(start_seconds))

    dest_dir = output_dir or ensure_subdir("clips")
    clip_uid = uuid.uuid4().hex
    out_mp4 = dest_dir / f"{clip_uid}.mp4"
    ass_path: Path | None = None

    # Compute intelligent crop geometry that fills 9:16 completely (zero black bars)
    target_aspect = float(target_width) / float(target_height)  # 0.5625
    src_aspect = float(src_w) / float(max(1, src_h))

    if src_aspect > target_aspect:
        # Landscape / wider than 9:16: crop horizontally around tracked subject
        crop_h = src_h
        crop_w = int(round(src_h * target_aspect))
        crop_w = max(2, min(src_w, crop_w - (crop_w % 2)))
        crop_y = 0
        median_x, _trajectory = track_subject_crop_x(
            video_path=source_path,
            start_seconds=start_seconds,
            end_seconds=end_seconds,
            crop_width=crop_w,
            crop_mode=crop_mode,
        )
        crop_x = max(0, min(src_w - crop_w, median_x))
    else:
        # Already vertical or taller than 9:16: crop vertically from center-upper region
        crop_w = src_w
        crop_h = int(round(src_w / target_aspect))
        crop_h = max(2, min(src_h, crop_h - (crop_h % 2)))
        crop_x = 0
        crop_y = max(0, int((src_h - crop_h) * 0.35))

    vf_filters = [
        f"crop={crop_w}:{crop_h}:{crop_x}:{crop_y}",
        f"scale={target_width}:{target_height}:flags=lanczos",
        "setsar=1",
    ]

    if burn_captions and captions:
        ass_dir = ensure_subdir("subtitles")
        ass_path = ass_dir / f"{clip_uid}.ass"
        ass_content = render_ass_subtitles(
            captions=captions,
            style=caption_style or {},
            width=target_width,
            height=target_height,
        )
        ass_path.write_text(ass_content, encoding="utf-8")
        vf_filters.append(f"ass='{_escape_ffmpeg_filter_path(ass_path)}'")

    cmd = [
        settings.ffmpeg_binary,
        "-y",
        "-ss",
        f"{max(0.0, start_seconds):.3f}",
        "-i",
        source_path,
        "-t",
        f"{duration:.3f}",
        "-vf",
        ",".join(vf_filters),
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "21",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
    ]

    if meta["has_audio"]:
        cmd.extend(
            [
                "-c:a",
                "aac",
                "-b:a",
                "160k",
                "-ar",
                "48000",
                "-af",
                "aresample=async=1:first_pts=0",
            ]
        )
    else:
        cmd.append("-an")

    cmd.append(str(out_mp4))
    logger.info("Rendering Short %s (%.1fs-%.1fs, crop=%dx%d+%d+%d)", clip_uid, start_seconds, end_seconds, crop_w, crop_h, crop_x, crop_y)

    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
        if proc.returncode != 0 or not out_mp4.exists():
            raise RuntimeError(f"FFmpeg vertical render failed: {proc.stderr[-600:]}")
    finally:
        if ass_path and ass_path.exists():
            ass_path.unlink(missing_ok=True)

    thumb_path = extract_thumbnail(str(out_mp4), timestamp_seconds=min(1.0, duration * 0.25))
    return out_mp4, thumb_path
