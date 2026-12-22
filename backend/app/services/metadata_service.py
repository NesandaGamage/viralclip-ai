"""AI YouTube Shorts metadata optimizer (title, SEO description, hashtags, tags, pinned comment)."""

from __future__ import annotations

import json
import re
from typing import Any

import httpx

from app.core.config import get_settings
from app.core.logging import logger
from app.services.ai_analyzer import _extract_keywords, resolve_analysis_engine


def _rule_based_metadata(clip_title: str, hook_text: str, source_title: str, niche: str = "") -> dict[str, Any]:
    raw_title = (clip_title or hook_text or source_title).strip()
    raw_title = re.sub(r"\s+", " ", raw_title).rstrip(".")
    yt_title = raw_title if len(raw_title) <= 88 else raw_title[:85].rsplit(" ", 1)[0] + "..."
    if "#shorts" not in yt_title.lower() and len(yt_title) <= 91:
        yt_title = f"{yt_title} #Shorts"

    keywords = _extract_keywords(f"{clip_title} {hook_text} {source_title}", limit=8)
    tag_pool = list(dict.fromkeys([k for k in keywords if len(k) >= 3] + ["shorts", "youtubeshorts"]))
    if niche and niche.upper() != "AUTO DISCOVERY":
        tag_pool.insert(0, niche.lower())

    hashtags = ["#Shorts"] + [f"#{re.sub(r'[^a-zA-Z0-9]', '', k)}" for k in tag_pool if k != "shorts"][:4]
    hashtags = list(dict.fromkeys(h for h in hashtags if len(h) > 2))

    summary_line = hook_text.strip() if hook_text.strip() else raw_title
    description = (
        f"{summary_line}\n\n"
        f"From: {source_title}\n"
        f"Follow for more concise breakdowns and key moments.\n\n"
        f"{' '.join(hashtags)}"
    )

    pinned_comment = (
        "What stood out most to you from this clip? "
        "Share your take below!"
    )

    return {
        "youtube_title": yt_title[:100],
        "youtube_description": description[:4900],
        "hashtags": hashtags[:6],
        "tags": tag_pool[:12],
        "pinned_comment": pinned_comment,
        "metadata_engine": "rule_based_metadata",
    }


def _metadata_prompt(clip_title: str, hook_text: str, transcript_snippet: str, source_title: str) -> str:
    return f"""Generate engaging, accurate, NON-CLICKBAIT YouTube Shorts metadata for the clip below.
Return STRICT JSON:
{{
  "youtube_title": "max 90 chars, attention-grabbing and truthful",
  "youtube_description": "concise SEO-friendly 2-4 sentence description with relevant keywords",
  "hashtags": ["#Shorts", "#tag2", "#tag3", "#tag4"],
  "tags": ["tag1", "tag2", "tag3", "tag4", "tag5"],
  "pinned_comment": "optional engaging question for viewers"
}}

Source Video Title: {source_title}
Clip Concept: {clip_title}
Opening Hook: {hook_text}
Clip Transcript: {transcript_snippet[:1500]}
"""


def generate_clip_metadata(
    *,
    clip_title: str,
    hook_text: str,
    transcript_snippet: str,
    source_title: str,
    niche: str = "",
) -> dict[str, Any]:
    """Generate optimized YouTube Shorts metadata using configured LLM or rule-based extractor."""
    engine = resolve_analysis_engine()
    settings = get_settings()
    prompt = _metadata_prompt(clip_title, hook_text, transcript_snippet, source_title)

    if engine.startswith("gemini:"):
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{settings.gemini_model}:generateContent"
            resp = httpx.post(
                url,
                params={"key": settings.gemini_api_key},
                json={
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {"responseMimeType": "application/json", "temperature": 0.4},
                },
                timeout=45.0,
            )
            if resp.status_code == 200:
                text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
                parsed = json.loads(text)
                return {
                    "youtube_title": str(parsed.get("youtube_title", clip_title))[:100],
                    "youtube_description": str(parsed.get("youtube_description", ""))[:4900],
                    "hashtags": [str(h) for h in (parsed.get("hashtags") or ["#Shorts"])][:8],
                    "tags": [str(t) for t in (parsed.get("tags") or [])][:15],
                    "pinned_comment": str(parsed.get("pinned_comment", ""))[:500],
                    "metadata_engine": engine,
                }
        except Exception as exc:
            logger.warning("Gemini metadata generation failed; using rule_based_metadata: %s", exc)

    if engine.startswith("openai:"):
        try:
            resp = httpx.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {settings.openai_api_key}"},
                json={
                    "model": settings.openai_model,
                    "response_format": {"type": "json_object"},
                    "temperature": 0.4,
                    "messages": [{"role": "user", "content": prompt}],
                },
                timeout=45.0,
            )
            if resp.status_code == 200:
                parsed = json.loads(resp.json()["choices"][0]["message"]["content"])
                return {
                    "youtube_title": str(parsed.get("youtube_title", clip_title))[:100],
                    "youtube_description": str(parsed.get("youtube_description", ""))[:4900],
                    "hashtags": [str(h) for h in (parsed.get("hashtags") or ["#Shorts"])][:8],
                    "tags": [str(t) for t in (parsed.get("tags") or [])][:15],
                    "pinned_comment": str(parsed.get("pinned_comment", ""))[:500],
                    "metadata_engine": engine,
                }
        except Exception as exc:
            logger.warning("OpenAI metadata generation failed; using rule_based_metadata: %s", exc)

    return _rule_based_metadata(clip_title, hook_text, source_title, niche=niche)
