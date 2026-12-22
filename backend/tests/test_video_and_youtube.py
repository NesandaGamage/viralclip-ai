"""Real end-to-end FFmpeg + OpenCV video upload, rights gating, caption editing, and 9:16 render test."""

from __future__ import annotations

import subprocess
from pathlib import Path

from app.core.security import decrypt_secret, encrypt_secret
from app.services.scene_detector import detect_scene_cuts
from app.services.video_processor import probe_video_metadata, render_vertical_short


def _generate_synthetic_video(path: Path, duration: int = 4) -> None:
    cmd = [
        "ffmpeg",
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"testsrc2=duration={duration}:size=1280x720:rate=24",
        "-f",
        "lavfi",
        "-i",
        f"sine=frequency=440:duration={duration}",
        "-c:v",
        "libx264",
        "-preset",
        "ultrafast",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        str(path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stderr


def test_real_ffmpeg_opencv_vertical_render_and_api_rights_gate(client, auth_headers, tmp_path):
    src_mp4 = tmp_path / "sample_source.mp4"
    _generate_synthetic_video(src_mp4, duration=3)

    meta = probe_video_metadata(str(src_mp4))
    assert meta["width"] == 1280
    assert meta["height"] == 720
    assert meta["has_audio"] is True

    cuts = detect_scene_cuts(str(src_mp4))
    assert isinstance(cuts, list)

    # Direct vertical render with burned-in ASS captions (1080x1920, no black bars)
    out_mp4, out_thumb = render_vertical_short(
        source_path=str(src_mp4),
        start_seconds=0.0,
        end_seconds=2.5,
        crop_mode="auto_track",
        captions=[
            {
                "id": "c0",
                "start": 0.2,
                "end": 2.2,
                "text": "ViralClip AI real render test",
                "words": [
                    {"word": "ViralClip", "start": 0.2, "end": 0.7, "highlight": True},
                    {"word": "AI", "start": 0.7, "end": 1.0, "highlight": True},
                    {"word": "test", "start": 1.0, "end": 2.2, "highlight": False},
                ],
            }
        ],
        caption_style={"font_size": 60, "position": "bottom_safe", "margin_v": 400, "animation": "pop"},
        burn_captions=True,
        output_dir=tmp_path,
    )
    assert out_mp4.exists() and out_thumb.exists()
    out_meta = probe_video_metadata(str(out_mp4))
    assert out_meta["width"] == 1080
    assert out_meta["height"] == 1920
    assert out_meta["has_audio"] is True

    # API upload without rights confirmation -> analyze must be forbidden (403)
    with src_mp4.open("rb") as f:
        up = client.post(
            "/api/videos/upload",
            headers=auth_headers,
            files={"file": ("demo.mp4", f, "video/mp4")},
            data={"title": "Demo Source", "rights_confirmed": "false"},
        )
    assert up.status_code == 201
    vid_id = up.json()["id"]
    assert up.json()["rights_confirmed"] is False

    blocked = client.post(f"/api/videos/{vid_id}/analyze", headers=auth_headers, json={})
    assert blocked.status_code == 403

    # Confirm rights -> analyze queues cleanly
    confirmed = client.post(
        f"/api/videos/{vid_id}/confirm-rights",
        headers=auth_headers,
        json={"confirmed": True, "rights_basis": "owned", "rights_notes": "My original recording."},
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["rights_confirmed"] is True

    queued = client.post(f"/api/videos/{vid_id}/analyze", headers=auth_headers, json={"max_clips": 4})
    assert queued.status_code == 202
    assert queued.json()["status"] == "queued"


def test_discovery_and_oauth_honestly_require_credentials(client, auth_headers):
    # Without YOUTUBE_API_KEY, discovery returns 503 with clear explanation (no mock data)
    disc = client.post("/api/discovery/search", headers=auth_headers, json={"niche": "Technology"})
    assert disc.status_code == 503
    assert "YOUTUBE_API_KEY" in disc.json()["detail"]

    # Without GOOGLE_CLIENT_ID/SECRET, OAuth start returns 503 and status reports unconfigured
    yt_status = client.get("/api/youtube/status", headers=auth_headers)
    assert yt_status.status_code == 200
    assert yt_status.json()["connected"] is False
    assert yt_status.json()["oauth_configured"] is False

    oauth = client.post("/api/youtube/oauth/start", headers=auth_headers)
    assert oauth.status_code == 503

    # Verify secret encryption round-trip works properly
    secret_val = "ya29.test-refresh-token-example"
    enc = encrypt_secret(secret_val)
    assert enc != secret_val
    assert decrypt_secret(enc) == secret_val
