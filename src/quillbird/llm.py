"""Note-generation backends."""

from __future__ import annotations

from typing import Protocol

import anthropic
import httpx

from .config import Settings
from .templates import SYSTEM_PROMPT


class NoteGenerationError(RuntimeError):
    pass


class NoteGenerator(Protocol):
    name: str

    def generate(self, user_prompt: str) -> str: ...


class ClaudeGenerator:
    name = "anthropic"

    def __init__(self, settings: Settings, client: anthropic.Anthropic | None = None) -> None:
        self.settings = settings
        self._client = client

    @property
    def client(self) -> anthropic.Anthropic:
        # Credentials: ANTHROPIC_API_KEY, or a profile from `ant auth login`.
        if self._client is None:
            key = self.settings.anthropic_api_key
            self._client = (
                anthropic.Anthropic(api_key=key.get_secret_value())
                if key
                else anthropic.Anthropic()
            )
        return self._client

    def check(self) -> str:
        """Cheap connectivity and credentials check (no tokens are generated)."""
        try:
            self.client.models.retrieve(self.settings.anthropic_model)
        except anthropic.AuthenticationError as e:
            raise NoteGenerationError("The Claude API key was rejected.") from e
        except anthropic.NotFoundError as e:
            raise NoteGenerationError(
                f"Model '{self.settings.anthropic_model}' isn't available to this key."
            ) from e
        except anthropic.APIConnectionError as e:
            raise NoteGenerationError("Could not reach the Claude API.") from e
        except anthropic.APIStatusError as e:
            raise NoteGenerationError(f"Claude API error ({e.status_code}).") from e
        except TypeError as e:  # no credentials configured at all
            raise NoteGenerationError("No Claude API key is set.") from e
        return f"Connected to Claude ({self.settings.anthropic_model})."

    def generate(self, user_prompt: str) -> str:
        try:
            with self.client.beta.messages.stream(
                model=self.settings.anthropic_model,
                max_tokens=16000,
                system=SYSTEM_PROMPT,
                messages=[{"role": "user", "content": user_prompt}],
                thinking={"type": "adaptive"},
                output_config={"effort": self.settings.anthropic_effort},
                # If the model declines, the API retries on a suitable fallback model.
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            ) as stream:
                message = stream.get_final_message()
        except anthropic.AuthenticationError as e:
            raise NoteGenerationError(
                "Claude authentication failed. An administrator can add an API key in "
                "Settings > AI."
            ) from e
        except anthropic.RateLimitError as e:
            raise NoteGenerationError("Claude rate limit reached; try again shortly.") from e
        except anthropic.APIStatusError as e:
            raise NoteGenerationError(f"Claude API error ({e.status_code}): {e.message}") from e
        except anthropic.APIConnectionError as e:
            raise NoteGenerationError("Could not reach the Claude API.") from e

        if message.stop_reason == "refusal":
            raise NoteGenerationError("The model declined to write this note.")
        text = "".join(b.text for b in message.content if b.type == "text").strip()
        if message.stop_reason == "max_tokens":
            text += "\n\n[Note truncated: output limit reached]"
        return text


class OllamaGenerator:
    name = "ollama"

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def generate(self, user_prompt: str) -> str:
        url = self.settings.ollama_base_url.rstrip("/") + "/api/chat"
        payload = {
            "model": self.settings.ollama_model,
            "stream": False,
            "options": {"temperature": 0.2},
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
        }
        try:
            r = httpx.post(url, json=payload, timeout=900)
            r.raise_for_status()
        except httpx.HTTPError as e:
            raise NoteGenerationError(
                f"Ollama error: {e}. Is Ollama running and is "
                f"'{self.settings.ollama_model}' pulled?"
            ) from e
        return str(r.json().get("message", {}).get("content", "")).strip()

    def check(self) -> str:
        url = self.settings.ollama_base_url.rstrip("/") + "/api/tags"
        try:
            r = httpx.get(url, timeout=5)
            r.raise_for_status()
        except httpx.HTTPError as e:
            raise NoteGenerationError(
                f"Can't reach Ollama at {self.settings.ollama_base_url}. Is the Ollama app running?"
            ) from e
        names = {m.get("name", "") for m in r.json().get("models", [])}
        model = self.settings.ollama_model
        if not any(n == model or n.split(":")[0] == model for n in names):
            raise NoteGenerationError(
                f"Ollama is running but '{model}' isn't downloaded. Run: ollama pull {model}"
            )
        return f"Connected to Ollama ({model})."


def make_generator(settings: Settings) -> NoteGenerator:
    if settings.llm_provider == "ollama":
        return OllamaGenerator(settings)
    return ClaudeGenerator(settings)
