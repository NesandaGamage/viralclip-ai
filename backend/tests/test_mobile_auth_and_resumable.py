"""Tests for Capacitor CORS origins, refresh-token rotation/revocation, dashboard KPIs, and resumable chunked uploads."""

from __future__ import annotations

import subprocess
from pathlib import Path


def test_capacitor_cors_origins_allowed(client):
    for origin in ("https://localhost", "http://localhost", "capacitor://localhost", "http://127.0.0.1:5173"):
        resp = client.options(
            "/api/auth/login",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type,authorization",
            },
        )
        assert resp.status_code == 200, f"Origin {origin} rejected: {resp.status_code}"
        assert resp.headers.get("access-control-allow-origin") == origin


def test_refresh_token_rotation_and_logout_revocation(client):
    reg = client.post(
        "/api/auth/register",
        json={"email": "mobile@viralclip.dev", "password": "StrongPassword123!", "full_name": "Pixel User"},
    )
    assert reg.status_code == 201
    data = reg.json()
    refresh_1 = data["refresh_token"]
    assert len(refresh_1) >= 32
    assert data["expires_in"] > 0

    # Refresh rotates token and invalidates previous refresh token
    ref = client.post("/api/auth/refresh", json={"refresh_token": refresh_1, "device_name": "Pixel 9"})
    assert ref.status_code == 200
    refresh_2 = ref.json()["refresh_token"]
    assert refresh_2 != refresh_1

    reuse = client.post("/api/auth/refresh", json={"refresh_token": refresh_1})
    assert reuse.status_code == 401

    # Logout revokes active refresh token
    lo = client.post("/api/auth/logout", json={"refresh_token": refresh_2})
    assert lo.status_code == 200
    after_logout = client.post("/api/auth/refresh", json={"refresh_token": refresh_2})
    assert after_logout.status_code == 401


def test_dashboard_includes_viral_opportunities_and_awaiting_approval(client, auth_headers):
    res = client.get("/api/dashboard/summary", headers=auth_headers)
    assert res.status_code == 200
    body = res.json()
    assert "viral_opportunities" in body
    assert "clips_awaiting_approval" in body
    assert body["viral_opportunities"] == 0
    assert body["clips_awaiting_approval"] == 0


def test_resumable_chunked_video_upload_with_idempotent_retry(client, auth_headers, tmp_path: Path):
    src = tmp_path / "chunk_test.mp4"
    proc = subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=duration=2:size=640x360:rate=24",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p",
            str(src),
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    raw = src.read_bytes()
    mid = len(raw) // 2
    chunk_0, chunk_1 = raw[:mid], raw[mid:]

    init = client.post(
        "/api/videos/upload/init",
        headers=auth_headers,
        json={
            "filename": "pixel_recording.mp4",
            "title": "Pixel Test Upload",
            "total_size_bytes": len(raw),
            "chunk_size_bytes": max(262144, len(raw)),
        },
    )
    assert init.status_code == 201
    sid = init.json()["session_id"]

    # Out-of-order rejected
    ooo = client.put(f"/api/videos/upload/{sid}/chunk?chunk_index=1", headers=auth_headers, content=chunk_1)
    assert ooo.status_code == 409

    # Upload chunk 0 twice (idempotent retry)
    c0 = client.put(f"/api/videos/upload/{sid}/chunk?chunk_index=0", headers=auth_headers, content=chunk_0)
    assert c0.status_code == 200
    assert c0.json()["next_chunk_index"] == 1
    c0_retry = client.put(f"/api/videos/upload/{sid}/chunk?chunk_index=0", headers=auth_headers, content=chunk_0)
    assert c0_retry.status_code == 200
    assert c0_retry.json()["received_bytes"] == len(chunk_0)

    # Upload chunk 1 and finalize
    c1 = client.put(f"/api/videos/upload/{sid}/chunk?chunk_index=1", headers=auth_headers, content=chunk_1)
    assert c1.status_code == 200
    assert c1.json()["progress_percent"] == 100.0

    done = client.post(f"/api/videos/upload/{sid}/complete", headers=auth_headers)
    assert done.status_code == 201
    vid = done.json()
    assert vid["width"] == 640
    assert vid["height"] == 360
    assert vid["rights_confirmed"] is False
