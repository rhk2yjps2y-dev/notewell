"""Speech-to-text backends."""

from __future__ import annotations

import logging
import tempfile
import threading
from pathlib import Path
from typing import Any, Protocol

import httpx

from .config import Settings

log = logging.getLogger("quillbird")


class TranscriptionError(RuntimeError):
    pass


class Transcriber(Protocol):
    name: str

    def transcribe(self, audio: bytes, filename: str) -> str: ...


class LocalWhisper:
    """faster-whisper running on this machine. Audio never leaves the host."""

    name = "whisper-local"

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._model: Any = None
        self._lock = threading.Lock()

    def _load(self) -> Any:
        with self._lock:
            if self._model is None:
                try:
                    from faster_whisper import WhisperModel
                except ImportError as e:  # pragma: no cover - depends on optional extra
                    raise TranscriptionError(
                        "faster-whisper is not installed. Run `pip install 'quillbird[local]'` "
                        "or set QUILLBIRD_TRANSCRIBER to another backend."
                    ) from e
                try:
                    self._model = WhisperModel(
                        self.settings.whisper_model,
                        device=self.settings.whisper_device,
                        compute_type=self.settings.whisper_compute_type,
                        download_root=str(self.settings.data_dir / "models"),
                    )
                except Exception as e:
                    log.exception("Could not load Whisper model")
                    raise TranscriptionError(
                        f"Could not load Whisper model '{self.settings.whisper_model}'. "
                        "The first run downloads it from Hugging Face, so check your internet "
                        "connection, or pre-download the model into the data directory."
                    ) from e
            return self._model

    def transcribe(self, audio: bytes, filename: str) -> str:
        model = self._load()
        suffix = Path(filename).suffix or ".webm"
        with tempfile.NamedTemporaryFile(suffix=suffix) as tmp:
            tmp.write(audio)
            tmp.flush()
            try:
                segments, _info = model.transcribe(tmp.name, vad_filter=True, beam_size=5)
                return " ".join(s.text.strip() for s in segments).strip()
            except Exception as e:
                log.exception("Whisper transcription failed")
                raise TranscriptionError(
                    "Could not transcribe this audio. Is it a supported audio format?"
                ) from e


class OpenAICompatibleSTT:
    """Any server implementing POST /v1/audio/transcriptions (whisper.cpp, Speaches, etc.)."""

    name = "openai-compatible"

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def transcribe(self, audio: bytes, filename: str) -> str:
        headers = {}
        if self.settings.stt_api_key:
            headers["Authorization"] = f"Bearer {self.settings.stt_api_key}"
        url = self.settings.stt_base_url.rstrip("/") + "/audio/transcriptions"
        try:
            r = httpx.post(
                url,
                headers=headers,
                data={"model": self.settings.stt_model, "response_format": "json"},
                files={"file": (filename, audio)},
                timeout=600,
            )
            r.raise_for_status()
        except httpx.HTTPError as e:
            raise TranscriptionError(f"Transcription server error: {e}") from e
        return str(r.json().get("text", "")).strip()


class NoTranscriber:
    name = "none"

    def transcribe(self, audio: bytes, filename: str) -> str:
        raise TranscriptionError(
            "Transcription is disabled (QUILLBIRD_TRANSCRIBER=none). Paste a transcript instead."
        )


def make_transcriber(settings: Settings) -> Transcriber:
    if settings.transcriber == "whisper-local":
        return LocalWhisper(settings)
    if settings.transcriber == "openai-compatible":
        return OpenAICompatibleSTT(settings)
    return NoTranscriber()
