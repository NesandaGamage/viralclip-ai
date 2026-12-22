"""Simple in-memory request rate limiter and YouTube Data API quota helpers."""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings

# Official YouTube Data API v3 approximate quota unit costs
YOUTUBE_QUOTA_COSTS: dict[str, int] = {
    "search.list": 100,
    "videos.list": 1,
    "channels.list": 1,
    "videos.insert": 1600,
    "videos.update": 50,
    "thumbnails.set": 50,
}


class SlidingWindowRateLimiter:
    """Thread-safe sliding window limiter for protecting API endpoints."""

    def __init__(self, max_requests: int = 120, window_seconds: int = 60) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            bucket = self._hits[key]
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if len(bucket) >= self.max_requests:
                return False
            bucket.append(now)
            return True


api_rate_limiter = SlidingWindowRateLimiter(max_requests=240, window_seconds=60)


def utc_day_key() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%d")


def get_daily_quota_usage(db: Session, user_id: str | None = None) -> dict:
    """Compute today's recorded YouTube Data API quota usage."""
    from app.models.entities import QuotaUsage

    day = utc_day_key()
    stmt = select(func.coalesce(func.sum(QuotaUsage.units), 0)).where(QuotaUsage.day_key == day)
    if user_id:
        stmt = stmt.where(QuotaUsage.user_id == user_id)
    used = int(db.execute(stmt).scalar_one() or 0)
    limit = get_settings().youtube_daily_quota_limit
    return {
        "day_key": day,
        "used_units": used,
        "daily_limit": limit,
        "remaining_units": max(0, limit - used),
        "percent_used": round(min(100.0, (used / limit) * 100.0), 1) if limit > 0 else 0.0,
    }


def record_quota_usage(db: Session, user_id: str, operation: str, units: int | None = None) -> int:
    """Persist YouTube API quota consumption for budget enforcement."""
    from app.models.entities import QuotaUsage

    cost = units if units is not None else YOUTUBE_QUOTA_COSTS.get(operation, 1)
    entry = QuotaUsage(user_id=user_id, day_key=utc_day_key(), operation=operation, units=cost)
    db.add(entry)
    db.commit()
    return cost


def has_quota_for(db: Session, user_id: str, operation: str, units: int | None = None) -> bool:
    """Check if enough daily quota remains before making a YouTube API call."""
    cost = units if units is not None else YOUTUBE_QUOTA_COSTS.get(operation, 1)
    usage = get_daily_quota_usage(db, user_id=None)
    return usage["remaining_units"] >= cost
