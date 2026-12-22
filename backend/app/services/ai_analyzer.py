"""AI transcript & scene analysis for extracting high-retention, sentence-complete clips."""

from __future__ import annotations

import json
import re
from typing import Any

import httpx

from app.core.config import get_settings
from app.core.logging import logger
from app.models.entities import DEFAULT_SCORING_WEIGHTS

HOOK_PATTERNS = re.compile(
    r"\b(here'?s why|nobody talks about|the truth is|what if|imagine|stop doing|"
    r"most people|the secret|you won'?t believe|biggest mistake|turns out|"
    r"did you know|have you ever|listen to this|the real reason|crazy thing)\b",
    re.IGNORECASE,
)
EMOTION_WORDS = {
    "amazing", "insane", "shocking", "incredible", "terrifying", "brilliant", "dangerous",
    "unbelievable", "obsessed", "hate", "love", "fear", "secret", "mistake", "failed",
    "breakthrough", "changed", "everything", "never", "forever", "impossible", "wild",
    "surprising", "mind", "blown", "crazy", "genius", "truth", "warning",
}
CONCLUSION_PATTERNS = re.compile(
    r"\b(that'?s why|so remember|in the end|bottom line|takeaway|that changed|"
    r"and that is|which means|so next time|never forget|that proves)\b",
    re.IGNORECASE,
)
STOPWORDS = {
    "the", "and", "that", "have", "for", "not", "with", "you", "this", "but", "his",
    "from", "they", "say", "her", "she", "will", "one", "all", "would", "there",
    "their", "what", "about", "which", "when", "make", "can", "like", "time", "just",
    "know", "take", "into", "your", "some", "could", "them", "other", "than", "then",
    "now", "only", "come", "its", "over", "think", "also", "back", "after", "use",
    "two", "how", "our", "work", "first", "well", "way", "even", "new", "want",
    "because", "any", "these", "give", "most", "very", "really", "actually", "going",
}


def resolve_analysis_engine() -> str:
    settings = get_settings()
    if settings.ai_analysis_provider == "gemini" and settings.is_gemini_configured:
        return f"gemini:{settings.gemini_model}"
    if settings.ai_analysis_provider == "openai" and settings.is_openai_configured:
        return f"openai:{settings.openai_model}"
    if settings.ai_analysis_provider == "rule_based":
        return "rule_based_nlp"
    # Auto resolution
    if settings.is_gemini_configured:
        return f"gemini:{settings.gemini_model}"
    if settings.is_openai_configured:
        return f"openai:{settings.openai_model}"
    return "rule_based_nlp"


def _is_sentence_end(text: str) -> bool:
    stripped = text.strip()
    return bool(stripped and stripped[-1] in ".!?")


def _extract_keywords(text: str, limit: int = 6) -> list[str]:
    words = re.findall(r"[a-zA-Z]{4,}", text.lower())
    freq: dict[str, int] = {}
    for w in words:
        if w in STOPWORDS:
            continue
        freq[w] = freq.get(w, 0) + 1
    ranked = sorted(freq.items(), key=lambda kv: (-kv[1], kv[0]))
    return [w for w, _ in ranked[:limit]]


def _build_sentences_from_segments(segments: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Group Whisper segments into clean sentence-bounded units so clips never cut mid-sentence."""
    sentences: list[dict[str, Any]] = []
    buffer_text: list[str] = []
    buffer_words: list[dict[str, Any]] = []
    start_t: float | None = None
    end_t = 0.0

    for seg in segments:
        txt = (seg.get("text") or "").strip()
        if not txt:
            continue
        s_t = float(seg.get("start", 0.0))
        e_t = float(seg.get("end", s_t))
        if start_t is None:
            start_t = s_t
        buffer_text.append(txt)
        buffer_words.extend(seg.get("words") or [])
        end_t = e_t

        if _is_sentence_end(txt) or (end_t - start_t) >= 14.0:
            joined = " ".join(buffer_text).strip()
            sentences.append(
                {
                    "start": round(start_t, 2),
                    "end": round(end_t, 2),
                    "text": joined,
                    "words": list(buffer_words),
                    "ends_cleanly": _is_sentence_end(joined),
                }
            )
            buffer_text = []
            buffer_words = []
            start_t = None

    if buffer_text and start_t is not None:
        joined = " ".join(buffer_text).strip()
        sentences.append(
            {
                "start": round(start_t, 2),
                "end": round(end_t, 2),
                "text": joined,
                "words": list(buffer_words),
                "ends_cleanly": _is_sentence_end(joined),
            }
        )
    return sentences


def _score_window(
    window_sents: list[dict[str, Any]],
    scene_cuts: list[dict[str, Any]],
    weights: dict[str, float],
) -> dict[str, Any]:
    full_text = " ".join(s["text"] for s in window_sents)
    opening = window_sents[0]["text"]
    closing = window_sents[-1]["text"]
    start_t = window_sents[0]["start"]
    end_t = window_sents[-1]["end"]
    duration = max(0.1, end_t - start_t)

    # 1. Hook strength (opening sentence)
    hook_hits = len(HOOK_PATTERNS.findall(opening))
    opening_question = 1.0 if "?" in opening else 0.0
    opening_number = 1.0 if re.search(r"\b\d+(?:\.\d+)?%?\b", opening) else 0.0
    hook_score = min(100.0, 38.0 + hook_hits * 22.0 + opening_question * 24.0 + opening_number * 14.0)

    # 2. Curiosity gap
    q_count = full_text.count("?")
    curiosity_hits = len(re.findall(r"\b(why|how|secret|reason|wait|until|before|twist|surprise)\b", full_text, re.I))
    curiosity_score = min(100.0, 35.0 + q_count * 16.0 + curiosity_hits * 11.0)

    # 3. Information density & facts
    nums = len(re.findall(r"\b\d+(?:\.\d+)?%?\b", full_text))
    words_list = re.findall(r"[a-zA-Z0-9']+", full_text)
    wps = len(words_list) / duration
    pacing_bonus = 20.0 if 2.1 <= wps <= 3.6 else (10.0 if 1.6 <= wps <= 4.2 else 0.0)
    unique_ratio = len({w.lower() for w in words_list}) / max(1, len(words_list))
    info_score = min(100.0, 30.0 + nums * 14.0 + pacing_bonus + unique_ratio * 35.0)

    # 4. Emotional resonance
    emo_hits = sum(1 for w in words_list if w.lower() in EMOTION_WORDS)
    excl_count = full_text.count("!")
    emo_score = min(100.0, 32.0 + emo_hits * 14.0 + excl_count * 12.0)

    # 5. Story completeness + visual pacing
    ends_clean = window_sents[-1]["ends_cleanly"]
    has_conclusion = bool(CONCLUSION_PATTERNS.search(closing))
    cuts_inside = sum(1 for c in scene_cuts if start_t <= float(c.get("timestamp", -1)) <= end_t)
    story_score = min(
        100.0,
        40.0 + (28.0 if ends_clean else 0.0) + (18.0 if has_conclusion else 0.0) + min(14.0, cuts_inside * 3.5),
    )

    w = {**DEFAULT_SCORING_WEIGHTS, **(weights or {})}
    total_w = sum(w.values()) or 1.0
    combined = (
        hook_score * w["hook_strength"]
        + curiosity_score * w["curiosity_gap"]
        + info_score * w["information_density"]
        + emo_score * w["emotional_resonance"]
        + story_score * w["story_completeness"]
    ) / total_w

    # Prefer sweet spot 25-52 seconds subtly
    if 25 <= duration <= 52:
        retention_bonus = 4.0
    elif 18 <= duration <= 58:
        retention_bonus = 2.0
    else:
        retention_bonus = 0.0

    viral_score = round(min(98.0, max(15.0, combined + retention_bonus)), 1)
    retention_score = round(min(98.0, max(20.0, 0.45 * hook_score + 0.35 * story_score + 0.20 * info_score)), 1)

    reasons: list[str] = []
    if hook_hits or opening_question:
        reasons.append("strong opening hook")
    if nums >= 2:
        reasons.append("fact/number dense")
    if emo_hits >= 2:
        reasons.append("high emotional resonance")
    if has_conclusion:
        reasons.append("satisfying conclusion")
    elif ends_clean:
        reasons.append("clean sentence boundaries")
    if cuts_inside >= 2:
        reasons.append(f"{cuts_inside} scene cuts for visual pacing")

    return {
        "hook_score": round(hook_score, 1),
        "retention_score": retention_score,
        "viral_score": viral_score,
        "story_complete": ends_clean,
        "rationale": ("Selected for " + ", ".join(reasons) + ".") if reasons else "Cohesive self-contained segment with steady pacing.",
        "keywords": _extract_keywords(full_text),
    }


def _make_clip_title(opening_text: str, keywords: list[str]) -> str:
    cleaned = re.sub(r"\s+", " ", opening_text).strip().rstrip(".!,;:")
    if 12 <= len(cleaned) <= 72:
        return cleaned
    if len(cleaned) > 72:
        return cleaned[:69].rsplit(" ", 1)[0] + "..."
    if keywords:
        return "Key Moment: " + " & ".join(k.title() for k in keywords[:3])
    return "Highlighted Clip"


def _analyze_rule_based(
    segments: list[dict[str, Any]],
    scene_cuts: list[dict[str, Any]],
    max_clips: int,
    min_clip_seconds: int,
    max_clip_seconds: int,
    weights: dict[str, float],
    video_duration: float,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    sentences = _build_sentences_from_segments(segments)
    if not sentences:
        # No speech transcript available — only return a clip if the video is short enough to stay honest
        return [], {
            "summary": "No spoken transcript segments were found for automated moment extraction.",
            "topics": [],
            "total_sentences": 0,
            "engine_note": "Deterministic rule-based NLP analyzer requires transcript text.",
        }

    candidates: list[dict[str, Any]] = []
    n = len(sentences)
    for i in range(n):
        for j in range(i, n):
            win = sentences[i : j + 1]
            dur = win[-1]["end"] - win[0]["start"]
            if dur < min_clip_seconds:
                continue
            if dur > max_clip_seconds:
                break
            metrics = _score_window(win, scene_cuts, weights)
            opening_text = win[0]["text"]
            candidates.append(
                {
                    "title": _make_clip_title(opening_text, metrics["keywords"]),
                    "start_seconds": round(max(0.0, win[0]["start"]), 2),
                    "end_seconds": round(min(video_duration or win[-1]["end"], win[-1]["end"]), 2),
                    "duration_seconds": round(dur, 2),
                    "hook_text": opening_text[:280],
                    "hook_score": metrics["hook_score"],
                    "retention_score": metrics["retention_score"],
                    "viral_score": metrics["viral_score"],
                    "story_complete": metrics["story_complete"],
                    "rationale": metrics["rationale"],
                    "keywords": metrics["keywords"],
                }
            )

    # Fallback: if entire source video is shorter than max_clip_seconds and >= 10s, allow single clean clip
    if not candidates and sentences:
        total_dur = sentences[-1]["end"] - sentences[0]["start"]
        if 10.0 <= total_dur <= max_clip_seconds:
            metrics = _score_window(sentences, scene_cuts, weights)
            candidates.append(
                {
                    "title": _make_clip_title(sentences[0]["text"], metrics["keywords"]),
                    "start_seconds": round(max(0.0, sentences[0]["start"]), 2),
                    "end_seconds": round(sentences[-1]["end"], 2),
                    "duration_seconds": round(total_dur, 2),
                    "hook_text": sentences[0]["text"][:280],
                    "hook_score": metrics["hook_score"],
                    "retention_score": metrics["retention_score"],
                    "viral_score": metrics["viral_score"],
                    "story_complete": metrics["story_complete"],
                    "rationale": metrics["rationale"] + " (Full clip fits inside Shorts duration limit.)",
                    "keywords": metrics["keywords"],
                }
            )

    # Greedy non-overlapping selection prioritizing quality over quantity
    candidates.sort(key=lambda c: c["viral_score"], reverse=True)
    selected: list[dict[str, Any]] = []
    min_quality_floor = 46.0

    for cand in candidates:
        if len(selected) >= max_clips:
            break
        if selected and cand["viral_score"] < min_quality_floor:
            continue
        overlaps = any(
            not (cand["end_seconds"] <= s["start_seconds"] + 1.0 or cand["start_seconds"] >= s["end_seconds"] - 1.0)
            for s in selected
        )
        if not overlaps:
            selected.append(cand)

    selected.sort(key=lambda c: c["start_seconds"])
    all_text = " ".join(s["text"] for s in sentences)
    top_topics = _extract_keywords(all_text, limit=8)

    analysis_summary = {
        "summary": (
            f"Analyzed {len(sentences)} sentence-bounded segments across {len(scene_cuts)} detected scene cuts "
            f"and selected {len(selected)} non-overlapping high-retention candidate clips."
        ),
        "topics": top_topics,
        "total_sentences": len(sentences),
        "candidate_windows_evaluated": len(candidates),
        "engine_note": "Scored using transparent rule-based NLP (configure GEMINI_API_KEY or OPENAI_API_KEY for LLM semantic analysis).",
    }
    return selected, analysis_summary


def _parse_json_block(raw: str) -> dict[str, Any]:
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    return json.loads(cleaned)


def _llm_prompt(
    segments: list[dict[str, Any]],
    scene_cuts: list[dict[str, Any]],
    max_clips: int,
    min_clip_seconds: int,
    max_clip_seconds: int,
) -> str:
    transcript_lines = [
        f"[{seg['start']:.1f}s - {seg['end']:.1f}s] {seg['text']}"
        for seg in segments[:220]
    ]
    cut_times = [c["timestamp"] for c in scene_cuts[:80]]
    return f"""You are an expert YouTube Shorts editor and retention strategist.
Analyze the timestamped transcript below and select the strongest standalone clips (up to {max_clips} clips).
PRIORITIZE QUALITY OVER QUANTITY: never force weak clips just to reach {max_clips}.

Strict rules:
- Each clip duration must be between {min_clip_seconds} and {max_clip_seconds} seconds (variable duration based on the story).
- Start and end on COMPLETE sentence boundaries (never cut mid-sentence).
- Prioritize strong opening hooks, surprising facts, emotional moments, questions, and satisfying conclusions.
- Do not overlap clip ranges.
- Use scene cut timestamps for visual pacing cues where helpful: {cut_times[:30]}

Return STRICT JSON with this exact schema:
{{
  "summary": "1-2 sentence overview of the video content",
  "topics": ["topic1", "topic2", "topic3"],
  "clips": [
    {{
      "title": "Concise engaging non-clickbait clip title",
      "start_seconds": 12.4,
      "end_seconds": 48.2,
      "hook_text": "Exact opening line",
      "hook_score": 88,
      "retention_score": 84,
      "viral_score": 86,
      "story_complete": true,
      "rationale": "Why this clip hooks viewers and holds retention"
    }}
  ]
}}

Transcript:
{chr(10).join(transcript_lines)}
"""


def _analyze_with_gemini(
    segments: list[dict[str, Any]],
    scene_cuts: list[dict[str, Any]],
    max_clips: int,
    min_clip_seconds: int,
    max_clip_seconds: int,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    settings = get_settings()
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{settings.gemini_model}:generateContent"
    prompt = _llm_prompt(segments, scene_cuts, max_clips, min_clip_seconds, max_clip_seconds)
    resp = httpx.post(
        url,
        params={"key": settings.gemini_api_key},
        json={
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.3},
        },
        timeout=90.0,
    )
    if resp.status_code != 200:
        raise RuntimeError(f"Gemini API error HTTP {resp.status_code}: {resp.text[:300]}")
    data = resp.json()
    text = data["candidates"][0]["content"]["parts"][0]["text"]
    parsed = _parse_json_block(text)
    clips = parsed.get("clips") or []
    summary = {
        "summary": str(parsed.get("summary", "")),
        "topics": list(parsed.get("topics") or []),
        "engine_note": f"Analyzed by Google Gemini ({settings.gemini_model}).",
    }
    return clips, summary


def _analyze_with_openai(
    segments: list[dict[str, Any]],
    scene_cuts: list[dict[str, Any]],
    max_clips: int,
    min_clip_seconds: int,
    max_clip_seconds: int,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    settings = get_settings()
    prompt = _llm_prompt(segments, scene_cuts, max_clips, min_clip_seconds, max_clip_seconds)
    resp = httpx.post(
        "https://api.openai.com/v1/chat/completions",
        headers={"Authorization": f"Bearer {settings.openai_api_key}"},
        json={
            "model": settings.openai_model,
            "response_format": {"type": "json_object"},
            "temperature": 0.3,
            "messages": [
                {"role": "system", "content": "You return only valid JSON matching the requested schema."},
                {"role": "user", "content": prompt},
            ],
        },
        timeout=90.0,
    )
    if resp.status_code != 200:
        raise RuntimeError(f"OpenAI API error HTTP {resp.status_code}: {resp.text[:300]}")
    text = resp.json()["choices"][0]["message"]["content"]
    parsed = _parse_json_block(text)
    clips = parsed.get("clips") or []
    summary = {
        "summary": str(parsed.get("summary", "")),
        "topics": list(parsed.get("topics") or []),
        "engine_note": f"Analyzed by OpenAI ({settings.openai_model}).",
    }
    return clips, summary


def analyze_transcript_for_clips(
    *,
    segments: list[dict[str, Any]],
    scene_cuts: list[dict[str, Any]],
    video_duration: float,
    max_clips: int = 8,
    min_clip_seconds: int = 15,
    max_clip_seconds: int = 60,
    scoring_weights: dict[str, float] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any], str]:
    """Run AI analysis using Gemini, OpenAI, or transparent deterministic NLP engine."""
    engine = resolve_analysis_engine()
    weights = scoring_weights or dict(DEFAULT_SCORING_WEIGHTS)

    if engine.startswith("gemini:"):
        try:
            raw_clips, summary = _analyze_with_gemini(
                segments, scene_cuts, max_clips, min_clip_seconds, max_clip_seconds
            )
            cleaned = _validate_clips(raw_clips, video_duration, min_clip_seconds, max_clip_seconds)
            if cleaned:
                return cleaned, summary, engine
        except Exception as exc:
            logger.warning("Gemini analysis failed, falling back to rule_based_nlp: %s", exc)
            engine = "rule_based_nlp"

    if engine.startswith("openai:"):
        try:
            raw_clips, summary = _analyze_with_openai(
                segments, scene_cuts, max_clips, min_clip_seconds, max_clip_seconds
            )
            cleaned = _validate_clips(raw_clips, video_duration, min_clip_seconds, max_clip_seconds)
            if cleaned:
                return cleaned, summary, engine
        except Exception as exc:
            logger.warning("OpenAI analysis failed, falling back to rule_based_nlp: %s", exc)
            engine = "rule_based_nlp"

    clips, summary = _analyze_rule_based(
        segments=segments,
        scene_cuts=scene_cuts,
        max_clips=max_clips,
        min_clip_seconds=min_clip_seconds,
        max_clip_seconds=max_clip_seconds,
        weights=weights,
        video_duration=video_duration,
    )
    return clips, summary, "rule_based_nlp"


def _validate_clips(
    clips: list[dict[str, Any]],
    video_duration: float,
    min_clip_seconds: int,
    max_clip_seconds: int,
) -> list[dict[str, Any]]:
    valid: list[dict[str, Any]] = []
    for c in clips:
        try:
            s = max(0.0, float(c["start_seconds"]))
            e = float(c["end_seconds"])
            if video_duration > 0:
                e = min(video_duration, e)
            dur = e - s
            if dur < max(10.0, min_clip_seconds - 2.0) or dur > max_clip_seconds + 2.0:
                continue
            valid.append(
                {
                    "title": str(c.get("title", "Highlighted Clip"))[:200],
                    "start_seconds": round(s, 2),
                    "end_seconds": round(e, 2),
                    "duration_seconds": round(dur, 2),
                    "hook_text": str(c.get("hook_text", ""))[:280],
                    "hook_score": round(min(100.0, max(0.0, float(c.get("hook_score", 70)))), 1),
                    "retention_score": round(min(100.0, max(0.0, float(c.get("retention_score", 70)))), 1),
                    "viral_score": round(min(100.0, max(0.0, float(c.get("viral_score", 70)))), 1),
                    "story_complete": bool(c.get("story_complete", True)),
                    "rationale": str(c.get("rationale", "")),
                    "keywords": _extract_keywords(str(c.get("hook_text", "")) + " " + str(c.get("title", ""))),
                }
            )
        except Exception:
            continue
    return valid
