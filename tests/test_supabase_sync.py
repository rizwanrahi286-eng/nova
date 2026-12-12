"""Tests for the Supabase P2 sync fixes (auth.py + memory_store.py).

Covers the 4 bugs found in the 2026-12-05 "sab kro kam" review:
  1. upserts 409 without a Prefer header,
  2. no token refresh (JWT dies after ~1h),
  3. naive local datetime watermark misses ~5h of rows on PKT,
  4. "newer wins" promised but not implemented.
Stdlib unittest, no network, no Supabase project. The HTTP layer is
stubbed at urllib.request.urlopen / module _request level.
"""

import json
import tempfile
import time
import unittest
import urllib.request
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


class FakeResponse:
    def __init__(self, payload):
        self._payload = json.dumps(payload).encode("utf-8")

    def read(self):
        return self._payload

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeConfig:
    """Dict-backed stand-in for nova.config.Config (get/set only)."""

    def __init__(self):
        self.data = {}

    def get(self, *keys, default=None):
        node = self.data
        for key in keys:
            if not isinstance(node, dict):
                return default
            node = node.get(key)
            if node is None:
                return default
        return node

    def set(self, *keys, value):
        node = self.data
        for key in keys[:-1]:
            node = node.setdefault(key, {})
        node[keys[-1]] = value


class FakePaths:
    def __init__(self, db_file):
        self.db_file = db_file


class FakeClient:
    """Stand-in SupabaseClient for SyncEngine tests."""

    def __init__(self, server_rows=None):
        self.configured = True
        self.access_token = "tok"
        self.server_rows = list(server_rows or [])
        self.pushed = []

    def fetch_memory(self, updated_after=None):
        return list(self.server_rows)

    def push_memory(self, rows):
        self.pushed.extend(rows)


def seed_db(db_file, rows):
    """rows: list of (key, value, category, updated_at)."""
    from nova.memory_store import MemoryDB
    db = MemoryDB(db_file, user_id="local")
    for key, value, category, stamp in rows:
        db.remember(key, value, category=category, updated_at=stamp)
    db.close()


class TestUpsertPreferHeader(unittest.TestCase):
    def test_upserts_send_merge_duplicates(self):
        import nova.supabase.auth as auth
        captured = []
        orig_urlopen = urllib.request.urlopen

        def fake_urlopen(req, timeout=30):
            captured.append(req)
            return FakeResponse({})

        urllib.request.urlopen = fake_urlopen
        try:
            client = auth.SupabaseClient("https://example.supabase.co", "anon")
            client.access_token = "tok"
            client.user_id = "u1"
            client.save_profile(first_name="Muhammad")
            client.push_memory([{"category": "notes", "key": "k",
                                 "value": "v"}])
        finally:
            urllib.request.urlopen = orig_urlopen
        posts = [r for r in captured if r.get_method() == "POST"]
        self.assertEqual(len(posts), 2)
        for req in posts:
            self.assertEqual(req.get_header("Prefer"),
                             "resolution=merge-duplicates")


class TestTokenRefresh(unittest.TestCase):
    def test_expired_token_refreshes_before_rest_call(self):
        import nova.supabase.auth as auth
        calls = []
        orig_request = auth._request

        def fake_request(url, method, body=None, token=None, anon_key="",
                         prefer=None):
            calls.append((url, token))
            if "grant_type=refresh_token" in url:
                return {"access_token": "new-tok", "refresh_token": "rt2",
                        "expires_in": 3600, "user": {"id": "u1"}}
            return []

        auth._request = fake_request
        try:
            client = auth.SupabaseClient("https://example.supabase.co",
                                         "anon")
            client.access_token = "old-tok"
            client.refresh_token = "rt"
            client.expires_at = time.time() - 10  # expired
            client.user_id = "u1"
            client.fetch_memory()
        finally:
            auth._request = orig_request
        self.assertEqual(client.access_token, "new-tok")
        self.assertEqual(len(calls), 2)
        self.assertIn("grant_type=refresh_token", calls[0][0])
        self.assertEqual(calls[1][1], "new-tok")

    def test_no_refresh_token_raises_instead_of_silent_401(self):
        import nova.supabase.auth as auth
        client = auth.SupabaseClient("https://example.supabase.co", "anon")
        client.access_token = "old-tok"
        client.refresh_token = None
        client.expires_at = time.time() - 10
        with self.assertRaises(auth.SupabaseError):
            client.fetch_memory()


class TestSyncEngine(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_file = str(Path(self.tmp.name) / "nova.db")
        self.config = FakeConfig()
        self.paths = FakePaths(self.db_file)

    def tearDown(self):
        self.tmp.cleanup()

    def _engine(self, server_rows=None):
        import nova.supabase.auth as auth
        return auth.SyncEngine(FakeClient(server_rows), self.paths,
                               self.config)

    def test_watermark_is_utc(self):
        seed_db(self.db_file, [
            ("k1", "v1", "notes", "2026-12-01T10:00:00+00:00"),
        ])
        report = self._engine().sync()
        self.assertEqual(report["pushed"], 1)
        wm = self.config.get("supabase", "last_sync")
        self.assertTrue(wm.endswith("+00:00"), wm)

    def test_push_only_rows_newer_than_watermark(self):
        seed_db(self.db_file, [
            ("old", "v-old", "notes", "2026-01-01T00:00:00+00:00"),
            ("new", "v-new", "notes", "2026-12-01T00:00:00+00:00"),
        ])
        self.config.set("supabase", "last_sync",
                        value="2026-06-01T00:00:00+00:00")
        engine = self._engine()
        report = engine.sync()
        self.assertEqual(report["pushed"], 1)
        self.assertEqual(engine.client.pushed[0]["key"], "new")

    def test_pull_newer_wins_local_kept_when_local_newer(self):
        seed_db(self.db_file, [
            ("agency", "local-new", "projects",
             "2030-01-01T00:00:00+00:00"),
        ])
        server = [{"category": "projects", "key": "agency",
                   "value": "server-old",
                   "updated_at": "2026-01-01T00:00:00+00:00"}]
        report = self._engine(server).sync()
        self.assertEqual(report["pulled"], 0)
        self.assertEqual(len(report["conflicts"]), 1)
        from nova.memory_store import MemoryDB
        db = MemoryDB(self.db_file, user_id="local")
        try:
            self.assertEqual(db.get("agency", "projects")["value"],
                             "local-new")
        finally:
            db.close()

    def test_pull_newer_wins_server_applied_when_server_newer(self):
        seed_db(self.db_file, [
            ("agency", "local-old", "projects",
             "2026-01-01T00:00:00+00:00"),
        ])
        server = [{"category": "projects", "key": "agency",
                   "value": "server-new",
                   "updated_at": "2031-01-01T00:00:00+00:00"}]
        report = self._engine(server).sync()
        self.assertEqual(report["pulled"], 1)
        self.assertEqual(report["conflicts"], [])
        from nova.memory_store import MemoryDB
        db = MemoryDB(self.db_file, user_id="local")
        try:
            row = db.get("agency", "projects")
            self.assertEqual(row["value"], "server-new")
            # The server timestamp is preserved, not stamped with now().
            self.assertEqual(row["updated_at"], "2031-01-01T00:00:00+00:00")
        finally:
            db.close()


if __name__ == "__main__":
    unittest.main()
