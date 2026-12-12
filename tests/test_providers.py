from __future__ import annotations

from types import SimpleNamespace

import pytest

from quillbird.config import Settings
from quillbird.llm import ClaudeGenerator, NoteGenerationError
from quillbird.templates import SYSTEM_PROMPT, TEMPLATES, build_user_prompt
from quillbird.transcription import NoTranscriber, TranscriptionError


class _FakeStream:
    def __init__(self, message):
        self._message = message

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def get_final_message(self):
        return self._message


def _fake_client(message, captured):
    def stream(**kwargs):
        captured.update(kwargs)
        return _FakeStream(message)

    return SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(stream=stream)))


def _msg(text, stop_reason="end_turn"):
    return SimpleNamespace(
        stop_reason=stop_reason,
        content=[
            SimpleNamespace(type="thinking", thinking=""),
            SimpleNamespace(type="text", text=text),
        ],
    )


def test_claude_generator_request_shape():
    captured: dict = {}
    gen = ClaudeGenerator(Settings(_env_file=None), client=_fake_client(_msg("NOTE"), captured))  # type: ignore[call-arg]
    assert gen.generate("prompt") == "NOTE"
    assert captured["model"] == "claude-opus-5-5"
    assert captured["system"] == SYSTEM_PROMPT
    assert captured["thinking"] == {"type": "adaptive"}
    assert captured["fallbacks"] == "default"


def test_claude_generator_refusal():
    gen = ClaudeGenerator(
        Settings(_env_file=None),  # type: ignore[call-arg]
        client=_fake_client(_msg("", stop_reason="refusal"), {}),
    )
    with pytest.raises(NoteGenerationError):
        gen.generate("prompt")


def test_claude_generator_truncation_flagged():
    gen = ClaudeGenerator(
        Settings(_env_file=None),  # type: ignore[call-arg]
        client=_fake_client(_msg("partial", stop_reason="max_tokens"), {}),
    )
    assert "truncated" in gen.generate("prompt")


def test_no_transcriber_raises():
    with pytest.raises(TranscriptionError):
        NoTranscriber().transcribe(b"x", "a.webm")


def test_build_user_prompt():
    p = build_user_prompt(TEMPLATES["soap"], "  hello  ", "")
    assert "<transcript>\nhello\n</transcript>" in p
    assert "Additional clinician instructions" not in p


def test_local_whisper_load_failure_is_friendly(tmp_path, monkeypatch):
    import sys
    import types

    from quillbird.transcription import LocalWhisper

    def boom(*a, **k):
        raise OSError("network down")

    monkeypatch.setitem(sys.modules, "faster_whisper", types.SimpleNamespace(WhisperModel=boom))
    stt = LocalWhisper(Settings(data_dir=tmp_path, _env_file=None))  # type: ignore[call-arg]
    with pytest.raises(TranscriptionError, match="Could not load Whisper model"):
        stt.transcribe(b"x", "a.webm")
