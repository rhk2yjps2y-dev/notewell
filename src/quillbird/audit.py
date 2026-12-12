"""Tamper-evident audit log (HIPAA 45 CFR 164.312(b) audit controls, (c) integrity).

Every entry stores an HMAC-SHA256 over its own contents and the previous entry's hash, using a
key derived from the encryption key. Editing, deleting or reordering any past entry breaks the
chain, and without the key an attacker can't compute a valid replacement chain. The database
also refuses UPDATE and DELETE on the table (triggers in db.py).

Entries never contain PHI: only who did what, to which visit id, when and from where.
"""

from __future__ import annotations

import csv
import hashlib
import hmac
import io
import json
import threading
from typing import Any

from .db import Database, now_iso

GENESIS = "0" * 64
FIELDS = ("ts", "user_id", "username", "action", "target", "outcome", "ip", "detail")


class AuditLog:
    def __init__(self, db: Database, key: bytes) -> None:
        self.db, self.key = db, key
        self._lock = threading.Lock()

    def _digest(self, prev_hash: str, entry: dict[str, Any]) -> str:
        payload = json.dumps([prev_hash, *(entry[f] for f in FIELDS)], separators=(",", ":"))
        return hmac.new(self.key, payload.encode(), hashlib.sha256).hexdigest()

    def record(
        self,
        action: str,
        *,
        user: dict[str, Any] | None = None,
        username: str = "",
        target: str = "",
        outcome: str = "success",
        ip: str = "",
        detail: str = "",
    ) -> None:
        entry = {
            "ts": now_iso(),
            "user_id": user["id"] if user else None,
            "username": user["username"] if user else username[:100],
            "action": action,
            "target": target,
            "outcome": outcome,
            "ip": ip,
            "detail": detail[:500],
        }
        with self._lock, self.db.conn() as c:
            c.execute("BEGIN IMMEDIATE")
            row = c.execute("SELECT hash FROM audit_log ORDER BY id DESC LIMIT 1").fetchone()
            prev = row["hash"] if row else GENESIS
            c.execute(
                "INSERT INTO audit_log (ts, user_id, username, action, target, outcome, ip, detail,"
                " prev_hash, hash) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (*(entry[f] for f in FIELDS), prev, self._digest(prev, entry)),
            )

    def entries(self, limit: int = 200, before_id: int | None = None) -> list[dict[str, Any]]:
        with self.db.conn() as c:
            rows = c.execute(
                "SELECT id, ts, user_id, username, action, target, outcome, ip, detail"
                " FROM audit_log WHERE id < ? ORDER BY id DESC LIMIT ?",
                (before_id or 2**62, limit),
            ).fetchall()
        return [dict(r) for r in rows]

    def verify(self) -> dict[str, Any]:
        """Walk the whole chain. Returns ok, the entry count and the first bad entry id, if any."""
        prev, count = GENESIS, 0
        with self.db.conn() as c:
            for row in c.execute("SELECT * FROM audit_log ORDER BY id"):
                count += 1
                entry = {f: row[f] for f in FIELDS}
                expected = self._digest(prev, entry)
                if row["prev_hash"] != prev or not hmac.compare_digest(row["hash"], expected):
                    return {"ok": False, "entries": count, "first_bad_id": row["id"]}
                prev = row["hash"]
        return {"ok": True, "entries": count, "first_bad_id": None, "head": prev}

    def export_csv(self) -> str:
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["id", *FIELDS, "hash"])
        with self.db.conn() as c:
            for row in c.execute("SELECT * FROM audit_log ORDER BY id"):
                values = [row["id"], *(row[f] for f in FIELDS), row["hash"]]
                # Neutralise spreadsheet formula injection in text cells.
                w.writerow(
                    ["'" + v if isinstance(v, str) and v[:1] in "=+-@\t\r" else v for v in values]
                )
        return buf.getvalue()
