from __future__ import annotations

from fastapi.testclient import TestClient

from conftest import setup_admin
from quillbird.llm import ClaudeGenerator, OllamaGenerator
from quillbird.main import create_app

KEY = "sk-ant-api03-test-key-1234567890-WXYZ"


def test_ai_settings_defaults(client):
    body = client.get("/api/admin/ai").json()
    assert body["llm_provider"] == "anthropic"
    assert body["anthropic_key_set"] is False


def test_ai_settings_save_key_encrypted_and_hidden(client, app):
    r = client.put(
        "/api/admin/ai",
        json={
            "llm_provider": "anthropic",
            "anthropic_model": "claude-opus-5-5",
            "anthropic_api_key": KEY,
        },
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["anthropic_key_set"] is True
    assert body["anthropic_key_hint"] == "…WXYZ"
    assert KEY not in r.text
    assert KEY not in client.get("/api/admin/ai").text

    # Stored encrypted, not in plain text.
    with app.state.db.conn() as c:
        stored = c.execute(
            "SELECT value FROM app_settings WHERE key='anthropic_api_key'"
        ).fetchone()[0]
    assert KEY not in stored and stored.startswith("enc:v1:")
    assert app.state.providers.settings.anthropic_api_key.get_secret_value() == KEY

    # Leaving the key out keeps it; an empty string removes it.
    client.put("/api/admin/ai", json={"llm_provider": "anthropic"})
    assert client.get("/api/admin/ai").json()["anthropic_key_set"] is True
    client.put("/api/admin/ai", json={"llm_provider": "anthropic", "anthropic_api_key": ""})
    assert client.get("/api/admin/ai").json()["anthropic_key_set"] is False

    actions = [e["action"] for e in client.get("/api/admin/audit").json()]
    assert "settings.ai" in actions


def test_ai_settings_switch_provider_without_restart(settings, stt):
    app = create_app(settings, transcriber=stt)
    with TestClient(app) as c:
        setup_admin(c)
        assert isinstance(app.state.providers.llm, ClaudeGenerator)
        r = c.put(
            "/api/admin/ai",
            json={
                "llm_provider": "ollama",
                "ollama_base_url": "http://127.0.0.1:9",
                "ollama_model": "llama3.1",
            },
        )
        assert r.status_code == 200
        assert isinstance(app.state.providers.llm, OllamaGenerator)
        assert c.get("/api/config").json()["llm"] == "ollama"
        # Nothing listens on port 9, so the connection test fails with a clear message.
        t = c.post("/api/admin/ai/test")
        assert t.status_code == 502
        assert "Ollama" in t.json()["detail"]

    # Settings survive a restart.
    app2 = create_app(settings, transcriber=stt)
    assert isinstance(app2.state.providers.llm, OllamaGenerator)


def test_ai_settings_validation(client):
    r = client.put(
        "/api/admin/ai", json={"llm_provider": "ollama", "ollama_base_url": "file:///etc"}
    )
    assert r.status_code == 422
    assert client.put("/api/admin/ai", json={"llm_provider": "other"}).status_code == 422


def test_ai_settings_admin_only(anon):
    assert anon.get("/api/admin/ai").status_code == 401
    assert anon.put("/api/admin/ai", json={"llm_provider": "ollama"}).status_code in (401, 403)
