"""Authentication and user settings schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class UserRegisterRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=1, max_length=120, default="Creator")

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        cleaned = v.strip().lower()
        if "@" not in cleaned or "." not in cleaned.split("@")[-1]:
            raise ValueError("Please enter a valid email address.")
        return cleaned


class UserLoginRequest(BaseModel):
    email: str
    password: str

    @field_validator("email")
    @classmethod
    def normalize_email(cls, v: str) -> str:
        return v.strip().lower()


class UserSettingsUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=120)
    auto_publish_enabled: bool | None = None
    default_caption_preset: Literal["modern", "minimal", "bold_viral", "podcast", "documentary"] | None = None
    default_privacy_status: Literal["private", "unlisted", "public"] | None = None
    preferred_niche: str | None = Field(default=None, max_length=64)


class UserResponse(BaseModel):
    id: str
    email: str
    full_name: str
    auto_publish_enabled: bool
    default_caption_preset: str
    default_privacy_status: str
    preferred_niche: str
    scoring_weights: dict[str, float]
    created_at: datetime


class RefreshTokenRequest(BaseModel):
    refresh_token: str = Field(min_length=16, max_length=256)
    device_name: str = Field(default="", max_length=120)


class LogoutRequest(BaseModel):
    refresh_token: str | None = Field(default=None, max_length=256)


class AuthTokenResponse(BaseModel):
    access_token: str
    refresh_token: str = ""
    expires_in: int = 3600
    token_type: str = "bearer"
    user: UserResponse
