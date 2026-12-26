"""Application settings loaded from environment variables."""

from __future__ import annotations

import os
import secrets
from functools import lru_cache
from pathlib import Path
from typing import Literal

from cryptography.fernet import Fernet
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed environment settings for ViralClip AI."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "ViralClip AI"
    app_env: Literal["development", "staging", "production", "test"] = "development"
    app_debug: bool = True
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    frontend_url: str = "http://localhost:5173"
    backend_public_url: str = "http://localhost:8000"
    cors_origins: str = (
        "http://localhost:5173,http://127.0.0.1:5173,"
        "https://localhost,http://localhost,capacitor://localhost"
    )

    jwt_secret_key: str = ""
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60
    refresh_token_expire_days: int = 30
    token_encryption_key: str = ""

    database_url: str = "sqlite:///./data/viralclip.db"

    media_storage_dir: str = "./data/media"
    max_upload_mb: int = 1024
    ffmpeg_binary: str = "ffmpeg"
    ffprobe_binary: str = "ffprobe"

    youtube_api_key: str = ""
    youtube_daily_quota_limit: int = 10000

    google_client_id: str = ""
    google_client_secret: str = ""
    google_oauth_redirect_uri: str = "http://localhost:8000/api/youtube/oauth/callback"

    whisper_provider: Literal["auto", "faster_whisper", "openai_api", "disabled"] = "auto"
    whisper_model_size: str = "base"
    whisper_device: str = "cpu"
    whisper_compute_type: str = "int8"

    ai_analysis_provider: Literal["auto", "gemini", "openai", "rule_based"] = "auto"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"

    worker_poll_interval_seconds: int = 3
    worker_max_retries: int = 3
    run_embedded_worker: bool = True
    scheduler_interval_seconds: int = 30

    @field_validator("database_url", mode="before")
    @classmethod
    def normalize_postgres_url(cls, value: str) -> str:
        """Convert postgres:// or postgresql:// URLs to psycopg v3 dialect."""
        if not value:
            return "sqlite:///./data/viralclip.db"
        if value.startswith("postgres://"):
            return "postgresql+psycopg://" + value[len("postgres://") :]
        if value.startswith("postgresql://") and "+psycopg" not in value:
            return "postgresql+psycopg://" + value[len("postgresql://") :]
        return value

    @property
    def cors_origin_list(self) -> list[str]:
        origins = [item.strip() for item in self.cors_origins.split(",") if item.strip()]
        if self.frontend_url and self.frontend_url not in origins:
            origins.append(self.frontend_url)
        return origins

    @property
    def media_path(self) -> Path:
        path = Path(self.media_storage_dir).resolve()
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def data_path(self) -> Path:
        path = Path("./data").resolve()
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def is_youtube_discovery_configured(self) -> bool:
        return bool(self.youtube_api_key and not self.youtube_api_key.startswith("CHANGE_ME"))

    @property
    def is_google_oauth_configured(self) -> bool:
        return bool(
            self.google_client_id
            and self.google_client_secret
            and not self.google_client_id.startswith("CHANGE_ME")
            and not self.google_client_secret.startswith("CHANGE_ME")
        )

    @property
    def is_gemini_configured(self) -> bool:
        return bool(self.gemini_api_key and not self.gemini_api_key.startswith("CHANGE_ME"))

    @property
    def is_openai_configured(self) -> bool:
        return bool(self.openai_api_key and not self.openai_api_key.startswith("CHANGE_ME"))

    def resolve_jwt_secret(self) -> str:
        """Return configured JWT secret or persist a local dev secret file."""
        if self.jwt_secret_key and not self.jwt_secret_key.startswith("CHANGE_ME"):
            return self.jwt_secret_key
        if self.app_env == "production":
            raise RuntimeError("JWT_SECRET_KEY must be set in production.")
        key_file = self.data_path / ".dev_jwt_secret"
        if key_file.exists():
            return key_file.read_text(encoding="utf-8").strip()
        generated = secrets.token_urlsafe(48)
        key_file.write_text(generated, encoding="utf-8")
        try:
            os.chmod(key_file, 0o600)
        except OSError:
            pass
        return generated

    def resolve_fernet_key(self) -> bytes:
        """Return configured Fernet key or persist a local dev encryption key."""
        if self.token_encryption_key and not self.token_encryption_key.startswith("CHANGE_ME"):
            return self.token_encryption_key.encode("utf-8")
        if self.app_env == "production":
            raise RuntimeError("TOKEN_ENCRYPTION_KEY must be set in production.")
        key_file = self.data_path / ".dev_fernet_key"
        if key_file.exists():
            return key_file.read_bytes().strip()
        generated = Fernet.generate_key()
        key_file.write_bytes(generated)
        try:
            os.chmod(key_file, 0o600)
        except OSError:
            pass
        return generated


@lru_cache
def get_settings() -> Settings:
    return Settings()
