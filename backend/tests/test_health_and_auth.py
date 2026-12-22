"""Tests for system readiness, authentication, settings, and honest dashboard zero-states."""

from __future__ import annotations


def test_health_and_config_status(client):
    h = client.get("/health")
    assert h.status_code == 200
    assert h.json()["status"] == "ok"

    cfg = client.get("/api/config/status")
    assert cfg.status_code == 200
    body = cfg.json()
    assert body["media"]["ffmpeg_available"] is True
    assert body["media"]["opencv_available"] is True
    assert body["youtube"]["discovery_api_configured"] is False
    assert body["youtube"]["oauth_configured"] is False
    assert len(body["caption_presets"]) == 5


def test_register_login_me_and_settings(client):
    reg = client.post(
        "/api/auth/register",
        json={"email": "test@viralclip.dev", "password": "Password1234", "full_name": "Sam"},
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]

    # Duplicate email blocked
    dup = client.post(
        "/api/auth/register",
        json={"email": "test@viralclip.dev", "password": "Password1234", "full_name": "Sam"},
    )
    assert dup.status_code == 409

    # Bad password rejected
    bad = client.post("/api/auth/login", json={"email": "test@viralclip.dev", "password": "wrong"})
    assert bad.status_code == 401

    headers = {"Authorization": f"Bearer {token}"}
    me = client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["email"] == "test@viralclip.dev"

    upd = client.patch(
        "/api/auth/settings",
        headers=headers,
        json={"default_caption_preset": "bold_viral", "default_privacy_status": "unlisted"},
    )
    assert upd.status_code == 200
    assert upd.json()["default_caption_preset"] == "bold_viral"
    assert upd.json()["default_privacy_status"] == "unlisted"


def test_dashboard_reports_zero_not_fake_stats(client, auth_headers):
    res = client.get("/api/dashboard/summary", headers=auth_headers)
    assert res.status_code == 200
    data = res.json()
    assert data["videos_discovered_this_week"] == 0
    assert data["videos_analyzed"] == 0
    assert data["clips_generated"] == 0
    assert data["shorts_uploaded"] == 0
    assert data["total_views_on_shorts"] == 0
    assert data["upload_success_rate"] == 0.0
