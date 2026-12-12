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


ADMIN = "dr.admin"
PASSWORD = "violet-harbor-lantern-42"


def setup_admin(c: TestClient) -> dict:
    """Create the first administrator using the one-time setup code; leaves `c` signed in."""
    code = c.app.state.setup_state["setup_code"]  # type: ignore[attr-defined]
    r = c.post(
        "/api/auth/setup", json={"setup_code": code, "username": ADMIN, "password": PASSWORD}
    )
    assert r.status_code == 200, r.text
    return r.json()["user"]


@pytest.fixture
def app(settings, stt, llm):
    return create_app(settings, transcriber=stt, generator=llm)


@pytest.fixture
def anon(app):
    """A client for a fresh server with no accounts yet."""
    with TestClient(app) as c:
        yield c


@pytest.fixture
def client(anon):
    """A client signed in as the first administrator."""
    setup_admin(anon)
    return anon
