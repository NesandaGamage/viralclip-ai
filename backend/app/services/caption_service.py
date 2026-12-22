"""Caption presets, word/phrase synchronization, keyword highlighting, and ASS/SRT/VTT generation."""

from __future__ import annotations

import re
from typing import Any

# Safe zones tailored for YouTube Shorts (1080x1920):
# Top UI ~180px, Bottom title/audio bar ~360px, Right action rail ~140px
CAPTION_PRESETS: dict[str, dict[str, Any]] = {
    "modern": {
        "label": "Modern",
        "description": "Clean high-contrast sans with vibrant keyword highlight.",
        "font_family": "DejaVu Sans",
        "font_size": 64,
        "primary_color": "#FFFFFF",
        "highlight_color": "#38BDF8",
        "outline_color": "#0A0A0C",
        "outline_width": 4.0,
        "background_opacity": 0.35,
        "position": "bottom_safe",
        "margin_v": 410,
        "uppercase": False,
        "bold": True,
        "animation": "highlight",
        "max_words_per_line": 4,
    },
    "minimal": {
        "label": "Minimal",
        "description": "Subtle Apple-style editorial subtitles with crisp legibility.",
        "font_family": "Liberation Sans",
        "font_size": 52,
        "primary_color": "#F8FAFC",
        "highlight_color": "#FFFFFF",
        "outline_color": "#111827",
        "outline_width": 2.5,
        "background_opacity": 0.45,
        "position": "bottom_safe",
        "margin_v": 390,
        "uppercase": False,
        "bold": False,
        "animation": "fade",
        "max_words_per_line": 6,
    },
    "bold_viral": {
        "label": "Bold Viral",
        "description": "Punchy uppercase word-pop captions built for rapid scroll-stopping hooks.",
        "font_family": "DejaVu Sans",
        "font_size": 78,
        "primary_color": "#FFFFFF",
        "highlight_color": "#FFD60A",
        "outline_color": "#000000",
        "outline_width": 6.5,
        "background_opacity": 0.0,
        "position": "center",
        "margin_v": 640,
        "uppercase": True,
        "bold": True,
        "animation": "pop",
        "max_words_per_line": 3,
    },
    "podcast": {
        "label": "Podcast",
        "description": "Conversational warm phrasing optimized for multi-speaker interviews.",
        "font_family": "Liberation Sans",
        "font_size": 58,
        "primary_color": "#F9FAFB",
        "highlight_color": "#34D399",
        "outline_color": "#09090B",
        "outline_width": 4.5,
        "background_opacity": 0.55,
        "position": "bottom_safe",
        "margin_v": 420,
        "uppercase": False,
        "bold": True,
        "animation": "highlight",
        "max_words_per_line": 4,
    },
    "documentary": {
        "label": "Documentary",
        "description": "Cinematic serif-clean lower-third framing for science, news, and essays.",
        "font_family": "DejaVu Serif",
        "font_size": 50,
        "primary_color": "#F3F4F6",
        "highlight_color": "#FBBF24",
        "outline_color": "#000000",
        "outline_width": 3.0,
        "background_opacity": 0.6,
        "position": "bottom_safe",
        "margin_v": 400,
        "uppercase": False,
        "bold": False,
        "animation": "fade",
        "max_words_per_line": 6,
    },
}

_IMPACT_WORDS = {
    "secret", "truth", "never", "always", "why", "how", "million", "billion", "percent",
    "shocking", "mistake", "warning", "breakthrough", "first", "only", "most", "best",
    "worst", "crazy", "insane", "future", "stop", "listen", "actually", "nobody",
    "impossible", "discovered", "proven", "revealed", "changed", "everything",
}


def get_preset_style(preset: str) -> dict[str, Any]:
    return dict(CAPTION_PRESETS.get(preset, CAPTION_PRESETS["modern"]))


def _is_keyword(word: str) -> bool:
    clean = re.sub(r"[^a-zA-Z0-9%]", "", word).lower()
    if not clean:
        return False
    if any(ch.isdigit() for ch in clean):
        return True
    return clean in _IMPACT_WORDS


def build_clip_captions(
    transcript_segments: list[dict[str, Any]],
    clip_start: float,
    clip_end: float,
    max_words_per_line: int = 4,
) -> list[dict[str, Any]]:
    """Slice transcript segments to [clip_start, clip_end] with clip-relative timestamps and keyword flags."""
    raw_words: list[dict[str, Any]] = []

    for seg in transcript_segments:
        s_start = float(seg.get("start", 0.0))
        s_end = float(seg.get("end", s_start))
        if s_end < clip_start or s_start > clip_end:
            continue

        seg_words = seg.get("words") or []
        if seg_words:
            for w in seg_words:
                ws = float(w.get("start", s_start))
                we = float(w.get("end", s_end))
                if we <= clip_start or ws >= clip_end:
                    continue
                token = str(w.get("word", "")).strip()
                if not token:
                    continue
                raw_words.append(
                    {
                        "word": token,
                        "start": round(max(0.0, ws - clip_start), 3),
                        "end": round(max(0.05, min(clip_end - clip_start, we - clip_start)), 3),
                        "highlight": _is_keyword(token),
                    }
                )
        else:
            # Interpolate evenly when segment lacks per-word timings
            tokens = [t for t in str(seg.get("text", "")).split() if t.strip()]
            if not tokens:
                continue
            ov_start = max(clip_start, s_start)
            ov_end = min(clip_end, s_end)
            span = max(0.2, ov_end - ov_start)
            step = span / len(tokens)
            for idx, tok in enumerate(tokens):
                ws = ov_start + idx * step
                we = ws + step
                raw_words.append(
                    {
                        "word": tok,
                        "start": round(max(0.0, ws - clip_start), 3),
                        "end": round(min(clip_end - clip_start, we - clip_start), 3),
                        "highlight": _is_keyword(tok),
                    }
                )

    captions: list[dict[str, Any]] = []
    chunk: list[dict[str, Any]] = []
    max_w = max(2, min(8, max_words_per_line))

    def flush_chunk() -> None:
        if not chunk:
            return
        idx = len(captions)
        captions.append(
            {
                "id": f"cap-{idx}",
                "start": chunk[0]["start"],
                "end": max(chunk[0]["start"] + 0.25, chunk[-1]["end"]),
                "text": " ".join(w["word"] for w in chunk),
                "words": list(chunk),
            }
        )
        chunk.clear()

    for w in raw_words:
        chunk.append(w)
        ends_sentence = w["word"].endswith((".", "!", "?", ","))
        if len(chunk) >= max_w or (ends_sentence and len(chunk) >= max(2, max_w - 1)):
            flush_chunk()
    flush_chunk()
    return captions


def _hex_to_ass_color(hex_color: str, alpha_0_to_1: float = 0.0) -> str:
    """Convert #RRGGBB and transparency (0=opaque, 1=transparent) to ASS &HAABBGGRR."""
    c = (hex_color or "#FFFFFF").lstrip("#")
    if len(c) != 6:
        c = "FFFFFF"
    r, g, b = c[0:2], c[2:4], c[4:6]
    alpha_byte = int(round(max(0.0, min(1.0, alpha_0_to_1)) * 255))
    return f"&H{alpha_byte:02X}{b.upper()}{g.upper()}{r.upper()}"


def _format_ass_time(seconds: float) -> str:
    s = max(0.0, seconds)
    hours = int(s // 3600)
    minutes = int((s % 3600) // 60)
    secs = int(s % 60)
    cs = int(round((s - int(s)) * 100))
    if cs >= 100:
        cs = 99
    return f"{hours}:{minutes:02d}:{secs:02d}.{cs:02d}"


def _format_srt_time(seconds: float, comma: bool = True) -> str:
    s = max(0.0, seconds)
    hours = int(s // 3600)
    minutes = int((s % 3600) // 60)
    secs = int(s % 60)
    ms = int(round((s - int(s)) * 1000))
    if ms >= 1000:
        ms = 999
    sep = "," if comma else "."
    return f"{hours:02d}:{minutes:02d}:{secs:02d}{sep}{ms:03d}"


def _escape_ass(text: str) -> str:
    return text.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}").replace("\n", "\\N")


def render_ass_subtitles(captions: list[dict[str, Any]], style: dict[str, Any], width: int = 1080, height: int = 1920) -> str:
    """Generate ASS subtitle script with safe YouTube Shorts margins, keyword colors, and animations."""
    font_family = style.get("font_family", "DejaVu Sans")
    font_size = int(style.get("font_size", 64))
    primary = _hex_to_ass_color(style.get("primary_color", "#FFFFFF"), 0.0)
    highlight = _hex_to_ass_color(style.get("highlight_color", "#FFD60A"), 0.0)
    outline = _hex_to_ass_color(style.get("outline_color", "#000000"), 0.0)
    outline_w = float(style.get("outline_width", 4.0))
    bg_opacity = float(style.get("background_opacity", 0.35))
    back_col = _hex_to_ass_color("#000000", 1.0 - max(0.0, min(1.0, bg_opacity)))
    border_style = 3 if bg_opacity >= 0.25 else 1
    bold_flag = -1 if style.get("bold", True) else 0
    uppercase = bool(style.get("uppercase", False))
    animation = style.get("animation", "highlight")
    position = style.get("position", "bottom_safe")
    margin_v = int(style.get("margin_v", 410))

    # Alignment: 2=bottom-center, 5=middle-center, 8=top-center
    if position == "top_safe":
        alignment = 8
        margin_v = max(210, min(600, margin_v))
    elif position == "center":
        alignment = 5
        margin_v = 0
    else:
        alignment = 2
        margin_v = max(340, min(760, margin_v))

    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{font_family},{font_size},{primary},{highlight},{outline},{back_col},{bold_flag},0,0,0,100,100,1,0,{border_style},{outline_w:.1f},1,{alignment},80,140,{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

    lines: list[str] = []
    for cap in captions:
        start_s = _format_ass_time(float(cap.get("start", 0.0)))
        end_s = _format_ass_time(float(cap.get("end", 0.5)))
        words = cap.get("words") or []

        if words:
            parts: list[str] = []
            for w in words:
                tok = str(w.get("word", ""))
                if uppercase:
                    tok = tok.upper()
                tok_esc = _escape_ass(tok)
                if w.get("highlight"):
                    parts.append(f"{{\\c{highlight}\\b1}}{tok_esc}{{\\c{primary}\\b{1 if bold_flag else 0}}}")
                else:
                    parts.append(tok_esc)
            body = " ".join(parts)
        else:
            txt = str(cap.get("text", ""))
            body = _escape_ass(txt.upper() if uppercase else txt)

        if animation == "pop":
            prefix = r"{\fscx90\fscy90\t(0,110,\fscx108\fscy108)\t(110,210,\fscx100\fscy100)}"
        elif animation == "fade":
            prefix = r"{\fad(120,120)}"
        else:
            prefix = r"{\fad(70,70)}"

        lines.append(f"Dialogue: 0,{start_s},{end_s},Default,,0,0,0,,{prefix}{body}")

    return header + "\n".join(lines) + "\n"


def render_srt_subtitles(captions: list[dict[str, Any]], uppercase: bool = False) -> str:
    blocks: list[str] = []
    for idx, cap in enumerate(captions, start=1):
        start_s = _format_srt_time(float(cap.get("start", 0.0)), comma=True)
        end_s = _format_srt_time(float(cap.get("end", 0.5)), comma=True)
        text = str(cap.get("text", "")).strip()
        if uppercase:
            text = text.upper()
        blocks.append(f"{idx}\n{start_s} --> {end_s}\n{text}\n")
    return "\n".join(blocks)


def render_vtt_subtitles(captions: list[dict[str, Any]], uppercase: bool = False) -> str:
    blocks = ["WEBVTT\n"]
    for cap in captions:
        start_s = _format_srt_time(float(cap.get("start", 0.0)), comma=False)
        end_s = _format_srt_time(float(cap.get("end", 0.5)), comma=False)
        text = str(cap.get("text", "")).strip()
        if uppercase:
            text = text.upper()
        blocks.append(f"{start_s} --> {end_s}\n{text}\n")
    return "\n".join(blocks)
