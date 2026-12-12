from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from quillbird.config import Settings
from quillbird.main import create_app


class FakeTranscriber:
    name = "fake-stt"

    def __init__(self) -> None:
        self.calls: list[tuple[int, str]] = []

    def transcribe(self, audio: bytes, filename: str) -> str:
        self.calls.append((len(audio), filename))
        return "Patient reports a sore throat for three days."


class FakeGenerator:
    name = "fake-llm"

    def __init__(self) -> None:
        self.prompts: list[str] = []

    def generate(self, user_prompt: str) -> str:
        self.prompts.append(user_prompt)
        return "SUBJECTIVE\n- Sore throat x3 days."


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(data_dir=tmp_path, transcriber="none", _env_file=None)  # type: ignore[call-arg]


@pytest.fixture
def stt() -> FakeTranscriber:
    return FakeTranscriber()


@pytest.fixture
def llm() -> FakeGenerator:
    return FakeGenerator()


@pytest.fixture
def client(settings, stt, llm):
    with TestClient(create_app(settings, transcriber=stt, generator=llm)) as c:
        yield c
