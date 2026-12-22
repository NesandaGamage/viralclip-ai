"""Safe local media storage and activity logging utilities."""

from __future__ import annotations

import re
import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.entities import ActivityLog

ALLOWED_VIDEO_EXTENSIONS = {".mp4", ".mov", ".mkv", ".webm", ".m4v", ".avi"}
_SAFE_NAME_RE = re.compile(r"[^a-zA-Z0-9._-]+")


def sanitize_filename(name: str) -> str:
    base = Path(name or "video.mp4").name
    cleaned = _SAFE_NAME_RE.sub("_", base).strip("._")
    return cleaned[:120] or "video.mp4"


def ensure_subdir(name: str) -> Path:
    root = get_settings().media_path
    target = (root / name).resolve()
    if root not in target.parents and target != root:
        raise ValueError("Invalid media directory path.")
    target.mkdir(parents=True, exist_ok=True)
    return target


def validate_media_path(path_str: str) -> Path:
    """Prevent path traversal when serving stored media files."""
    if not path_str:
        raise HTTPException(status_code=404, detail="Media file not found.")
    root = get_settings().media_path
    candidate = Path(path_str).resolve()
    if root not in candidate.parents:
        raise HTTPException(status_code=403, detail="Access to this path is forbidden.")
    if not candidate.exists() or not candidate.is_file():
        raise HTTPException(status_code=404, detail="Media file does not exist on disk.")
    return candidate


async def save_upload_file(upload: UploadFile, user_id: str) -> tuple[Path, int, str]:
    """Stream an uploaded video file to disk with size and extension checks."""
    settings = get_settings()
    original = sanitize_filename(upload.filename or "upload.mp4")
    ext = Path(original).suffix.lower()
    if ext not in ALLOWED_VIDEO_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported video format '{ext}'. Allowed: {', '.join(sorted(ALLOWED_VIDEO_EXTENSIONS))}",
        )

    user_dir = ensure_subdir(f"sources/{user_id}")
    dest = user_dir / f"{uuid.uuid4().hex}{ext}"
    max_bytes = settings.max_upload_mb * 1024 * 1024
    total = 0

    try:
        with dest.open("wb") as out:
            while True:
                chunk = await upload.read(1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    raise HTTPException(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        detail=f"File exceeds maximum size limit of {settings.max_upload_mb} MB.",
                    )
                out.write(chunk)
    except Exception:
        if dest.exists():
            dest.unlink(missing_ok=True)
        raise

    if total == 0:
        dest.unlink(missing_ok=True)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty.")

    return dest, total, original


def remove_file_safe(path_str: str) -> None:
    if not path_str:
        return
    try:
        root = get_settings().media_path
        p = Path(path_str).resolve()
        if root in p.parents and p.exists():
            p.unlink(missing_ok=True)
    except OSError:
        pass


def log_activity(
    db: Session,
    user_id: str,
    action: str,
    message: str,
    level: str = "info",
    entity_type: str = "",
    entity_id: str = "",
) -> ActivityLog:
    entry = ActivityLog(
        user_id=user_id,
        level=level,
        action=action,
        message=message,
        entity_type=entity_type,
        entity_id=entity_id,
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry
