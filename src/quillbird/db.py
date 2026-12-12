"""SQLite storage. Everything stays in one local file; PHI columns are encrypted (see crypto.py)."""

from __future__ import annotations

import contextlib
import sqlite3
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from .auth import new_token, token_hash
from .crypto import FieldCipher, is_encrypted
from .templates import DEFAULT_TEMPLATE

SCHEMA_V1 = """
CREATE TABLE IF NOT EXISTS visits (
    id           TEXT PRIMARY KEY,
    created_at   TEXT NOT NULL,
    updated_at   TEXT NOT NULL,
    label        TEXT NOT NULL DEFAULT '',
    template     TEXT NOT NULL DEFAULT 'soap',
    transcript   TEXT NOT NULL DEFAULT '',
    note         TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_visits_created ON visits(created_at);
"""

SCHEMA_V2 = """
ALTER TABLE visits ADD COLUMN owner_id INTEGER REFERENCES users(id) ON DELETE SET NULL;
CREATE INDEX idx_visits_owner ON visits(owner_id, created_at);

CREATE TABLE users (
    id                   INTEGER PRIMARY KEY,
    username             TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash        TEXT NOT NULL,
    role                 TEXT NOT NULL CHECK (role IN ('admin', 'clinician')),
    active               INTEGER NOT NULL DEFAULT 1,
    totp_secret          TEXT NOT NULL DEFAULT '',
    totp_last_step       INTEGER NOT NULL DEFAULT 0,
    failed_logins        INTEGER NOT NULL DEFAULT 0,
    locked_until         REAL NOT NULL DEFAULT 0,
    must_change_password INTEGER NOT NULL DEFAULT 0,
    created_at           TEXT NOT NULL,
    password_changed_at  TEXT NOT NULL,
    last_login_at        TEXT
);

CREATE TABLE sessions (
    token_hash  TEXT PRIMARY KEY,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at  REAL NOT NULL,
    last_seen   REAL NOT NULL,
    ip          TEXT NOT NULL DEFAULT '',
    user_agent  TEXT NOT NULL DEFAULT ''
);

CREATE TABLE audit_log (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    ts         TEXT NOT NULL,
    user_id    INTEGER,
    username   TEXT NOT NULL DEFAULT '',
    action     TEXT NOT NULL,
    target     TEXT NOT NULL DEFAULT '',
    outcome    TEXT NOT NULL DEFAULT 'success',
    ip         TEXT NOT NULL DEFAULT '',
    detail     TEXT NOT NULL DEFAULT '',
    prev_hash  TEXT NOT NULL,
    hash       TEXT NOT NULL
);
-- The audit log is append-only: the database itself refuses edits and deletes.
CREATE TRIGGER audit_no_update BEFORE UPDATE ON audit_log
    BEGIN SELECT RAISE(ABORT, 'audit log is append-only'); END;
CREATE TRIGGER audit_no_delete BEFORE DELETE ON audit_log
    BEGIN SELECT RAISE(ABORT, 'audit log is append-only'); END;
"""

# Administrator-editable settings (AI providers). Secrets in here are encrypted.
SCHEMA_V3 = """
CREATE TABLE app_settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""

MIGRATIONS = [SCHEMA_V1, SCHEMA_V2, SCHEMA_V3]
VISIT_FIELDS = ("label", "template", "transcript", "note")
ENCRYPTED_VISIT_FIELDS = ("label", "transcript", "note")


def now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class Database:
    def __init__(self, path: Path) -> None:
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.conn() as c:
            version = c.execute("PRAGMA user_version").fetchone()[0]
            for i, script in enumerate(MIGRATIONS[version:], start=version + 1):
                c.executescript(script)
                c.execute(f"PRAGMA user_version = {i}")
        with contextlib.suppress(OSError):  # e.g. some network filesystems
            path.chmod(0o600)

    @contextmanager
    def conn(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path, timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA secure_delete = ON")  # overwrite deleted PHI instead of leaving it
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()


# ---------- Visits ----------


class VisitStore:
    def __init__(self, db: Database, cipher: FieldCipher) -> None:
        self.db, self.cipher = db, cipher
        self._encrypt_legacy_rows()

    def _aad(self, vid: str, field: str) -> str:
        return f"visit:{vid}:{field}"

    def _decode(self, row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        for f in ENCRYPTED_VISIT_FIELDS:
            if f in d:
                d[f] = self.cipher.decrypt(d[f], self._aad(d["id"], f))
        return d

    def _encrypt_legacy_rows(self) -> None:
        """Encrypt any plaintext left from versions before encryption at rest."""
        with self.db.conn() as c:
            rows = c.execute("SELECT id, label, transcript, note FROM visits").fetchall()
            for r in rows:
                updates = {
                    f: self.cipher.encrypt(r[f], self._aad(r["id"], f))
                    for f in ENCRYPTED_VISIT_FIELDS
                    if r[f] and not is_encrypted(r[f])
                }
                if updates:
                    cols = ", ".join(f"{k} = ?" for k in updates)
                    c.execute(
                        f"UPDATE visits SET {cols} WHERE id = ?",  # noqa: S608
                        (*updates.values(), r["id"]),
                    )

    def create(self, owner_id: int, **values: Any) -> dict[str, Any]:
        vid, now = uuid.uuid4().hex, now_iso()
        data = {k: values.get(k) or "" for k in VISIT_FIELDS}
        data["template"] = data["template"] or DEFAULT_TEMPLATE
        for f in ENCRYPTED_VISIT_FIELDS:
            data[f] = self.cipher.encrypt(data[f], self._aad(vid, f))
        with self.db.conn() as c:
            c.execute(
                "INSERT INTO visits (id, created_at, updated_at, owner_id, label, template,"
                " transcript, note) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    vid,
                    now,
                    now,
                    owner_id,
                    data["label"],
                    data["template"],
                    data["transcript"],
                    data["note"],
                ),
            )
        return self.get(vid, owner_id)  # type: ignore[return-value]

    def get(self, vid: str, owner_id: int) -> dict[str, Any] | None:
        with self.db.conn() as c:
            row = c.execute(
                "SELECT id, created_at, updated_at, label, template, transcript, note"
                " FROM visits WHERE id = ? AND owner_id = ?",
                (vid, owner_id),
            ).fetchone()
        return self._decode(row) if row else None

    def list(self, owner_id: int, limit: int = 200) -> list[dict[str, Any]]:
        with self.db.conn() as c:
            rows = c.execute(
                "SELECT id, created_at, updated_at, label, template, (note != '') AS has_note"
                " FROM visits WHERE owner_id = ? ORDER BY created_at DESC LIMIT ?",
                (owner_id, limit),
            ).fetchall()
        return [{**self._decode(r), "has_note": bool(r["has_note"])} for r in rows]

    def update(self, vid: str, owner_id: int, **values: Any) -> dict[str, Any] | None:
        changes = {k: v for k, v in values.items() if k in VISIT_FIELDS and v is not None}
        for f in ENCRYPTED_VISIT_FIELDS:
            if f in changes:
                changes[f] = self.cipher.encrypt(changes[f], self._aad(vid, f))
        if changes:
            cols = ", ".join(
                f"{k} = ?" for k in changes
            )  # keys come from the VISIT_FIELDS allowlist
            with self.db.conn() as c:
                c.execute(
                    f"UPDATE visits SET {cols}, updated_at = ? WHERE id = ? AND owner_id = ?",  # noqa: S608
                    (*changes.values(), now_iso(), vid, owner_id),
                )
        return self.get(vid, owner_id)

    def delete(self, vid: str, owner_id: int) -> bool:
        with self.db.conn() as c:
            cur = c.execute("DELETE FROM visits WHERE id = ? AND owner_id = ?", (vid, owner_id))
        return cur.rowcount > 0

    def adopt_orphans(self, owner_id: int) -> int:
        """Give visits created before user accounts existed to the first administrator."""
        with self.db.conn() as c:
            cur = c.execute("UPDATE visits SET owner_id = ? WHERE owner_id IS NULL", (owner_id,))
        return cur.rowcount

    def purge_older_than(self, days: int) -> int:
        if days <= 0:
            return 0
        cutoff = (datetime.now(UTC) - timedelta(days=days)).isoformat(timespec="seconds")
        with self.db.conn() as c:
            cur = c.execute("DELETE FROM visits WHERE created_at < ?", (cutoff,))
        return cur.rowcount


# ---------- Users ----------

USER_COLUMNS = (
    "id, username, role, active, totp_secret, totp_last_step, failed_logins, locked_until,"
    " must_change_password, created_at, password_changed_at, last_login_at"
)


class UserStore:
    def __init__(self, db: Database, cipher: FieldCipher) -> None:
        self.db, self.cipher = db, cipher

    def _decode(self, row: sqlite3.Row | None) -> dict[str, Any] | None:
        if not row:
            return None
        d = dict(row)
        if "totp_secret" in d:
            d["totp_secret"] = self.cipher.decrypt(d["totp_secret"], f"user:{d['id']}:totp")
        return d

    def count(self) -> int:
        with self.db.conn() as c:
            return int(c.execute("SELECT COUNT(*) FROM users").fetchone()[0])

    def create(
        self, username: str, password_hash: str, role: str, must_change: bool
    ) -> dict[str, Any]:
        now = now_iso()
        with self.db.conn() as c:
            cur = c.execute(
                "INSERT INTO users (username, password_hash, role, must_change_password,"
                " created_at, password_changed_at) VALUES (?, ?, ?, ?, ?, ?)",
                (username, password_hash, role, int(must_change), now, now),
            )
        return self.get(int(cur.lastrowid or 0))  # type: ignore[return-value]

    def get(self, uid: int) -> dict[str, Any] | None:
        with self.db.conn() as c:
            return self._decode(
                c.execute(f"SELECT {USER_COLUMNS} FROM users WHERE id = ?", (uid,)).fetchone()  # noqa: S608
            )

    def get_with_hash(self, username: str) -> dict[str, Any] | None:
        with self.db.conn() as c:
            row = c.execute(
                f"SELECT {USER_COLUMNS}, password_hash FROM users WHERE username = ?",  # noqa: S608
                (username,),
            ).fetchone()
        return self._decode(row)

    def password_hash(self, uid: int) -> str:
        with self.db.conn() as c:
            return str(
                c.execute("SELECT password_hash FROM users WHERE id = ?", (uid,)).fetchone()[0]
            )

    def list(self) -> list[dict[str, Any]]:
        with self.db.conn() as c:
            rows = c.execute(f"SELECT {USER_COLUMNS} FROM users ORDER BY username").fetchall()  # noqa: S608
        return [self._decode(r) for r in rows]  # type: ignore[misc]

    def update(self, uid: int, **values: Any) -> None:
        allowed = {
            "role",
            "active",
            "totp_last_step",
            "failed_logins",
            "locked_until",
            "must_change_password",
            "last_login_at",
        }
        changes = {k: v for k, v in values.items() if k in allowed}
        if "password_hash" in values:
            changes["password_hash"] = values["password_hash"]
            changes["password_changed_at"] = now_iso()
        if "totp_secret" in values:
            changes["totp_secret"] = self.cipher.encrypt(values["totp_secret"], f"user:{uid}:totp")
        if not changes:
            return
        cols = ", ".join(f"{k} = ?" for k in changes)  # keys come from fixed allowlists above
        with self.db.conn() as c:
            c.execute(f"UPDATE users SET {cols} WHERE id = ?", (*changes.values(), uid))  # noqa: S608

    def active_admin_count(self) -> int:
        with self.db.conn() as c:
            return int(
                c.execute(
                    "SELECT COUNT(*) FROM users WHERE role = 'admin' AND active = 1"
                ).fetchone()[0]
            )


# ---------- Sessions ----------


class SessionStore:
    """Server-side sessions. Only a SHA-256 of each token is stored."""

    def __init__(self, db: Database, idle_seconds: float, max_seconds: float) -> None:
        self.db, self.idle, self.max = db, idle_seconds, max_seconds

    def create(self, user_id: int, ip: str, user_agent: str) -> str:
        token, now = new_token(), time.time()
        with self.db.conn() as c:
            c.execute(
                "INSERT INTO sessions (token_hash, user_id, created_at, last_seen, ip, user_agent)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (token_hash(token), user_id, now, now, ip, user_agent[:300]),
            )
        return token

    def validate(self, token: str) -> int | None:
        """Return the user id for a live session and extend its idle timer, or None."""
        th, now = token_hash(token), time.time()
        with self.db.conn() as c:
            row = c.execute(
                "SELECT user_id, created_at, last_seen FROM sessions WHERE token_hash = ?", (th,)
            ).fetchone()
            if not row:
                return None
            if now - row["last_seen"] > self.idle or now - row["created_at"] > self.max:
                c.execute("DELETE FROM sessions WHERE token_hash = ?", (th,))
                return None
            c.execute("UPDATE sessions SET last_seen = ? WHERE token_hash = ?", (now, th))
            return int(row["user_id"])

    def delete(self, token: str) -> None:
        with self.db.conn() as c:
            c.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash(token),))

    def delete_for_user(self, user_id: int, except_token: str | None = None) -> None:
        keep = token_hash(except_token) if except_token else ""
        with self.db.conn() as c:
            c.execute("DELETE FROM sessions WHERE user_id = ? AND token_hash != ?", (user_id, keep))

    def purge_expired(self) -> None:
        now = time.time()
        with self.db.conn() as c:
            c.execute(
                "DELETE FROM sessions WHERE last_seen < ? OR created_at < ?",
                (now - self.idle, now - self.max),
            )
