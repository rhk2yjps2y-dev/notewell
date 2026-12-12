"""Runtime configuration, read from environment variables (prefix ``QUILLBIRD_``) or ``.env``."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="QUILLBIRD_", env_file=".env", extra="ignore")

    # Server
    host: str = "127.0.0.1"
    port: int = 8000
    data_dir: Path = Path("./data")
    # Delete visits older than this many days at startup. 0 disables automatic purging.
    retention_days: int = 30
    # Optional shared secret. When set, /api requests must send `Authorization: Bearer <token>`.
    api_token: str | None = None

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
    anthropic_model: str = "claude-opus-5-5"
    anthropic_effort: Literal["low", "medium", "high", "xhigh", "max"] = "medium"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.1"

    max_upload_mb: int = 200

    @property
    def db_path(self) -> Path:
        return self.data_dir / "quillbird.db"


@lru_cache
def get_settings() -> Settings:
    return Settings()
