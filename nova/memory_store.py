"""Nova — per-user SQLite memory store (local-first).

This is the LOCAL mirror of the Supabase schema in
nova/supabase/schema.sql. Same tables, same columns, same ownership
idea: every row belongs to one user (locally, one user_id — the local
account id; in the cloud, auth.uid()). When Supabase sync is enabled
(P2), this store is the source of truth on the device and sync pushes /
pulls rows by updated_at.

Tables:
    profiles     — first name, last name, about, language, timezone
    user_memory  — facts / preferences / projects / tasks (category,
                   key, value, updated_at). Secrets are REFUSED here —
                   same rule as nova.core.memory.
    daily_runs   — log of daily job runs (job, time, ok, detail)

The JSON stores in nova.core (long_term.json, tasks.json) remain the
working stores for facts and tasks — this SQLite store is the
per-user/account layer the GUI and the sync layer read, and the place
the MEMORY overlay gets its real counts from. Stdlib only (sqlite3).
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

_SCHEMA = """
CREATE TABLE IF NOT EXISTS profiles (
    user_id    TEXT PRIMARY KEY,
    first_name TEXT NOT NULL DEFAULT '',
    last_name  TEXT NOT NULL DEFAULT '',
    about      TEXT NOT NULL DEFAULT '',
    language   TEXT NOT NULL DEFAULT 'auto',
    timezone   TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS user_memory (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    TEXT NOT NULL,
    category   TEXT NOT NULL,
    key        TEXT NOT NULL,
    value      TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (user_id, category, key)
);
CREATE TABLE IF NOT EXISTS daily_runs (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    TEXT NOT NULL,
    job        TEXT NOT NULL,
    run_at     TEXT NOT NULL,
    ok         INTEGER NOT NULL,
    detail     TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_memory_user ON user_memory(user_id);
CREATE INDEX IF NOT EXISTS idx_runs_user_time ON daily_runs(user_id, run_at);
"""

_SECRET_NAMES = {"key", "token", "secret", "password"}
_SECRET_SUFFIXES = ("_key", "_token", "_secret", "_password")


def _is_secret_key(name: str) -> bool:
    n = str(name).lower()
    return n in _SECRET_NAMES or n.endswith(_SECRET_SUFFIXES)


def _utcnow_iso() -> str:
    """UTC timestamp for sync — never naive local time (PKT is UTC+5,
    so a naive local stamp would look 5h newer than the server's)."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _normalise_ts(value: str) -> str:
    """Parse an ISO timestamp; naive values are read as UTC."""
    text = (value or "").strip().replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return _utcnow_iso()
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat(timespec="seconds")


class MemoryDB:
    """SQLite per-user store. One instance per user_id."""

    def __init__(self, path: str | Path, user_id: str = "local"):
        self.path = Path(path)
        self.user_id = user_id
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.path))
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(_SCHEMA)
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    # -- profiles ------------------------------------------------------------
    def get_profile(self) -> dict:
        row = self._conn.execute(
            "SELECT * FROM profiles WHERE user_id = ?", (self.user_id,)
        ).fetchone()
        if row is None:
            return {"user_id": self.user_id, "first_name": "", "last_name": "",
                    "about": "", "language": "auto", "timezone": ""}
        return dict(row)

    def save_profile(self, first_name: str = "", last_name: str = "",
                     about: str = "", language: str = "auto",
                     timezone: str = "") -> dict:
        now = datetime.now().isoformat(timespec="seconds")
        self._conn.execute(
            """INSERT INTO profiles
               (user_id, first_name, last_name, about, language, timezone,
                updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(user_id) DO UPDATE SET
                 first_name=excluded.first_name, last_name=excluded.last_name,
                 about=excluded.about, language=excluded.language,
                 timezone=excluded.timezone, updated_at=excluded.updated_at""",
            (self.user_id, first_name, last_name, about, language,
             timezone, now))
        self._conn.commit()
        return self.get_profile()

    # -- user_memory -----------------------------------------------------------
    def remember(self, key: str, value: str, category: str = "notes",
                 updated_at: str | None = None) -> None:
        """Store a fact. `updated_at` is for sync only: when a server row
        is pulled, its own timestamp is kept so newer-wins comparisons
        stay honest; otherwise the stamp is now (UTC)."""
        if _is_secret_key(key):
            raise ValueError("refusing to store a secret as a memory fact")
        value = (value or "").strip()
        if not value:
            raise ValueError("empty value")
        stamp = _normalise_ts(updated_at) if updated_at else _utcnow_iso()
        self._conn.execute(
            """INSERT INTO user_memory
               (user_id, category, key, value, updated_at)
               VALUES (?, ?, ?, ?, ?)
               ON CONFLICT(user_id, category, key) DO UPDATE SET
                 value=excluded.value, updated_at=excluded.updated_at""",
            (self.user_id, category, key, value[:380], stamp))
        self._conn.commit()

    def get(self, key: str, category: str = "notes") -> dict | None:
        """Exact lookup of one memory row (sync needs this, not a
        substring search)."""
        row = self._conn.execute(
            "SELECT category, key, value, updated_at FROM user_memory "
            "WHERE user_id=? AND category=? AND key=?",
            (self.user_id, category, key)).fetchone()
        return dict(row) if row else None

    def forget(self, key: str, category: str = "notes") -> bool:
        cur = self._conn.execute(
            "DELETE FROM user_memory WHERE user_id=? AND category=? AND key=?",
            (self.user_id, category, key))
        self._conn.commit()
        return cur.rowcount > 0

    def search(self, query: str = "", limit: int = 8) -> list[dict]:
        query = (query or "").strip().lower()
        rows = self._conn.execute(
            "SELECT category, key, value, updated_at FROM user_memory "
            "WHERE user_id=? ORDER BY updated_at DESC", (self.user_id,)
        ).fetchall()
        out = []
        for row in rows:
            d = dict(row)
            if not query:
                out.append(d)
            elif (query in d["key"].lower() or query in d["value"].lower()
                  or query in d["category"].lower()):
                out.append(d)
            if len(out) >= limit:
                break
        return out

    def counts(self) -> dict:
        rows = self._conn.execute(
            "SELECT category, COUNT(*) c FROM user_memory WHERE user_id=? "
            "GROUP BY category", (self.user_id,)).fetchall()
        counts = {r["category"]: r["c"] for r in rows}
        total = sum(counts.values())
        return {"total": total, "by_category": counts}

    # -- daily_runs -------------------------------------------------------------
    def log_run(self, job: str, ok: bool, detail: str = "") -> None:
        self._conn.execute(
            "INSERT INTO daily_runs (user_id, job, run_at, ok, detail) "
            "VALUES (?, ?, ?, ?, ?)",
            (self.user_id, job,
             datetime.now().isoformat(timespec="seconds"),
             1 if ok else 0, detail[:500]))
        self._conn.commit()

    def recent_runs(self, limit: int = 20) -> list[dict]:
        rows = self._conn.execute(
            "SELECT job, run_at, ok, detail FROM daily_runs WHERE user_id=? "
            "ORDER BY run_at DESC LIMIT ?", (self.user_id, limit)).fetchall()
        return [dict(r) for r in rows]
