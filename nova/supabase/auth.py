"""Nova — Supabase auth + sync (P2 PREP ONLY).

No Supabase project exists yet, so nothing here runs against a real
backend until one is created (steps in SUPABASE_SETUP.md). The code is
written now so P2 is wiring, not design — and so the login flow can be
tested against the local account first.

Design:
  * Auth: Supabase Auth — email + password, password reset via email,
    optional magic link. No passwords stored by Nova; Supabase handles
    hashing. The local account (nova.gui.overlays.LocalAccount) keeps
    working offline; Supabase is an ADDITIONAL identity, not a
    replacement.
  * Sync: local-first. The SQLite store (nova.memory_store.MemoryDB) is
    the source of truth on the device. sync_up() pushes rows changed
    since the last sync; sync_down() pulls newer server rows. Conflicts
    resolve by updated_at (newer wins); a conflict is logged, never
    silently overwritten without a trace.
  * What NEVER syncs: the Gemini API key (encrypted, local only) and any
    file content from the user's machine.

HTTP is plain urllib (stdlib) against the Supabase REST + Auth
endpoints — no supabase-py dependency needed. The anon (public) key is
the only key Nova ever holds; the service-role key must NEVER be put in
the app.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

from ..memory_store import MemoryDB
from ..paths import NovaPaths


def _parse_ts(value: str | None):
    """ISO timestamp -> aware UTC datetime. Naive values are read as UTC
    (old local rows were stamped in naive local time); unparseable -> None."""
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class SupabaseError(Exception):
    pass


def _request(url: str, method: str, body: dict | None = None,
             token: str | None = None, anon_key: str = "",
             prefer: str | None = None) -> dict:
    headers = {"Content-Type": "application/json",
               "apikey": anon_key}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if prefer:
        # PostgREST upserts need this, otherwise a repeat POST on an
        # existing (user_id, category, key) answers 409 Conflict.
        headers["Prefer"] = prefer
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, headers=headers,
                                 method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            text = resp.read().decode("utf-8")
            return json.loads(text) if text else {}
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:400]
        raise SupabaseError(f"Supabase HTTP {exc.code}: {detail}")
    except Exception as exc:
        raise SupabaseError(f"Supabase unreachable: {exc}")


class SupabaseClient:
    """Minimal Supabase client: Auth (email/password) + REST tables."""

    def __init__(self, url: str, anon_key: str):
        self.url = url.rstrip("/")
        self.anon_key = anon_key
        self.access_token: str | None = None
        self.refresh_token: str | None = None
        self.expires_at: float | None = None  # epoch seconds, UTC
        self.user_id: str | None = None

    @property
    def configured(self) -> bool:
        return bool(self.url and self.anon_key)

    # -- auth ------------------------------------------------------------------
    def sign_up(self, email: str, password: str, first_name: str = "",
                last_name: str = "") -> dict:
        data = _request(f"{self.url}/auth/v1/signup", "POST", {
            "email": email, "password": password,
            "data": {"first_name": first_name, "last_name": last_name},
        }, anon_key=self.anon_key)
        return self._store_session(data)

    def sign_in(self, email: str, password: str) -> dict:
        data = _request(
            f"{self.url}/auth/v1/token?grant_type=password", "POST",
            {"email": email, "password": password}, anon_key=self.anon_key)
        return self._store_session(data)

    def reset_password(self, email: str) -> dict:
        return _request(f"{self.url}/auth/v1/recover", "POST",
                        {"email": email}, anon_key=self.anon_key)

    def _store_session(self, data: dict) -> dict:
        self.access_token = data.get("access_token")
        self.refresh_token = data.get("refresh_token") or self.refresh_token
        expires_in = data.get("expires_in")
        if expires_in:
            try:
                self.expires_at = time.time() + float(expires_in)
            except (TypeError, ValueError):
                self.expires_at = None
        user = data.get("user") or {}
        self.user_id = user.get("id")
        if not self.access_token or not self.user_id:
            raise SupabaseError(
                "Sign-in did not return a session — check email/password, "
                "and confirm the email if the project requires it.")
        return {"user_id": self.user_id,
                "email": user.get("email", "")}

    def refresh(self) -> dict:
        """Renew the access token (Supabase JWTs live ~1h)."""
        if not self.refresh_token:
            raise SupabaseError(
                "Session expired — sign in again (no refresh token).")
        data = _request(
            f"{self.url}/auth/v1/token?grant_type=refresh_token", "POST",
            {"refresh_token": self.refresh_token}, anon_key=self.anon_key)
        return self._store_session(data)

    def _ensure_token(self) -> None:
        """Refresh proactively when the token is expired or about to be
        (60s leeway), so a sync round never dies mid-way on a 401."""
        if not self.access_token:
            raise SupabaseError("not signed in")
        if self.expires_at and time.time() > self.expires_at - 60:
            self.refresh()

    # -- REST helpers --------------------------------------------------------------
    def _rest(self, table: str, method: str, body=None,
              query: str = "", prefer: str | None = None) -> list | dict:
        self._ensure_token()
        url = f"{self.url}/rest/v1/{table}{query}"
        return _request(url, method, body, token=self.access_token,
                        anon_key=self.anon_key, prefer=prefer)

    # -- profiles ----------------------------------------------------------------------
    def get_profile(self) -> dict | None:
        rows = self._rest("profiles", "GET",
                          query=f"?user_id=eq.{self.user_id}&select=*")
        return rows[0] if rows else None

    def save_profile(self, first_name: str = "", last_name: str = "",
                     about: str = "", language: str = "auto",
                     timezone: str = "") -> None:
        body = {"user_id": self.user_id, "first_name": first_name,
                "last_name": last_name, "about": about, "language": language,
                "timezone": timezone}
        self._rest("profiles", "POST", body,
                   query="?on_conflict=user_id",
                   prefer="resolution=merge-duplicates")

    # -- user_memory ----------------------------------------------------------------------
    def fetch_memory(self, updated_after: str | None = None) -> list[dict]:
        query = (f"?user_id=eq.{self.user_id}"
                 "&select=category,key,value,updated_at")
        if updated_after:
            # URL-encode the timestamp: a raw '+' in '+00:00' would be
            # read as a space by the query parser.
            query += ("&updated_at=gt."
                      + urllib.parse.quote(updated_after, safe=""))
        return self._rest("user_memory", "GET", query=query)

    def push_memory(self, rows: list[dict]) -> None:
        for row in rows:
            body = {"user_id": self.user_id, "category": row["category"],
                    "key": row["key"], "value": row["value"]}
            self._rest("user_memory", "POST", body,
                       query="?on_conflict=user_id,category,key",
                       prefer="resolution=merge-duplicates")

    def fetch_runs(self, limit: int = 50) -> list[dict]:
        return self._rest(
            "daily_runs", "GET",
            query=f"?user_id=eq.{self.user_id}&select=job,run_at,ok,detail"
                  f"&order=run_at.desc&limit={limit}")

    def push_run(self, job: str, ok: bool, detail: str = "") -> None:
        self._rest("daily_runs", "POST", {
            "user_id": self.user_id, "job": job, "ok": ok, "detail": detail})


# ── sync: local SQLite <-> Supabase ────────────────────────────────────────

class SyncEngine:
    """Local-first sync. The device SQLite store is the source of truth;
    sync pushes local rows and pulls newer server rows. Last-sync
    watermark lives in the local config (never in the cloud)."""

    def __init__(self, client: SupabaseClient, paths: NovaPaths,
                 config):
        self.client = client
        self.paths = paths
        self.config = config

    def _watermark(self) -> str:
        return self.config.get("supabase", "last_sync",
                               default="1970-01-01T00:00:00+00:00") or \
            "1970-01-01T00:00:00+00:00"

    def _set_watermark(self, value: str) -> None:
        self.config.set("supabase", "last_sync", value=value)

    def sync(self) -> dict:
        """One full sync round. Returns a report; raises SupabaseError on
        network/auth failure (the local data is untouched then).

        Newer wins, both ways: a local row is pushed only if it changed
        after the watermark; a server row is applied only if it is newer
        than the local copy. A server row older than the local copy is
        counted as a conflict and the local value is kept (it was already
        pushed, so the server catches up)."""
        if not self.client.configured or not self.client.access_token:
            raise SupabaseError("Supabase is not configured or not signed in")
        db = MemoryDB(self.paths.db_file, user_id="local")
        try:
            pushed = pulled = 0
            conflicts: list[str] = []
            watermark = _parse_ts(self._watermark())
            newest = watermark
            # Push first: only local rows changed since the watermark.
            # (Rows pulled later are already on the server, so pushing
            # first also avoids re-pushing them.)
            for row in db.search("", limit=1000):
                row_ts = _parse_ts(row.get("updated_at"))
                if row_ts and watermark and row_ts <= watermark:
                    continue
                self.client.push_memory([row])
                pushed += 1
                if row_ts and (newest is None or row_ts > newest):
                    newest = row_ts
            # Pull: server rows newer than the watermark.
            server_rows = self.client.fetch_memory(self._watermark())
            for row in server_rows:
                server_ts = _parse_ts(row.get("updated_at"))
                if server_ts and (newest is None or server_ts > newest):
                    newest = server_ts
                local = db.get(row["key"], row["category"])
                local_ts = _parse_ts(local.get("updated_at")) if local else None
                if local and server_ts and local_ts and server_ts <= local_ts:
                    conflicts.append(
                        f"{row['category']}/{row['key']}: local is newer, "
                        "kept local")
                    continue
                db.remember(row["key"], row["value"],
                            category=row["category"],
                            updated_at=row.get("updated_at"))
                pulled += 1
            now = _utcnow_iso()
            # Advance the watermark to the newest timestamp seen (never
            # backwards), so the next round does not re-fetch the same rows.
            wm_dt = _parse_ts(now)
            if newest and wm_dt and newest > wm_dt:
                wm_dt = newest
            self._set_watermark(
                wm_dt.isoformat(timespec="seconds") if wm_dt else now)
            return {"pushed": pushed, "pulled": pulled,
                    "conflicts": conflicts, "at": now}
        finally:
            db.close()
