"""Tests for YouTube viral scoring logic, duration parsing, caption exports, metadata, and AI analyzer."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.services.ai_analyzer import analyze_transcript_for_clips
from app.services.caption_service import (
    build_clip_captions,
    get_preset_style,
    render_ass_subtitles,
    render_srt_subtitles,
    render_vtt_subtitles,
)
from app.services.metadata_service import generate_clip_metadata
from app.services.youtube_discovery import compute_viral_potential_score, parse_iso8601_duration


def test_parse_iso8601_duration():
    assert parse_iso8601_duration("PT14M32S") == 872
    assert parse_iso8601_duration("PT1H2M5S") == 3725
    assert parse_iso8601_duration("PT45S") == 45
    assert parse_iso8601_duration("") == 0


def test_viral_score_rewards_small_breakout_over_flat_giant_channel():
    now = datetime.now(UTC)
    small_breakout = compute_viral_potential_score(
        views=85_000,
        likes=6_200,
        comments=540,
        published_at=now - timedelta(hours=18),
        duration_seconds=900,
        channel_subscriber_count=12_000,
        channel_avg_views=5_000,
        title="Why nobody talks about this surprising 2026 physics breakthrough?",
        now=now,
    )
    flat_large = compute_viral_potential_score(
        views=120_000,
        likes=900,
        comments=40,
        published_at=now - timedelta(days=6),
        duration_seconds=180,
        channel_subscriber_count=4_000_000,
        channel_avg_views=350_000,
        title="Weekly update episode 14",
        now=now,
    )
    assert small_breakout["viral_score"] > flat_large["viral_score"]
    assert small_breakout["measured_score_component"] <= 70.0
    assert small_breakout["ai_prediction_component"] <= 30.0
    assert small_breakout["relative_performance_ratio"] > flat_large["relative_performance_ratio"]


def test_ai_analyzer_respects_sentence_boundaries():
    segments = [
        {"id": "s0", "start": 0.0, "end": 6.0, "text": "Here's why most people misunderstand quantum computing.", "words": []},
        {"id": "s1", "start": 6.0, "end": 14.0, "text": "In 2026, researchers solved a 40 percent error-rate barrier!", "words": []},
        {"id": "s2", "start": 14.0, "end": 22.0, "text": "That changed everything about scaling reliable qubits forever.", "words": []},
        {"id": "s3", "start": 22.0, "end": 30.0, "text": "Wait, let me also quickly mention sponsor announcements here.", "words": []},
        {"id": "s4", "start": 30.0, "end": 39.0, "text": "What if you could simulate a real battery molecule in 10 seconds?", "words": []},
        {"id": "s5", "start": 39.0, "end": 49.0, "text": "Scientists just proved a surprising twist nobody expected before.", "words": []},
        {"id": "s6", "start": 49.0, "end": 58.0, "text": "So remember, the bottom line is that energy storage will transform.", "words": []},
    ]
    clips, summary, engine = analyze_transcript_for_clips(
        segments=segments,
        scene_cuts=[{"timestamp": 14.2, "score": 0.65}, {"timestamp": 39.5, "score": 0.72}],
        video_duration=60.0,
        max_clips=5,
        min_clip_seconds=15,
        max_clip_seconds=35,
    )
    assert engine == "rule_based_nlp"
    assert len(clips) >= 1
    assert summary["total_sentences"] >= 5
    for clip in clips:
        assert 15.0 <= clip["duration_seconds"] <= 35.0
        assert clip["story_complete"] is True


def test_captions_and_metadata_exports():
    segs = [
        {
            "id": "0",
            "start": 5.0,
            "end": 10.0,
            "text": "The secret truth is 90 percent of teams miss this.",
            "words": [
                {"word": "The", "start": 5.0, "end": 5.3},
                {"word": "secret", "start": 5.3, "end": 5.8},
                {"word": "truth", "start": 5.8, "end": 6.2},
                {"word": "is", "start": 6.2, "end": 6.5},
                {"word": "90", "start": 6.5, "end": 7.0},
                {"word": "percent", "start": 7.0, "end": 7.6},
            ],
        }
    ]
    caps = build_clip_captions(segs, clip_start=5.0, clip_end=10.0, max_words_per_line=4)
    assert len(caps) == 2
    assert any(w["highlight"] for w in caps[0]["words"])

    style = get_preset_style("bold_viral")
    ass = render_ass_subtitles(caps, style)
    srt = render_srt_subtitles(caps, uppercase=True)
    vtt = render_vtt_subtitles(caps)
    assert "[V4+ Styles]" in ass
    assert "SECRET" in srt
    assert vtt.startswith("WEBVTT")

    meta = generate_clip_metadata(
        clip_title="Why 90% of teams miss this metric",
        hook_text="The secret truth is 90 percent of teams miss this.",
        transcript_snippet="The secret truth is 90 percent of teams miss this.",
        source_title="Engineering Leadership Deep Dive",
    )
    assert "#Shorts" in meta["hashtags"]
    assert len(meta["youtube_title"]) <= 100
