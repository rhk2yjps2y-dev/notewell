"""The browser extension signs in with a bearer token instead of a cookie."""

from __future__ import annotations

from fastapi.testclient import TestClient

from conftest import ADMIN, PASSWORD, setup_admin

EXT = {"origin": "chrome-extension://abcdefghijklmnopabcdefghijklmnop"}


def extension_login(app) -> tuple[TestClient, str]:
    c = TestClient(app)
    r = c.post(
        "/api/auth/login",
        json={"username": ADMIN, "password": PASSWORD, "token": True},
        headers=EXT,
    )
    assert r.status_code == 200, r.text
    assert "qb_session" not in r.cookies
    return c, r.json()["token"]


def test_extension_token_flow(anon, app):
    setup_admin(anon)
    c, token = extension_login(app)
    auth = {**EXT, "authorization": f"Bearer {token}"}

    assert c.get("/api/visits").status_code == 401  # no cookie, no token
    assert c.get("/api/me", headers=auth).json()["username"] == ADMIN

    v = c.post("/api/visits", json={"label": "Ext"}, headers=auth)
    assert v.status_code == 201, v.text
    vid = v.json()["id"]
    r = c.post(
        f"/api/visits/{vid}/transcribe",
        files={"audio": ("a.webm", b"x" * 100, "audio/webm")},
        headers=auth,
    )
    assert r.status_code == 200, r.text
    r = c.post(f"/api/visits/{vid}/generate", json={}, headers=auth)
    assert r.status_code == 200 and r.json()["note"].startswith("SUBJECTIVE")

    assert c.post("/api/auth/logout", headers=auth).status_code == 204
    assert c.get("/api/me", headers=auth).status_code == 401


def test_cookie_requests_from_other_origins_still_blocked(client):
    # A signed-in browser session (cookie) can't be used from an extension or a website.
    assert client.post("/api/visits", json={}, headers=EXT).status_code == 403
    evil = {"origin": "https://evil.example"}
    assert client.post("/api/visits", json={}, headers=evil).status_code == 403
    assert client.post("/api/visits", json={}).status_code == 201


def test_websites_cant_use_the_extension_exemption(anon, app):
    setup_admin(anon)
    _, token = extension_login(app)
    c = TestClient(app)
    r = c.post(
        "/api/visits",
        json={},
        headers={"origin": "https://evil.example", "authorization": f"Bearer {token}"},
    )
    assert r.status_code == 403


def test_bad_token_rejected(anon):
    setup_admin(anon)
    c = TestClient(anon.app)
    assert c.get("/api/me", headers={"authorization": "Bearer nope"}).status_code == 401
