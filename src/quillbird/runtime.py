"""Settings administrators can change in the app (Settings > AI), applied without a restart.

Values set here override the environment/.env defaults. The Claude API key is stored
encrypted with the same key as patient data.
"""

from __future__ import annotations

import threading
from typing import Any

from pydantic import SecretStr

from .config import Settings
from .crypto import FieldCipher
from .db import Database
from .llm import NoteGenerator, make_generator
from .transcription import Transcriber, make_transcriber

AI_FIELDS = (
    "llm_provider",
    "anthropic_model",
    "anthropic_api_key",
    "ollama_base_url",
    "ollama_model",
)
SECRET_FIELDS = {"anthropic_api_key"}


class SettingsStore:
    def __init__(self, db: Database, cipher: FieldCipher) -> None:
        self.db, self.cipher = db, cipher

    def load(self) -> dict[str, Any]:
        with self.db.conn() as c:
            rows = c.execute("SELECT key, value FROM app_settings").fetchall()
        out: dict[str, Any] = {}
        for row in rows:
            key, value = row["key"], row["value"]
            if key not in AI_FIELDS:
                continue
            if key in SECRET_FIELDS:
                value = SecretStr(self.cipher.decrypt(value, f"setting:{key}"))
            out[key] = value
        return out

    def save(self, values: dict[str, Any]) -> None:
        with self.db.conn() as c:
            for key, value in values.items():
                if key not in AI_FIELDS:
                    raise ValueError(f"Unknown setting {key}")
                if value is None:
                    c.execute("DELETE FROM app_settings WHERE key = ?", (key,))
                    continue
                if isinstance(value, SecretStr):
                    value = value.get_secret_value()
                text = str(value)
                if key in SECRET_FIELDS:
                    text = self.cipher.encrypt(text, f"setting:{key}")
                c.execute(
                    "INSERT INTO app_settings (key, value) VALUES (?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                    (key, text),
                )


class Providers:
    """The current transcriber and note generator. Rebuilt when settings change."""

    def __init__(
        self,
        base: Settings,
        store: SettingsStore,
        transcriber: Transcriber | None = None,
        generator: NoteGenerator | None = None,
    ) -> None:
        self.base, self.store = base, store
        self._lock = threading.Lock()
        self._fixed_generator = generator  # injected (tests): never replaced
        self.settings = self._effective()
        self.stt = transcriber or make_transcriber(self.settings)
        self.llm = generator or make_generator(self.settings)

    def _effective(self) -> Settings:
        return self.base.model_copy(update=self.store.load())

    def reload(self) -> None:
        with self._lock:
            self.settings = self._effective()
            if self._fixed_generator is None:
                self.llm = make_generator(self.settings)

    def public(self) -> dict[str, Any]:
        s = self.settings
        key = s.anthropic_api_key.get_secret_value() if s.anthropic_api_key else ""
        return {
            "llm_provider": s.llm_provider,
            "anthropic_model": s.anthropic_model,
            "anthropic_key_set": bool(key),
            # Only the last 4 characters, so an admin can tell which key is in use.
            "anthropic_key_hint": f"…{key[-4:]}" if len(key) >= 12 else "",
            "ollama_base_url": s.ollama_base_url,
            "ollama_model": s.ollama_model,
            "transcriber": self.stt.name,
            "whisper_model": s.whisper_model if self.stt.name == "whisper-local" else "",
        }
