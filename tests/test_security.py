"""Tests for the HIPAA technical safeguards (45 CFR 164.312)."""

from __future__ import annotations

import os
import sqlite3
import stat
import time

import pytest
from fastapi.testclient import TestClient

from conftest import ADMIN, PASSWORD, setup_admin
from quillbird.auth import (
    hash_password,
    password_problem,
    totp_now,
    verify_password,
    verify_totp,
)
from quillbird.crypto import PREFIX, DecryptionError, Keyring, load_master_key
from quillbird.main import create_app

# ---------- First-run setup ----------


def test_everything_requires_sign_in(anon):
    for path in ("/api/visits", "/api/config", "/api/templates", "/api/me", "/api/admin/users"):
        assert anon.get(path).status_code == 401, path
    assert anon.get("/api/auth/status").json()["setup_required"] is True


def test_setup_needs_the_code(anon):
    r = anon.post(
        "/api/auth/setup",
        json={"setup_code": "AAAA-BBBB-CCCC", "username": ADMIN, "password": PASSWORD},
    )
    assert r.status_code == 403


def test_setup_only_once(client):
    r = client.post(
        "/api/auth/setup", json={"setup_code": "x", "username": "b0b", "password": PASSWORD}
    )
    assert r.status_code == 409
    status = client.get("/api/auth/status").json()
    assert status["setup_required"] is False
    assert status["user"]["username"] == ADMIN
    assert status["user"]["role"] == "admin"


def test_setup_rejects_weak_password(anon):
    code = anon.app.state.setup_state["setup_code"]
    for weak in ("short", "password1234", f"{ADMIN}-is-great", "aaaaaaaaaaaaaaaa"):
        r = anon.post(
            "/api/auth/setup", json={"setup_code": code, "username": ADMIN, "password": weak}
        )
        assert r.status_code == 422, weak


# ---------- Authentication ----------


def login(c: TestClient, username: str = ADMIN, password: str = PASSWORD, totp: str = ""):
    return c.post(
        "/api/auth/login", json={"username": username, "password": password, "totp": totp}
    )


def test_login_logout(app, client):
    with TestClient(app) as other:
        assert login(other, password="wrong password!!").status_code == 401
        assert login(other, username="nobody").status_code == 401
        r = login(other)
        assert r.status_code == 200
        cookie = r.headers["set-cookie"].lower()
        assert "httponly" in cookie and "samesite=strict" in cookie
        assert other.get("/api/visits").status_code == 200
        assert other.post("/api/auth/logout").status_code == 204
        assert other.get("/api/visits").status_code == 401


def test_lockout_after_failed_attempts(app, client):
    with TestClient(app) as other:
        for _ in range(5):
            assert login(other, password="nope nope nope").status_code == 401
        r = login(other)  # right password, but the account is now locked
        assert r.status_code == 429
        assert "Try again" in r.json()["detail"]
    # An administrator can unlock it.
    uid = client.get("/api/me").json()["id"]
    assert client.patch(f"/api/admin/users/{uid}", json={"unlock": True}).status_code == 200
    with TestClient(app) as other:
        assert login(other).status_code == 200


def test_ip_rate_limit(app, client):
    with TestClient(app) as other:
        codes = [login(other, username=f"ghost{i}").status_code for i in range(21)]
    assert codes[-1] == 429


def test_session_token_is_not_stored(app, client):
    token = client.cookies.get("qb_session")
    with app.state.db.conn() as c:
        stored = [r[0] for r in c.execute("SELECT token_hash FROM sessions")]
    assert token and token not in stored and len(stored[0]) == 64


def test_idle_session_expires(settings, stt, llm):
    settings.session_idle_minutes = 1
    app = create_app(settings, transcriber=stt, generator=llm)
    with TestClient(app) as c:
        setup_admin(c)
        assert c.get("/api/me").status_code == 200
        with app.state.db.conn() as db:
            db.execute("UPDATE sessions SET last_seen = ?", (time.time() - 61,))
        assert c.get("/api/me").status_code == 401


def test_password_change_signs_out_other_sessions(app, client):
    with TestClient(app) as other:
        assert login(other).status_code == 200
        new = "amber-meadow-quartz-77"
        r = client.post("/api/me/password", json={"current_password": "bad", "new_password": new})
        assert r.status_code == 403
        r = client.post(
            "/api/me/password", json={"current_password": PASSWORD, "new_password": new}
        )
        assert r.status_code == 204
        assert client.get("/api/me").status_code == 200  # this session survives
        assert other.get("/api/me").status_code == 401  # the other one is gone
        assert login(other, password=new).status_code == 200


# ---------- Two-factor authentication ----------


def enable_2fa(c: TestClient) -> str:
    setup = c.post("/api/me/2fa/setup").json()
    assert setup["uri"].startswith("otpauth://totp/QuillBird")
    assert setup["qr_svg"].startswith("<svg")
    secret = setup["secret"]
    # Use the previous step so the code isn't "spent" for the login below.
    code = totp_now(secret, time.time() - 30)
    assert c.post("/api/me/2fa/enable", json={"secret": secret, "code": code}).status_code == 204
    return secret


def test_totp_login(app, client):
    secret = enable_2fa(client)
    assert client.get("/api/me").json()["totp_enabled"] is True
    with TestClient(app) as other:
        r = login(other)
        assert r.status_code == 401 and r.json()["totp_required"] is True
        assert login(other, totp="123456").status_code == 401
        code = totp_now(secret)
        assert login(other, totp=code).status_code == 200
    with TestClient(app) as third:  # the same code can't be replayed
        assert login(third, totp=code).status_code == 401


def test_totp_vectors():
    # RFC 6238 appendix B, SHA-1 secret "12345678901234567890" (base32 below), 8 -> 6 digits.
    secret = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"
    assert totp_now(secret, 59) == "287082"
    assert totp_now(secret, 1111111109) == "081804"
    assert verify_totp(secret, "287082", at=59) == 1
    assert verify_totp(secret, "287082", last_step=1, at=59) is None  # replay
    assert verify_totp(secret, "abc", at=59) is None


def test_require_2fa_blocks_phi_until_enrolled(settings, stt, llm):
    settings.require_2fa = True
    with TestClient(create_app(settings, transcriber=stt, generator=llm)) as c:
        setup_admin(c)
        r = c.get("/api/visits")
        assert r.status_code == 403 and r.json()["detail"]["code"] == "2fa_required"
        enable_2fa(c)
        assert c.get("/api/visits").status_code == 200
        assert c.post("/api/me/2fa/disable", json={"password": PASSWORD}).status_code == 403


# ---------- Access control ----------


def make_user(admin: TestClient, app, username: str = "nurse.joy", role: str = "clinician"):
    r = admin.post("/api/admin/users", json={"username": username, "role": role})
    assert r.status_code == 201
    temp = r.json()["temporary_password"]
    c = TestClient(app)
    c.__enter__()
    assert login(c, username, temp).status_code == 200
    r = c.get("/api/visits")
    assert r.status_code == 403 and r.json()["detail"]["code"] == "password_change_required"
    new = f"{username}-plum-river-9"[::-1]
    r = c.post("/api/me/password", json={"current_password": temp, "new_password": new})
    assert r.status_code == 204
    return c, r


def test_users_only_see_their_own_visits(app, client):
    mine = client.post("/api/visits", json={"label": "Admin's patient"}).json()
    other, _ = make_user(client, app)
    try:
        assert other.get("/api/visits").json() == []
        assert other.get(f"/api/visits/{mine['id']}").status_code == 404
        assert other.patch(f"/api/visits/{mine['id']}", json={"note": "x"}).status_code == 404
        assert other.delete(f"/api/visits/{mine['id']}").status_code == 404
        assert other.get("/api/admin/users").status_code == 403
        assert other.get("/api/admin/audit").status_code == 403
    finally:
        other.__exit__(None, None, None)
    assert client.get(f"/api/visits/{mine['id']}").json()["note"] == ""


def test_disabling_a_user_ends_their_sessions(app, client):
    other, _ = make_user(client, app)
    try:
        uid = other.get("/api/me").json()["id"]
        assert client.patch(f"/api/admin/users/{uid}", json={"active": False}).status_code == 200
        assert other.get("/api/me").status_code == 401
    finally:
        other.__exit__(None, None, None)


def test_last_admin_is_protected(client):
    uid = client.get("/api/me").json()["id"]
    assert client.patch(f"/api/admin/users/{uid}", json={"role": "clinician"}).status_code == 400
    assert client.patch(f"/api/admin/users/{uid}", json={"active": False}).status_code == 400


# ---------- Encryption at rest ----------


def test_phi_is_encrypted_at_rest(app, client, settings):
    v = client.post(
        "/api/visits", json={"label": "Jane Roe", "transcript": "Chest pain since Tuesday."}
    ).json()
    client.patch(f"/api/visits/{v['id']}", json={"note": "ASSESSMENT\n- Angina"})
    raw = settings.db_path.read_bytes()
    for secret in (b"Jane Roe", b"Chest pain", b"Angina"):
        assert secret not in raw
    with sqlite3.connect(settings.db_path) as c:
        label, transcript, note = c.execute("SELECT label, transcript, note FROM visits").fetchone()
    assert all(x.startswith(PREFIX) for x in (label, transcript, note))
    assert client.get(f"/api/visits/{v['id']}").json()["transcript"] == "Chest pain since Tuesday."


def test_ciphertext_cannot_be_moved_between_records():
    cipher = Keyring(os.urandom(32)).field
    blob = cipher.encrypt("secret", "visit:a:note")
    assert cipher.decrypt(blob, "visit:a:note") == "secret"
    with pytest.raises(DecryptionError):
        cipher.decrypt(blob, "visit:b:note")
    with pytest.raises(DecryptionError):
        Keyring(os.urandom(32)).field.decrypt(blob, "visit:a:note")


def test_key_and_database_files_are_private(client, settings):
    for path in (settings.resolved_key_file, settings.db_path):
        assert stat.S_IMODE(path.stat().st_mode) == 0o600, path


def test_key_file_is_reused(tmp_path):
    key = load_master_key(None, tmp_path / "k")
    assert load_master_key(None, tmp_path / "k") == key


def test_passwords_are_hashed():
    h = hash_password("violet-harbor-lantern-42")
    assert h.startswith("scrypt$") and "violet" not in h
    assert verify_password("violet-harbor-lantern-42", h)
    assert not verify_password("violet-harbor-lantern-43", h)
    assert password_problem("violet-harbor-lantern-42") is None


# ---------- Audit controls and integrity ----------


def test_audit_log_records_access(client):
    v = client.post("/api/visits", json={"label": "Jane Roe"}).json()
    client.get(f"/api/visits/{v['id']}")
    entries = client.get("/api/admin/audit").json()
    actions = [e["action"] for e in entries]
    assert {"setup", "visit.create", "visit.view"} <= set(actions)
    assert all("Jane Roe" not in str(e) for e in entries)  # no PHI in the log
    assert client.get("/api/admin/audit/verify").json()["ok"] is True
    csv = client.get("/api/admin/audit/export")
    assert csv.headers["content-type"].startswith("text/csv")
    assert "visit.view" in csv.text


def test_audit_log_is_append_only(app, client):
    with app.state.db.conn() as c:
        with pytest.raises(sqlite3.IntegrityError):
            c.execute("UPDATE audit_log SET action = 'x'")
        with pytest.raises(sqlite3.IntegrityError):
            c.execute("DELETE FROM audit_log")


def test_audit_tampering_is_detected(app, client, settings):
    client.post("/api/visits", json={})
    client.post("/api/visits", json={})
    # An attacker with raw file access drops the triggers and edits history...
    with sqlite3.connect(settings.db_path) as c:
        c.execute("DROP TRIGGER audit_no_update")
        c.execute("UPDATE audit_log SET username = 'someone-else' WHERE id = 2")
    result = client.get("/api/admin/audit/verify").json()
    assert result["ok"] is False and result["first_bad_id"] == 2


def test_failed_logins_are_audited(app, client):
    with TestClient(app) as other:
        login(other, password="wrong wrong wrong")
    last = client.get("/api/admin/audit").json()
    assert any(e["action"] == "login" and e["outcome"] == "failure" for e in last)


# ---------- Transmission security and hardening ----------


def test_security_headers(anon):
    r = anon.get("/")
    h = r.headers
    assert "frame-ancestors 'none'" in h["content-security-policy"]
    assert h["x-content-type-options"] == "nosniff"
    assert h["x-frame-options"] == "DENY"
    assert h["referrer-policy"] == "no-referrer"
    assert "microphone=(self)" in h["permissions-policy"]
    assert h["cache-control"] == "no-store"
    assert "strict-transport-security" not in h  # only sent over HTTPS


def test_hsts_over_https(app):
    with TestClient(app, base_url="https://testserver") as c:
        assert "max-age" in c.get("/api/health").headers["strict-transport-security"]
        r = c.post("/api/auth/login", json={"username": "x" * 3, "password": "y" * 12})
        assert r.status_code == 401


def test_cross_site_requests_blocked(client):
    r = client.post("/api/visits", json={}, headers={"Origin": "https://evil.example"})
    assert r.status_code == 403
    r = client.post("/api/visits", json={}, headers={"Origin": "http://testserver"})
    assert r.status_code == 201


def test_api_docs_off_by_default(anon):
    assert anon.get("/docs").status_code == 404
    assert anon.get("/openapi.json").status_code == 404
