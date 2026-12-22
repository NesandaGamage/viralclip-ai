"""YouTube Data API v3 weekly viral video discovery & transparent scoring engine."""

from __future__ import annotations

import math
import re
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import logger
from app.core.rate_limit import has_quota_for, record_quota_usage
from app.models.entities import DiscoveredVideo
from app.services.storage import log_activity

YOUTUBE_API_BASE = "https://www.googleapis.com/youtube/v3"

NICHES: list[dict[str, str]] = [
    {"id": "AUTO DISCOVERY", "label": "AUTO DISCOVERY", "query": "viral breakthrough explained podcast science technology"},
    {"id": "Technology", "label": "Technology", "query": "technology AI innovation breakdown"},
    {"id": "Entertainment", "label": "Entertainment", "query": "entertainment story documentary viral"},
    {"id": "Science", "label": "Science", "query": "science discovery experiment explained"},
    {"id": "Education", "label": "Education", "query": "educational deep dive how it works"},
    {"id": "Business", "label": "Business", "query": "business strategy startup case study"},
    {"id": "Podcasts", "label": "Podcasts", "query": "podcast interview highlight full episode"},
    {"id": "Gaming", "label": "Gaming", "query": "gaming analysis essay discovery"},
    {"id": "Psychology", "label": "Psychology", "query": "psychology human behavior explained"},
    {"id": "Interesting facts", "label": "Interesting facts", "query": "interesting facts untold story history"},
    {"id": "News and documentaries", "label": "News and documentaries", "query": "news documentary investigation explained"},
    {"id": "Space and science", "label": "Space and science", "query": "space astronomy nasa universe discovery"},
]

NICHE_QUERY_MAP = {n["id"].lower(): n["query"] for n in NICHES}

_ISO_DURATION_RE = re.compile(
    r"^P(?:(?P<days>\d+)D)?(?:T(?:(?P<hours>\d+)H)?(?:(?P<minutes>\d+)M)?(?:(?P<seconds>\d+)S)?)?$"
)

_CURIOSITY_PATTERNS = re.compile(
    r"\b(why|how|secret|truth|never|actually|hidden|surprising|nobody|explained|breakthrough|insane|mistake|future|revealed|\?)\b",
    re.IGNORECASE,
)


def parse_iso8601_duration(duration_str: str) -> int:
    """Convert YouTube ISO 8601 duration (e.g. PT14M32S) into seconds."""
    if not duration_str:
        return 0
    match = _ISO_DURATION_RE.match(duration_str.strip())
    if not match:
        return 0
    days = int(match.group("days") or 0)
    hours = int(match.group("hours") or 0)
    minutes = int(match.group("minutes") or 0)
    seconds = int(match.group("seconds") or 0)
    return days * 86400 + hours * 3600 + minutes * 60 + seconds


def compute_viral_potential_score(
    *,
    views: int,
    likes: int,
    comments: int,
    published_at: datetime,
    duration_seconds: int,
    channel_subscriber_count: int,
    channel_avg_views: float,
    title: str = "",
    now: datetime | None = None,
) -> dict[str, Any]:
    """
    Calculate a transparent 0-100 viral potential score that does NOT rely on raw views alone.

    Separates:
      - Measured Statistics Component (0-70): velocity, engagement rate,
        outlier ratio vs channel size & baseline, upload freshness.
      - AI Prediction Component (0-30): title curiosity/hook potential,
        clip-readiness duration, momentum trajectory prediction.
    """
    ref_now = now or datetime.now(UTC)
    if published_at.tzinfo is None:
        published_at = published_at.replace(tzinfo=UTC)
    age_hours = max(1.0, (ref_now - published_at).total_seconds() / 3600.0)

    safe_views = max(0, int(views))
    safe_likes = max(0, int(likes))
    safe_comments = max(0, int(comments))
    safe_subs = max(1, int(channel_subscriber_count)) if channel_subscriber_count > 0 else 0

    view_velocity = safe_views / age_hours
    engagement_rate = ((safe_likes + safe_comments * 2.0) / safe_views * 100.0) if safe_views > 0 else 0.0

    # Relative performance ratio compares video views against expected channel baseline
    if channel_avg_views and channel_avg_views > 0:
        baseline = max(100.0, float(channel_avg_views))
    elif safe_subs > 0:
        # Conservative baseline assumption: typical video reaches ~12% of subscriber count in week 1
        baseline = max(250.0, safe_subs * 0.12)
    else:
        baseline = 5000.0

    relative_ratio = safe_views / baseline

    # --- Measured statistics component (max 70 points) ---
    # 1. Outlier Ratio vs Channel Baseline (0-28 pts) - rewards punching above channel size
    outlier_pts = min(28.0, (math.log1p(relative_ratio) / math.log1p(8.0)) * 28.0)

    # 2. Engagement Rate (0-22 pts) - weighted likes + 2x comments relative to views
    # Healthy strong YouTube engagement is 4-10%
    engagement_pts = min(22.0, (engagement_rate / 8.5) * 22.0)

    # 3. View Velocity (0-12 pts) - log scaled so small breakout videos still rank fairly
    velocity_pts = min(12.0, (math.log10(view_velocity + 1.0) / 4.2) * 12.0)

    # 4. Freshness within the 7-day window (0-8 pts)
    freshness_ratio = max(0.0, 1.0 - (age_hours / (24.0 * 7.5)))
    freshness_pts = freshness_ratio * 8.0

    measured_component = round(min(70.0, outlier_pts + engagement_pts + velocity_pts + freshness_pts), 1)

    # --- AI prediction component (max 30 points) ---
    # 1. Hook/Curiosity language in title (0-11 pts)
    curiosity_hits = len(_CURIOSITY_PATTERNS.findall(title or ""))
    has_number = bool(re.search(r"\b\d+\b", title or ""))
    curiosity_pts = min(11.0, curiosity_hits * 3.2 + (2.0 if has_number else 0.0) + 1.8)

    # 2. Long-form clip extraction richness (0-10 pts): 8-60 min ideal for extracting 3-10 Shorts
    if 480 <= duration_seconds <= 3600:
        clippability_pts = 10.0
    elif 240 <= duration_seconds < 480:
        clippability_pts = 7.5
    elif 3600 < duration_seconds <= 7200:
        clippability_pts = 8.0
    elif duration_seconds >= 120:
        clippability_pts = 4.5
    else:
        clippability_pts = 1.5

    # 3. Breakout Momentum Prediction (0-9 pts): combines outlier ratio + comment density
    comment_ratio = (safe_comments / safe_views * 100.0) if safe_views > 0 else 0.0
    momentum_signal = (min(5.0, relative_ratio) / 5.0) * 5.0 + (min(1.0, comment_ratio) / 1.0) * 4.0
    momentum_pts = min(9.0, momentum_signal)

    ai_prediction_component = round(min(30.0, curiosity_pts + clippability_pts + momentum_pts), 1)
    total_score = round(min(100.0, max(0.0, measured_component + ai_prediction_component)), 1)

    # Human-readable rationale distinguishing measured stats from predictions
    reasons: list[str] = []
    if relative_ratio >= 2.0:
        reasons.append(f"Measured outlier: {relative_ratio:.1f}× typical channel reach")
    if engagement_rate >= 4.0:
        reasons.append(f"Strong measured engagement ({engagement_rate:.1f}%)")
    if view_velocity >= 500:
        reasons.append(f"High velocity ({int(view_velocity):,} views/hr)")
    if curiosity_hits > 0:
        reasons.append("Predicted strong hook curiosity framing")
    if 480 <= duration_seconds <= 3600:
        reasons.append("Ideal long-form runtime for extracting multiple Shorts")
    if not reasons:
        reasons.append("Balanced recent performance; moderate predicted Shorts upside")

    return {
        "viral_score": total_score,
        "measured_score_component": measured_component,
        "ai_prediction_component": ai_prediction_component,
        "view_velocity_per_hour": round(view_velocity, 2),
        "engagement_rate": round(engagement_rate, 3),
        "relative_performance_ratio": round(relative_ratio, 3),
        "score_breakdown": {
            "measured": {
                "outlier_vs_channel": round(outlier_pts, 1),
                "engagement_rate": round(engagement_pts, 1),
                "view_velocity": round(velocity_pts, 1),
                "recency": round(freshness_pts, 1),
                "age_hours": round(age_hours, 1),
                "baseline_views_used": round(baseline, 0),
                "subtotal": measured_component,
                "max": 70,
            },
            "ai_prediction": {
                "hook_curiosity_signal": round(curiosity_pts, 1),
                "clip_richness_duration": round(clippability_pts, 1),
                "breakout_momentum": round(momentum_pts, 1),
                "subtotal": ai_prediction_component,
                "max": 30,
            },
        },
        "score_explanation": " • ".join(reasons),
    }


def _pick_thumbnail(snippet: dict[str, Any]) -> str:
    thumbs = snippet.get("thumbnails") or {}
    for key in ("maxres", "standard", "high", "medium", "default"):
        if key in thumbs and thumbs[key].get("url"):
            return str(thumbs[key]["url"])
    return ""


async def discover_trending_videos(
    db: Session,
    user_id: str,
    niche: str = "AUTO DISCOVERY",
    max_results: int = 12,
    min_duration_seconds: int = 240,
    query_override: str | None = None,
) -> tuple[list[DiscoveredVideo], int, str]:
    """
    Search YouTube Data API v3 for trending long-form videos published in the last 7 days.
    Raises RuntimeError with actionable instructions if YOUTUBE_API_KEY is not configured.
    """
    settings = get_settings()
    if not settings.is_youtube_discovery_configured:
        raise RuntimeError(
            "YOUTUBE_API_KEY is not configured. Add a YouTube Data API v3 key to your environment "
            "to discover live weekly trends. No mock videos are returned."
        )

    # Budget check: 1 search.list (100) + 1 videos.list (1) + 1 channels.list (1)
    estimated_cost = 102
    if not has_quota_for(db, user_id, "search.list", estimated_cost):
        raise RuntimeError(
            "Daily YouTube API quota budget reached. Try again tomorrow or increase YOUTUBE_DAILY_QUOTA_LIMIT."
        )

    is_auto = niche.strip().upper() == "AUTO DISCOVERY"
    discovery_mode = "auto" if is_auto else "niche"
    base_query = (query_override or "").strip() or NICHE_QUERY_MAP.get(niche.strip().lower(), niche.strip())

    published_after = (datetime.now(UTC) - timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%SZ")
    quota_spent = 0

    async with httpx.AsyncClient(timeout=20.0) as client:
        # Step 1: Search candidate videos from the last 7 days
        search_params = {
            "part": "snippet",
            "type": "video",
            "order": "viewCount" if not is_auto else "relevance",
            "publishedAfter": published_after,
            "videoDuration": "medium",  # 4-20 min; we also run 'long' query when auto/needed
            "maxResults": min(25, max(10, max_results * 2)),
            "q": base_query,
            "relevanceLanguage": "en",
            "key": settings.youtube_api_key,
        }
        r_search = await client.get(f"{YOUTUBE_API_BASE}/search", params=search_params)
        if r_search.status_code != 200:
            logger.error("YouTube search.list failed: %s %s", r_search.status_code, r_search.text[:300])
            raise RuntimeError(f"YouTube Data API search failed (HTTP {r_search.status_code}). Check API key & quota.")
        quota_spent += record_quota_usage(db, user_id, "search.list", 100)

        items = r_search.json().get("items") or []
        video_ids = [
            item["id"]["videoId"]
            for item in items
            if item.get("id", {}).get("videoId")
        ]
        if not video_ids:
            return [], quota_spent, discovery_mode

        # Step 2: Fetch full statistics & contentDetails for candidate videos
        r_videos = await client.get(
            f"{YOUTUBE_API_BASE}/videos",
            params={
                "part": "snippet,statistics,contentDetails",
                "id": ",".join(video_ids[:50]),
                "key": settings.youtube_api_key,
            },
        )
        if r_videos.status_code != 200:
            raise RuntimeError(f"YouTube videos.list failed (HTTP {r_videos.status_code}).")
        quota_spent += record_quota_usage(db, user_id, "videos.list", 1)
        video_items = r_videos.json().get("items") or []

        # Step 3: Fetch channel statistics to compute outlier performance vs channel size
        channel_ids = list({v.get("snippet", {}).get("channelId", "") for v in video_items if v.get("snippet", {}).get("channelId")})
        channel_map: dict[str, dict[str, Any]] = {}
        if channel_ids:
            r_channels = await client.get(
                f"{YOUTUBE_API_BASE}/channels",
                params={
                    "part": "statistics",
                    "id": ",".join(channel_ids[:50]),
                    "key": settings.youtube_api_key,
                },
            )
            if r_channels.status_code == 200:
                quota_spent += record_quota_usage(db, user_id, "channels.list", 1)
                for ch in r_channels.json().get("items") or []:
                    stats = ch.get("statistics") or {}
                    subs = int(stats.get("subscriberCount") or 0)
                    total_views = int(stats.get("viewCount") or 0)
                    vid_count = max(1, int(stats.get("videoCount") or 1))
                    avg_views = total_views / vid_count if total_views > 0 else 0.0
                    channel_map[ch["id"]] = {
                        "subscriber_count": subs,
                        "avg_views": avg_views,
                    }

    now = datetime.now(UTC)
    persisted: list[DiscoveredVideo] = []

    for v in video_items:
        vid_id = v.get("id", "")
        snippet = v.get("snippet") or {}
        stats = v.get("statistics") or {}
        details = v.get("contentDetails") or {}

        duration_s = parse_iso8601_duration(details.get("duration", ""))
        if duration_s < min_duration_seconds:
            continue

        pub_raw = snippet.get("publishedAt", "")
        try:
            pub_dt = datetime.fromisoformat(pub_raw.replace("Z", "+00:00"))
        except ValueError:
            pub_dt = now

        views = int(stats.get("viewCount") or 0)
        likes = int(stats.get("likeCount") or 0)
        comments = int(stats.get("commentCount") or 0)
        channel_id = snippet.get("channelId", "")
        ch_stats = channel_map.get(channel_id, {"subscriber_count": 0, "avg_views": 0.0})

        score_data = compute_viral_potential_score(
            views=views,
            likes=likes,
            comments=comments,
            published_at=pub_dt,
            duration_seconds=duration_s,
            channel_subscriber_count=ch_stats["subscriber_count"],
            channel_avg_views=ch_stats["avg_views"],
            title=snippet.get("title", ""),
            now=now,
        )

        existing = db.execute(
            select(DiscoveredVideo).where(
                DiscoveredVideo.user_id == user_id,
                DiscoveredVideo.youtube_video_id == vid_id,
            )
        ).scalar_one_or_none()

        if existing is None:
            existing = DiscoveredVideo(
                user_id=user_id,
                youtube_video_id=vid_id,
                niche=niche,
                discovery_mode=discovery_mode,
                source_url=f"https://www.youtube.com/watch?v={vid_id}",
                title=snippet.get("title", "Untitled"),
                channel_id=channel_id,
                channel_title=snippet.get("channelTitle", ""),
                thumbnail_url=_pick_thumbnail(snippet),
                duration_seconds=duration_s,
                published_at=pub_dt,
            )
            db.add(existing)

        existing.niche = niche
        existing.discovery_mode = discovery_mode
        existing.title = snippet.get("title", existing.title)
        existing.channel_title = snippet.get("channelTitle", existing.channel_title)
        existing.thumbnail_url = _pick_thumbnail(snippet) or existing.thumbnail_url
        existing.duration_seconds = duration_s
        existing.published_at = pub_dt
        existing.views = views
        existing.likes = likes
        existing.comments = comments
        existing.channel_subscriber_count = ch_stats["subscriber_count"]
        existing.channel_avg_views = ch_stats["avg_views"]
        existing.view_velocity_per_hour = score_data["view_velocity_per_hour"]
        existing.engagement_rate = score_data["engagement_rate"]
        existing.relative_performance_ratio = score_data["relative_performance_ratio"]
        existing.viral_score = score_data["viral_score"]
        existing.measured_score_component = score_data["measured_score_component"]
        existing.ai_prediction_component = score_data["ai_prediction_component"]
        existing.score_breakdown_json = score_data["score_breakdown"]
        existing.score_explanation = score_data["score_explanation"]
        existing.discovered_at = now
        persisted.append(existing)

    db.commit()
    for row in persisted:
        db.refresh(row)

    persisted.sort(key=lambda r: r.viral_score, reverse=True)
    top_videos = persisted[:max_results]
    log_activity(
        db,
        user_id=user_id,
        action="discovery.search",
        level="success",
        message=f"Discovered {len(top_videos)} long-form videos for '{niche}' (used {quota_spent} API units).",
    )
    return top_videos, quota_spent, discovery_mode
