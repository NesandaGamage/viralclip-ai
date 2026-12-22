"""User registration, login, session info, and settings routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.security import create_access_token, hash_password, verify_password
from app.models.entities import DEFAULT_SCORING_WEIGHTS, User
from app.schemas.auth import (
    AuthTokenResponse,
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


@router.post("/register", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: UserRegisterRequest, db: Session = Depends(get_db)) -> AuthTokenResponse:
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
    token = create_access_token(user.id, user.email)
    return AuthTokenResponse(access_token=token, user=_serialize_user(user))


@router.post("/login", response_model=AuthTokenResponse)
def login(payload: UserLoginRequest, db: Session = Depends(get_db)) -> AuthTokenResponse:
    user = db.execute(select(User).where(User.email == payload.email)).scalar_one_or_none()
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    token = create_access_token(user.id, user.email)
    return AuthTokenResponse(access_token=token, user=_serialize_user(user))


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
