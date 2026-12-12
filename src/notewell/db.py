"""Tiny SQLite store for visits. Everything stays in a single local file."""

from __future__ import annotations

import sqlite3
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

SCHEMA = """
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

FIELDS = ("label", "template", "transcript", "note")


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class VisitStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self._conn() as c:
            c.executescript(SCHEMA)

    @contextmanager
    def _conn(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def create(self, **values: Any) -> dict[str, Any]:
        vid, now = uuid.uuid4().hex, _now()
        data = {k: values.get(k, "") or "" for k in FIELDS}
        data["template"] = data["template"] or "soap"
        with self._conn() as c:
            c.execute(
                "INSERT INTO visits (id, created_at, updated_at, label, template, transcript, note)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                (vid, now, now, data["label"], data["template"], data["transcript"], data["note"]),
            )
        return self.get(vid)  # type: ignore[return-value]

    def get(self, vid: str) -> dict[str, Any] | None:
        with self._conn() as c:
            row = c.execute("SELECT * FROM visits WHERE id = ?", (vid,)).fetchone()
        return dict(row) if row else None

    def list(self, limit: int = 100) -> list[dict[str, Any]]:
        with self._conn() as c:
            rows = c.execute(
                "SELECT id, created_at, updated_at, label, template,"
                " (TRIM(note) != '') AS has_note FROM visits"
                " ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [{**dict(r), "has_note": bool(r["has_note"])} for r in rows]

    def update(self, vid: str, **values: Any) -> dict[str, Any] | None:
        changes = {k: v for k, v in values.items() if k in FIELDS and v is not None}
        if changes:
            cols = ", ".join(f"{k} = ?" for k in changes)  # keys come from the FIELDS allowlist
            with self._conn() as c:
                c.execute(
                    f"UPDATE visits SET {cols}, updated_at = ? WHERE id = ?",  # noqa: S608
                    (*changes.values(), _now(), vid),
                )
        return self.get(vid)

    def delete(self, vid: str) -> bool:
        with self._conn() as c:
            cur = c.execute("DELETE FROM visits WHERE id = ?", (vid,))
        return cur.rowcount > 0

    def purge_older_than(self, days: int) -> int:
        if days <= 0:
            return 0
        cutoff = (datetime.now(UTC) - timedelta(days=days)).isoformat(timespec="seconds")
        with self._conn() as c:
            cur = c.execute("DELETE FROM visits WHERE created_at < ?", (cutoff,))
        return cur.rowcount
