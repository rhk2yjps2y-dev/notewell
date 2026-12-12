from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta

from quillbird.crypto import Keyring
from quillbird.db import Database, UserStore, VisitStore


def test_health_reveals_nothing(anon):
    r = anon.get("/api/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_index_served(anon):
    r = anon.get("/")
    assert r.status_code == 200
    assert "QuillBird" in r.text
    assert anon.get("/static/favicon.svg").status_code == 200
    assert anon.get("/static/fonts/figtree-latin.woff2").status_code == 200


def test_config(client):
    body = client.get("/api/config").json()
    assert body["transcriber"] == "fake-stt"
    assert body["llm"] == "fake-llm"


def test_templates(client):
    ids = {t["id"] for t in client.get("/api/templates").json()}
    assert {"pt-daily", "pt-eval", "pt-progress", "pt-discharge", "patient-summary"} <= ids
    assert {"soap", "hp", "progress", "therapy"} <= ids


def test_pt_templates_never_assign_billing_codes():
    from quillbird.templates import DEFAULT_TEMPLATE, TEMPLATES

    assert DEFAULT_TEMPLATE == "pt-daily"
    for tid in ("pt-daily", "pt-eval"):
        text = TEMPLATES[tid].instructions
        assert "minutes" in text and "Do not assign CPT codes" in text


def test_visit_crud(client):
    v = client.post("/api/visits", json={"label": "Room 4"}).json()
    assert v["template"] == "pt-daily"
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


def test_retention_purge(tmp_path):
    db = Database(tmp_path / "x.db")
    cipher = Keyring(os.urandom(32)).field
    uid = UserStore(db, cipher).create("a", "x", "admin", must_change=False)["id"]
    store = VisitStore(db, cipher)
    old = store.create(uid, label="old")
    store.create(uid, label="new")
    long_ago = (datetime.now(UTC) - timedelta(days=60)).isoformat(timespec="seconds")
    with db.conn() as c:
        c.execute("UPDATE visits SET created_at = ? WHERE id = ?", (long_ago, old["id"]))
    assert store.purge_older_than(30) == 1
    assert [v["label"] for v in store.list(uid)] == ["new"]
    assert store.purge_older_than(0) == 0


def test_installable_web_app(anon):
    r = anon.get("/static/manifest.webmanifest")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/manifest+json")
    m = r.json()
    assert m["display"] == "standalone" and m["start_url"] == "/"
    for icon in m["icons"]:
        assert anon.get(icon["src"]).status_code == 200
    html = anon.get("/").text
    assert 'rel="manifest"' in html and 'rel="apple-touch-icon"' in html
