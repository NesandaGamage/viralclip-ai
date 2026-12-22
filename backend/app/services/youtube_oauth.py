"""Official Google OAuth 2.0 integration for YouTube channel connection and secure token management."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode

import httpx
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import logger
from app.core.security import decrypt_secret, encrypt_secret, generate_oauth_state
from app.models.entities import OAuthState, YouTubeConnection
from app.services.storage import log_activity

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_REVOKE_URL = "https://oauth2.googleapis.com/revoke"
YOUTUBE_CHANNELS_URL = "https://www.googleapis.com/youtube/v3/channels"

YOUTUBE_OAUTH_SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
]

SETUP_INSTRUCTIONS = (
    "1. Open Google Cloud Console -> APIs & Services -> Enable 'YouTube Data API v3' and 'YouTube Analytics API'. "
    "2. Configure the OAuth consent screen and add the scopes youtube.upload, youtube.readonly, yt-analytics.readonly. "
    "3. Create an OAuth 2.0 Client ID (Web application) with redirect URI set to GOOGLE_OAUTH_REDIRECT_URI. "
    "4. Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in your backend environment variables (never commit them)."
)


def create_authorization_url(db: Session, user_id: str, redirect_after: str = "/settings") -> str:
    """Create a Google OAuth 2.0 authorization URL with a persisted CSRF state token."""
    settings = get_settings()
    if not settings.is_google_oauth_configured:
        raise RuntimeError(
            "Google OAuth 2.0 credentials (GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET) are not configured. "
            + SETUP_INSTRUCTIONS
        )

    # Clean expired states opportunistically
    now = datetime.now(UTC)
    db.execute(delete(OAuthState).where(OAuthState.expires_at < now))

    state = generate_oauth_state()
    db.add(
        OAuthState(
            state=state,
            user_id=user_id,
            redirect_after=redirect_after if redirect_after.startswith("/") else "/settings",
            expires_at=now + timedelta(minutes=15),
        )
    )
    db.commit()

    params = {
        "client_id": settings.google_client_id,
        "redirect_uri": settings.google_oauth_redirect_uri,
        "response_type": "code",
        "scope": " ".join(YOUTUBE_OAUTH_SCOPES),
        "access_type": "offline",
        "prompt": "consent",
        "include_granted_scopes": "true",
        "state": state,
    }
    return f"{GOOGLE_AUTH_URL}?{urlencode(params)}"


async def complete_oauth_callback(db: Session, code: str, state: str) -> tuple[YouTubeConnection, str]:
    """Validate CSRF state, exchange authorization code for tokens, fetch channel, and store encrypted."""
    settings = get_settings()
    if not settings.is_google_oauth_configured:
        raise RuntimeError("Google OAuth 2.0 is not configured on the server.")

    now = datetime.now(UTC)
    oauth_state = db.get(OAuthState, state)
    if oauth_state is None:
        raise ValueError("Invalid or already-used OAuth state parameter.")
    expires_at = oauth_state.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)
    if expires_at < now:
        db.delete(oauth_state)
        db.commit()
        raise ValueError("OAuth session expired. Please try connecting again.")

    user_id = oauth_state.user_id
    redirect_after = oauth_state.redirect_after
    db.delete(oauth_state)
    db.commit()

    async with httpx.AsyncClient(timeout=20.0) as client:
        token_resp = await client.post(
            GOOGLE_TOKEN_URL,
            data={
                "code": code,
                "client_id": settings.google_client_id,
                "client_secret": settings.google_client_secret,
                "redirect_uri": settings.google_oauth_redirect_uri,
                "grant_type": "authorization_code",
            },
        )
        if token_resp.status_code != 200:
            logger.error("OAuth token exchange failed: %s %s", token_resp.status_code, token_resp.text[:200])
            raise RuntimeError(f"Failed to exchange authorization code (HTTP {token_resp.status_code}).")

        tokens = token_resp.json()
        access_token = tokens.get("access_token", "")
        refresh_token = tokens.get("refresh_token", "")
        expires_in = int(tokens.get("expires_in") or 3600)
        scope_str = str(tokens.get("scope") or " ".join(YOUTUBE_OAUTH_SCOPES))
        if not access_token:
            raise RuntimeError("Google OAuth response did not include an access_token.")

        ch_resp = await client.get(
            YOUTUBE_CHANNELS_URL,
            params={"part": "snippet,statistics", "mine": "true"},
            headers={"Authorization": f"Bearer {access_token}"},
        )
        if ch_resp.status_code != 200:
            raise RuntimeError(f"Failed to read connected YouTube channel (HTTP {ch_resp.status_code}).")
        ch_items = ch_resp.json().get("items") or []
        if not ch_items:
            raise RuntimeError("No YouTube channel was found on the authorized Google account.")
        channel = ch_items[0]

    snippet = channel.get("snippet") or {}
    stats = channel.get("statistics") or {}
    thumbs = snippet.get("thumbnails") or {}
    thumb_url = (thumbs.get("high") or thumbs.get("medium") or thumbs.get("default") or {}).get("url", "")

    conn = db.execute(
        select(YouTubeConnection).where(YouTubeConnection.user_id == user_id)
    ).scalar_one_or_none()
    if conn is None:
        conn = YouTubeConnection(
            user_id=user_id,
            channel_id=channel["id"],
            channel_title=snippet.get("title", "YouTube Channel"),
            access_token_enc=encrypt_secret(access_token),
        )
        db.add(conn)

    conn.channel_id = channel["id"]
    conn.channel_title = snippet.get("title", "YouTube Channel")
    conn.channel_handle = snippet.get("customUrl", "")
    conn.channel_thumbnail_url = thumb_url
    conn.subscriber_count = int(stats.get("subscriberCount") or 0)
    conn.video_count = int(stats.get("videoCount") or 0)
    conn.access_token_enc = encrypt_secret(access_token)
    if refresh_token:
        conn.refresh_token_enc = encrypt_secret(refresh_token)
    conn.token_expiry = now + timedelta(seconds=expires_in)
    conn.scopes = scope_str
    db.commit()
    db.refresh(conn)

    log_activity(
        db,
        user_id=user_id,
        action="youtube.connected",
        level="success",
        entity_type="youtube_connection",
        entity_id=conn.id,
        message=f"Connected YouTube channel '{conn.channel_title}' ({conn.channel_handle or conn.channel_id}).",
    )
    return conn, redirect_after


def get_valid_access_token(db: Session, conn: YouTubeConnection) -> str:
    """Return a valid YouTube OAuth access token, refreshing it securely if expired."""
    settings = get_settings()
    now = datetime.now(UTC)
    expiry = conn.token_expiry
    if expiry is not None and expiry.tzinfo is None:
        expiry = expiry.replace(tzinfo=UTC)

    if expiry is not None and expiry > now + timedelta(seconds=90):
        return decrypt_secret(conn.access_token_enc)

    if not conn.refresh_token_enc:
        raise RuntimeError("YouTube access token expired and no refresh token is stored. Reconnect your channel.")
    if not settings.is_google_oauth_configured:
        raise RuntimeError("GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET missing; cannot refresh OAuth token.")

    refresh_token = decrypt_secret(conn.refresh_token_enc)
    resp = httpx.post(
        GOOGLE_TOKEN_URL,
        data={
            "client_id": settings.google_client_id,
            "client_secret": settings.google_client_secret,
            "refresh_token": refresh_token,
            "grant_type": "refresh_token",
        },
        timeout=20.0,
    )
    if resp.status_code != 200:
        raise RuntimeError(
            f"YouTube token refresh failed (HTTP {resp.status_code}). Please reconnect your YouTube account."
        )

    data = resp.json()
    new_access = data.get("access_token", "")
    expires_in = int(data.get("expires_in") or 3600)
    if not new_access:
        raise RuntimeError("Google token refresh did not return an access_token.")

    conn.access_token_enc = encrypt_secret(new_access)
    conn.token_expiry = now + timedelta(seconds=expires_in)
    if data.get("refresh_token"):
        conn.refresh_token_enc = encrypt_secret(data["refresh_token"])
    db.commit()
    return new_access


async def disconnect_youtube(db: Session, user_id: str) -> bool:
    """Revoke stored token with Google (best-effort) and remove the connection record."""
    conn = db.execute(
        select(YouTubeConnection).where(YouTubeConnection.user_id == user_id)
    ).scalar_one_or_none()
    if conn is None:
        return False

    try:
        token_to_revoke = decrypt_secret(conn.refresh_token_enc or conn.access_token_enc)
        if token_to_revoke:
            async with httpx.AsyncClient(timeout=10.0) as client:
                await client.post(GOOGLE_REVOKE_URL, params={"token": token_to_revoke})
    except Exception as exc:
        logger.warning("Token revocation best-effort warning: %s", exc)

    channel_title = conn.channel_title
    db.delete(conn)
    db.commit()
    log_activity(
        db,
        user_id=user_id,
        action="youtube.disconnected",
        level="info",
        message=f"Disconnected YouTube channel '{channel_title}'.",
    )
    return True
