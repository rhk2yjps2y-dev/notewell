from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from quillbird.db import VisitStore
from quillbird.main import create_app


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["transcriber"] == "fake-stt"
    assert r.json()["auth_required"] is False


def test_index_served(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "Quillbird" in r.text
    assert client.get("/static/favicon.svg").status_code == 200
    assert client.get("/static/fonts/figtree-latin.woff2").status_code == 200


def test_templates(client):
    ids = {t["id"] for t in client.get("/api/templates").json()}
    assert {"soap", "hp", "progress", "therapy", "patient-summary"} <= ids


def test_visit_crud(client):
    v = client.post("/api/visits", json={"label": "Room 4"}).json()
    assert v["template"] == "soap"
    assert client.get("/api/visits").json()[0]["id"] == v["id"]

    assert client.get("/api/visits").json()[0]["has_note"] is False
    v2 = client.patch(f"/api/visits/{v['id']}", json={"note": "edited"}).json()
    assert client.get("/api/visits").json()[0]["has_note"] is True
    assert v2["note"] == "edited"
    assert v2["label"] == "Room 4"

    assert client.delete(f"/api/visits/{v['id']}").status_code == 204
    assert client.get(f"/api/visits/{v['id']}").status_code == 404


def test_unknown_template_rejected(client):
    assert client.post("/api/visits", json={"template": "nope"}).status_code == 422


def test_transcribe_appends(client, stt):
    v = client.post("/api/visits", json={"transcript": "Earlier text."}).json()
    r = client.post(
        f"/api/visits/{v['id']}/transcribe",
        files={"audio": ("rec.webm", b"\x00" * 100, "audio/webm")},
    )
    assert r.status_code == 200
    assert r.json()["transcript"].startswith("Earlier text.\nPatient reports")
    assert stt.calls == [(100, "rec.webm")]


def test_transcribe_empty_upload(client):
    v = client.post("/api/visits", json={}).json()
    r = client.post(f"/api/visits/{v['id']}/transcribe", files={"audio": ("a.webm", b"")})
    assert r.status_code == 422


def test_generate_note(client, llm):
    v = client.post("/api/visits", json={"transcript": "Cough for a week."}).json()
    r = client.post(
        f"/api/visits/{v['id']}/generate",
        json={"template": "progress", "instructions": "Be brief"},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["note"].startswith("SUBJECTIVE")
    assert body["template"] == "progress"
    prompt = llm.prompts[0]
    assert "Cough for a week." in prompt
    assert "INTERVAL HISTORY" in prompt
    assert "Be brief" in prompt


def test_generate_requires_transcript(client):
    v = client.post("/api/visits", json={}).json()
    assert client.post(f"/api/visits/{v['id']}/generate", json={}).status_code == 422


def test_api_token(settings, stt, llm):
    settings.api_token = "s3cret"
    with TestClient(create_app(settings, transcriber=stt, generator=llm)) as c:
        assert c.get("/api/health").json()["auth_required"] is True
        assert c.get("/api/visits").status_code == 401
        assert c.get("/api/visits", headers={"Authorization": "Bearer wrong"}).status_code == 401
        assert c.get("/api/visits", headers={"Authorization": "Bearer s3cret"}).status_code == 200


def test_retention_purge(tmp_path):
    store = VisitStore(tmp_path / "x.db")
    old = store.create(label="old")
    store.create(label="new")
    long_ago = (datetime.now(UTC) - timedelta(days=60)).isoformat(timespec="seconds")
    with store._conn() as c:
        c.execute("UPDATE visits SET created_at = ? WHERE id = ?", (long_ago, old["id"]))
    assert store.purge_older_than(30) == 1
    assert [v["label"] for v in store.list()] == ["new"]
    assert store.purge_older_than(0) == 0
