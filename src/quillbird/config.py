"""Runtime configuration, read from environment variables (prefix ``QUILLBIRD_``) or ``.env``."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="QUILLBIRD_", env_file=".env", extra="ignore")

    # Server
    host: str = "127.0.0.1"
    port: int = 8000
    data_dir: Path = Path("./data")
    # Delete visits older than this many days at startup. 0 disables automatic purging.
    retention_days: int = 30

    # Security
    # Base64 32-byte key for encrypting patient data. If unset, a key file is created at
    # `key_file` (default: <data_dir>/secret.key). Keeping the key off the data disk is safer.
    encryption_key: SecretStr | None = None
    key_file: Path | None = None
    # Sign users out after this much inactivity, and after this long regardless.
    session_idle_minutes: int = Field(default=15, ge=1, le=24 * 60)
    session_max_hours: int = Field(default=12, ge=1, le=24 * 7)
    # Require every user to set up two-factor authentication before seeing patient data.
    require_2fa: bool = False
    # Lock an account for `lockout_minutes` after this many wrong passwords in a row.
    max_failed_logins: int = Field(default=5, ge=1)
    lockout_minutes: int = Field(default=15, ge=1)
    # Serve HTTPS directly (otherwise put a TLS reverse proxy such as Caddy in front).
    tls_certfile: Path | None = None
    tls_keyfile: Path | None = None
    # Proxies trusted to set X-Forwarded-For/-Proto (comma-separated IPs, or * inside Docker).
    forwarded_allow_ips: str = "127.0.0.1"
    # Interactive API docs at /docs. Off by default to reduce what the server exposes.
    enable_api_docs: bool = False

    # Transcription
    transcriber: Literal["whisper-local", "openai-compatible", "none"] = "whisper-local"
    whisper_model: str = "base.en"
    whisper_device: str = "auto"
    whisper_compute_type: str = "default"
    # For `openai-compatible`: any server exposing POST /v1/audio/transcriptions
    # (for example a self-hosted whisper.cpp or Speaches server).
    stt_base_url: str = "http://localhost:8080/v1"
    stt_api_key: str | None = None
    stt_model: str = "whisper-1"

    # Note generation
    llm_provider: Literal["anthropic", "ollama"] = "anthropic"
    # Optional; otherwise ANTHROPIC_API_KEY or an `ant auth login` profile is used.
    # Administrators can also set it in the app (Settings > AI), where it is stored encrypted.
    anthropic_api_key: SecretStr | None = None
    anthropic_model: str = "claude-opus-5-5"
    anthropic_effort: Literal["low", "medium", "high", "xhigh", "max"] = "medium"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.1"

    max_upload_mb: int = 200

    @property
    def db_path(self) -> Path:
        return self.data_dir / "quillbird.db"

    @property
    def resolved_key_file(self) -> Path:
        return self.key_file or self.data_dir / "secret.key"


@lru_cache
def get_settings() -> Settings:
    return Settings()
