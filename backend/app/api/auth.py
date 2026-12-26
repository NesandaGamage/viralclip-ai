"""User registration, login, refresh-token rotation, logout, session info, and settings routes."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import (
    create_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    verify_password,
)
from app.models.entities import DEFAULT_SCORING_WEIGHTS, RefreshToken, User
from app.schemas.auth import (
    AuthTokenResponse,
    LogoutRequest,
    RefreshTokenRequest,
    UserLoginRequest,
    UserRegisterRequest,
    UserResponse,
    UserSettingsUpdate,
)
from app.services.storage import log_activity

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _serialize_user(user: User) -> UserResponse:
    return UserResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        auto_publish_enabled=user.auto_publish_enabled,
        default_caption_preset=user.default_caption_preset,
        default_privacy_status=user.default_privacy_status,
        preferred_niche=user.preferred_niche,
        scoring_weights=dict(user.scoring_weights_json or DEFAULT_SCORING_WEIGHTS),
        created_at=user.created_at,
    )


def _issue_session_tokens(db: Session, user: User, device_name: str = "") -> AuthTokenResponse:
    settings = get_settings()
    access_token = create_access_token(user.id, user.email)
    raw_refresh = generate_refresh_token()
    expires_at = datetime.now(UTC) + timedelta(days=settings.refresh_token_expire_days)
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=hash_refresh_token(raw_refresh),
            device_name=device_name[:120],
            expires_at=expires_at,
        )
    )
    db.commit()
    return AuthTokenResponse(
        access_token=access_token,
        refresh_token=raw_refresh,
        expires_in=settings.jwt_expire_minutes * 60,
        user=_serialize_user(user),
    )


@router.post("/register", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED)
def register(
    payload: UserRegisterRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> AuthTokenResponse:
    existing = db.execute(select(User).where(User.email == payload.email)).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    user = User(
        email=payload.email,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name.strip(),
        scoring_weights_json=dict(DEFAULT_SCORING_WEIGHTS),
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    log_activity(db, user.id, "auth.registered", f"Created creator account for {user.email}.", level="success")
    device = request.headers.get("User-Agent", "")[:120]
    return _issue_session_tokens(db, user, device_name=device)


@router.post("/login", response_model=AuthTokenResponse)
def login(
    payload: UserLoginRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> AuthTokenResponse:
    user = db.execute(select(User).where(User.email == payload.email)).scalar_one_or_none()
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password. Please verify your credentials and try again.",
        )
    device = request.headers.get("User-Agent", "")[:120]
    return _issue_session_tokens(db, user, device_name=device)


@router.post("/refresh", response_model=AuthTokenResponse)
def refresh_session(payload: RefreshTokenRequest, db: Session = Depends(get_db)) -> AuthTokenResponse:
    """Rotate a valid refresh token and issue a fresh short-lived JWT access token."""
    token_hash = hash_refresh_token(payload.refresh_token)
    row = db.execute(select(RefreshToken).where(RefreshToken.token_hash == token_hash)).scalar_one_or_none()
    if row is None or row.revoked:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session refresh token is invalid or revoked. Please sign in again.",
        )
    expires_at = row.expires_at if row.expires_at.tzinfo else row.expires_at.replace(tzinfo=UTC)
    if expires_at <= datetime.now(UTC):
        row.revoked = True
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired. Please sign in again.",
        )
    user = db.get(User, row.user_id)
    if user is None:
        row.revoked = True
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account not found.",
        )
    # Single-use rotation
    row.revoked = True
    db.commit()
    return _issue_session_tokens(db, user, device_name=payload.device_name or row.device_name)


@router.post("/logout")
def logout(payload: LogoutRequest, db: Session = Depends(get_db)) -> dict:
    """Revoke the supplied refresh token so logged-out sessions cannot silently renew."""
    if payload.refresh_token:
        token_hash = hash_refresh_token(payload.refresh_token)
        row = db.execute(select(RefreshToken).where(RefreshToken.token_hash == token_hash)).scalar_one_or_none()
        if row is not None and not row.revoked:
            row.revoked = True
            db.commit()
    return {"logged_out": True}


@router.get("/me", response_model=UserResponse)
def me(user: User = Depends(get_current_user)) -> UserResponse:
    return _serialize_user(user)


@router.patch("/settings", response_model=UserResponse)
def update_settings(
    payload: UserSettingsUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserResponse:
    if payload.full_name is not None:
        user.full_name = payload.full_name.strip()
    if payload.auto_publish_enabled is not None:
        user.auto_publish_enabled = payload.auto_publish_enabled
    if payload.default_caption_preset is not None:
        user.default_caption_preset = payload.default_caption_preset
    if payload.default_privacy_status is not None:
        user.default_privacy_status = payload.default_privacy_status
    if payload.preferred_niche is not None:
        user.preferred_niche = payload.preferred_niche
    db.commit()
    db.refresh(user)
    log_activity(db, user.id, "settings.updated", "Updated creator workspace preferences.", level="info")
    return _serialize_user(user)
