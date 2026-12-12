"""Nova — auth + front-reset tests (headless, stdlib unittest).

Covers the corrected auth flow, all without Qt:
  * first-run order: a missing / corrupt / incomplete account file is
    NOT an account — the app must open on SIGN-UP, never log-in
  * sign-up validation (every field required, Country included,
    valid email, >= 8 chars) and field order
  * exact log-in errors: "Incorrect email" / "Incorrect password" /
    "Email and password incorrect" (never a generic message, and a
    wrong credential never opens the app)
  * password reset is a REAL email: a local test SMTP server proves
    a message is actually delivered to the registered address with
    a 6-digit code in it; the code is NEVER returned to the caller
    and never shown on screen
  * reset with no SMTP/Supabase configured: setup-required, nothing
    sent, no live code left behind
  * reset with a failing SMTP server: the real error is reported,
    nothing claimed sent, no live code left behind
  * Supabase path (fake client): signup/login/reset go through
    Supabase when configured; a rejected cloud sign-in never opens
    the app; an unreachable cloud falls back to local log-in
  * API key + SMTP password encrypted storage (stored files never
    contain the plaintext secret)

The Qt auth gate (dashboard refuses to construct before log-in +
API key) and the full corrected flow through the real AuthWindow
are covered by tests/qt_boot_test.py, which drives it offscreen.
"""

import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from nova.agent import Agent
from nova.auth import (ERR_INCORRECT_BOTH, ERR_INCORRECT_EMAIL,
                       ERR_INCORRECT_PASSWORD, AccountStore,
                       login_account, signup_account, validate_signup)
from nova.keystore import Keystore
from nova.paths import NovaPaths
from smtp_test_server import TestSMTPServer


def _smtp_dict(server):
    return {"enabled": True, "server": "127.0.0.1", "port": server.port,
            "username": "nova-sender@example.com", "tls": False}


class TestSignupValidation(unittest.TestCase):
    def test_all_fields_required(self):
        # (first, last, country, about, email, password)
        self.assertTrue(validate_signup("", "X", "PK", "about", "a@b.com",
                                        "password123"))
        self.assertTrue(validate_signup("A", "", "PK", "about", "a@b.com",
                                        "password123"))
        self.assertTrue(validate_signup("A", "B", "", "about", "a@b.com",
                                        "password123"))
        self.assertTrue(validate_signup("A", "B", "PK", "", "a@b.com",
                                        "password123"))
        self.assertTrue(validate_signup("A", "B", "PK", "about", "",
                                        "password123"))
        self.assertTrue(validate_signup("A", "B", "PK", "about", "a@b.com",
                                        ""))

    def test_bad_email_rejected(self):
        self.assertTrue(validate_signup("A", "B", "PK", "about",
                                        "not-an-email", "password123"))
        self.assertTrue(validate_signup("A", "B", "PK", "about", "a@b",
                                        "password123"))

    def test_short_password_rejected(self):
        self.assertTrue(validate_signup("A", "B", "PK", "about", "a@b.com",
                                        "short7"))
        self.assertEqual(validate_signup("A", "B", "PK", "about", "a@b.com",
                                         "password"), [])

    def test_valid_signup_passes(self):
        self.assertEqual(validate_signup("Muhammad", "Rizwan", "Pakistan",
                                         "student", "test@example.com",
                                         "password123"), [])


class TestFirstRunOrder(unittest.TestCase):
    """A first run must open on SIGN-UP, never log-in."""

    def test_missing_file_is_not_an_account(self):
        tmp = tempfile.mkdtemp(prefix="nova-firstrun-")
        store = AccountStore(Path(tmp) / "account.json")
        self.assertFalse(store.exists())

    def test_corrupt_file_is_not_an_account(self):
        tmp = tempfile.mkdtemp(prefix="nova-firstrun-")
        path = Path(tmp) / "account.json"
        path.write_text("{not json", encoding="utf-8")
        self.assertFalse(AccountStore(path).exists())

    def test_incomplete_file_is_not_an_account(self):
        # The old bug: any existing file counted as an account, so a
        # first run could land on the log-in screen with no account.
        tmp = tempfile.mkdtemp(prefix="nova-firstrun-")
        path = Path(tmp) / "account.json"
        path.write_text(json.dumps({"email": "a@b.com"}), encoding="utf-8")
        self.assertFalse(AccountStore(path).exists())
        path.write_text(json.dumps({"email": "", "password_hash": "x",
                                    "salt": "00"}), encoding="utf-8")
        self.assertFalse(AccountStore(path).exists())

    def test_complete_account_exists(self):
        tmp = tempfile.mkdtemp(prefix="nova-firstrun-")
        store = AccountStore(Path(tmp) / "account.json")
        store.create("A", "B", "a@b.com", "password123", about="x",
                     country="Pakistan")
        self.assertTrue(store.exists())
        self.assertEqual(store.profile()["country"], "Pakistan")


class TestAccountStore(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="nova-auth-test-")
        self.store = AccountStore(Path(self.tmp) / "account.json")

    def test_create_and_verify(self):
        self.store.create("Muhammad", "Rizwan", "test@example.com",
                          "password123", about="student", country="Pakistan")
        self.assertTrue(self.store.exists())
        self.assertTrue(self.store.verify("test@example.com", "password123"))
        self.assertTrue(self.store.verify("TEST@EXAMPLE.COM", "password123"))

    def test_wrong_password_rejected(self):
        self.store.create("A", "B", "a@b.com", "password123", about="x",
                          country="PK")
        self.assertFalse(self.store.verify("a@b.com", "wrongpassword"))
        self.assertFalse(self.store.verify("a@b.com", "password12"))
        self.assertFalse(self.store.verify("a@b.com", ""))

    def test_wrong_email_rejected(self):
        self.store.create("A", "B", "a@b.com", "password123", about="x",
                          country="PK")
        self.assertFalse(self.store.verify("other@b.com", "password123"))

    def test_create_rejects_bad_signup(self):
        with self.assertRaises(ValueError):
            self.store.create("A", "B", "a@b.com", "short", about="x",
                              country="PK")
        with self.assertRaises(ValueError):
            self.store.create("A", "B", "bad-email", "password123",
                              about="x", country="PK")
        with self.assertRaises(ValueError):
            self.store.create("A", "B", "a@b.com", "password123",
                              about="x", country="")
        self.assertFalse(self.store.exists())

    def test_password_never_stored_plaintext(self):
        self.store.create("A", "B", "a@b.com", "password123", about="x",
                          country="PK")
        raw = (Path(self.tmp) / "account.json").read_text(encoding="utf-8")
        self.assertNotIn("password123", raw)
        data = json.loads(raw)
        self.assertIn("password_hash", data)
        self.assertIn("salt", data)


class TestLoginErrors(unittest.TestCase):
    """Exact errors: email first, then password, never generic."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="nova-login-err-")
        self.store = AccountStore(Path(self.tmp) / "account.json")
        self.store.create("A", "B", "a@b.com", "password123", about="x",
                          country="PK")

    def test_correct_credentials_no_error(self):
        self.assertIsNone(
            self.store.login_error("a@b.com", "password123"))

    def test_unregistered_email(self):
        self.assertEqual(
            self.store.login_error("nobody@b.com", "password123"),
            ERR_INCORRECT_EMAIL)

    def test_right_email_wrong_password(self):
        self.assertEqual(
            self.store.login_error("a@b.com", "wrongpassword"),
            ERR_INCORRECT_PASSWORD)

    def test_both_wrong(self):
        self.assertEqual(
            self.store.login_error("nobody@b.com", "wrongpassword"),
            ERR_INCORRECT_BOTH)

    def test_login_account_local_mode(self):
        ok, _err, mode = login_account(self.store, "a@b.com",
                                       "password123")
        self.assertTrue(ok)
        self.assertEqual(mode, "local")
        ok, err, _mode = login_account(self.store, "a@b.com",
                                       "wrongpassword")
        self.assertFalse(ok)
        self.assertEqual(err, ERR_INCORRECT_PASSWORD)
        ok, err, _mode = login_account(self.store, "nobody@b.com",
                                       "wrongpassword")
        self.assertFalse(ok)
        self.assertEqual(err, ERR_INCORRECT_BOTH)


class TestPasswordResetRealEmail(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="nova-reset-test-")
        self.store = AccountStore(Path(self.tmp) / "account.json")
        self.store.create("A", "B", "a@b.com", "password123", about="x",
                          country="PK")

    def test_unknown_email_errors_and_sends_nothing(self):
        with TestSMTPServer() as server:
            result = self.store.request_reset(
                "nobody@b.com", smtp=_smtp_dict(server),
                smtp_password="app-password")
        self.assertFalse(result["ok"])
        self.assertFalse(result["emailed"])
        self.assertNotIn("code", result)
        self.assertEqual(server.messages, [])

    def test_real_email_is_sent_with_code_and_code_never_returned(self):
        with TestSMTPServer() as server:
            result = self.store.request_reset(
                "a@b.com", smtp=_smtp_dict(server),
                smtp_password="app-password")
        self.assertTrue(result["ok"])
        self.assertTrue(result["emailed"])
        self.assertEqual(result["via"], "smtp")
        # The code is NEVER handed back to the caller / screen.
        self.assertNotIn("code", result)
        # Exactly one real email, to the registered address, with a
        # 6-digit code in it.
        self.assertEqual(len(server.messages), 1)
        msg = server.messages[0]
        self.assertEqual(msg["to"], ["a@b.com"])
        self.assertEqual(msg["from"], "nova-sender@example.com")
        match = re.search(r"(\d{6})", msg["data"])
        self.assertIsNotNone(match, f"no 6-digit code in email: {msg}")
        code = match.group(1)
        # The code from the delivered email resets the password.
        self.assertFalse(self.store.verify_reset_code("a@b.com", "000000"))
        self.assertTrue(self.store.verify_reset_code("a@b.com", code))
        self.store.reset_password("a@b.com", code, "newpassword99")
        self.assertTrue(self.store.verify("a@b.com", "newpassword99"))
        self.assertFalse(self.store.verify("a@b.com", "password123"))

    def test_code_is_single_use(self):
        with TestSMTPServer() as server:
            result = self.store.request_reset(
                "a@b.com", smtp=_smtp_dict(server),
                smtp_password="app-password")
            self.assertTrue(result["ok"])
            code = re.search(r"(\d{6})",
                             server.messages[0]["data"]).group(1)
        self.store.reset_password("a@b.com", code, "newpassword99")
        self.assertFalse(self.store.verify_reset_code("a@b.com", code))
        with self.assertRaises(ValueError):
            self.store.reset_password("a@b.com", code, "anotherpass99")

    def test_expired_code_rejected(self):
        with TestSMTPServer() as server:
            result = self.store.request_reset(
                "a@b.com", smtp=_smtp_dict(server),
                smtp_password="app-password")
            self.assertTrue(result["ok"])
            code = re.search(r"(\d{6})",
                             server.messages[0]["data"]).group(1)
        data = json.loads((Path(self.tmp) / "account.json").read_text())
        data["reset_code_expires"] = "2000-01-01T00:00:00+00:00"
        (Path(self.tmp) / "account.json").write_text(json.dumps(data))
        self.assertFalse(self.store.verify_reset_code("a@b.com", code))
        with self.assertRaises(ValueError):
            self.store.reset_password("a@b.com", code, "newpassword99")

    def test_reset_rejects_short_new_password(self):
        with TestSMTPServer() as server:
            self.store.request_reset("a@b.com", smtp=_smtp_dict(server),
                                     smtp_password="app-password")
            code = re.search(r"(\d{6})",
                             server.messages[0]["data"]).group(1)
        with self.assertRaises(ValueError):
            self.store.reset_password("a@b.com", code, "short")

    def test_no_sender_configured_sends_nothing(self):
        # Neither SMTP nor Supabase: plain setup-required message,
        # nothing sent, no live code left behind.
        result = self.store.request_reset("a@b.com")
        self.assertFalse(result["ok"])
        self.assertFalse(result["emailed"])
        self.assertTrue(result["needs_setup"])
        self.assertNotIn("code", result)
        data = json.loads((Path(self.tmp) / "account.json").read_text())
        self.assertIsNone(data["reset_code_hash"])
        self.assertFalse(self.store.verify_reset_code("a@b.com", "123456"))

    def test_smtp_failure_reports_real_error_and_leaves_no_code(self):
        # Server on a closed port: the send fails, the real error is
        # reported, nothing is claimed sent, no live code remains.
        dead = {"enabled": True, "server": "127.0.0.1", "port": 1,
                "username": "nova-sender@example.com", "tls": False}
        result = self.store.request_reset("a@b.com", smtp=dead,
                                          smtp_password="app-password")
        self.assertFalse(result["ok"])
        self.assertFalse(result["emailed"])
        self.assertTrue(result["send_error"])
        self.assertNotIn("code", result)
        data = json.loads((Path(self.tmp) / "account.json").read_text())
        self.assertIsNone(data["reset_code_hash"])


class _FakeSupabase:
    """Duck-typed stand-in for nova.supabase.auth.SupabaseClient."""

    configured = True

    def __init__(self, mode="ok"):
        self.mode = mode
        self.signups: list[str] = []
        self.signins: list[str] = []
        self.resets: list[str] = []

    def sign_up(self, email, password, first_name="", last_name=""):
        self.signups.append(email)
        if self.mode == "signup-fail":
            raise Exception("Supabase HTTP 400: User already registered")
        return {"user_id": "fake-user", "email": email}

    def sign_in(self, email, password):
        self.signins.append(email)
        if self.mode == "bad-credentials":
            raise Exception("Supabase HTTP 400: Invalid login credentials")
        if self.mode == "unreachable":
            raise Exception("Supabase unreachable: connection failed")
        return {"user_id": "fake-user", "email": email}

    def reset_password(self, email):
        self.resets.append(email)
        if self.mode == "reset-fail":
            raise Exception("Supabase HTTP 500: mail server error")
        return {}


class TestSupabasePath(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="nova-supabase-")
        self.store = AccountStore(Path(self.tmp) / "account.json")
        self.store.create("A", "B", "a@b.com", "password123", about="x",
                          country="PK")

    def test_reset_via_supabase_sends_real_link_request(self):
        fake = _FakeSupabase()
        result = self.store.request_reset("a@b.com", supabase_client=fake)
        self.assertTrue(result["ok"])
        self.assertTrue(result["emailed"])
        self.assertEqual(result["via"], "supabase")
        self.assertEqual(fake.resets, ["a@b.com"])
        self.assertNotIn("code", result)
        # No local code was created for the Supabase path.
        data = json.loads((Path(self.tmp) / "account.json").read_text())
        self.assertIsNone(data["reset_code_hash"])

    def test_reset_via_supabase_failure_reports_error(self):
        fake = _FakeSupabase(mode="reset-fail")
        result = self.store.request_reset("a@b.com", supabase_client=fake)
        self.assertFalse(result["ok"])
        self.assertFalse(result["emailed"])
        self.assertIn("mail server", result["error"])

    def test_signup_goes_through_supabase_when_configured(self):
        tmp = tempfile.mkdtemp(prefix="nova-supabase-signup-")
        store = AccountStore(Path(tmp) / "account.json")
        fake = _FakeSupabase()
        ok, err = signup_account(store, "A", "B", "PK", "x", "a@b.com",
                                 "password123", supabase_client=fake)
        self.assertTrue(ok, err)
        self.assertEqual(fake.signups, ["a@b.com"])
        self.assertTrue(store.exists())

    def test_signup_stops_when_supabase_rejects(self):
        tmp = tempfile.mkdtemp(prefix="nova-supabase-signup-")
        store = AccountStore(Path(tmp) / "account.json")
        fake = _FakeSupabase(mode="signup-fail")
        ok, err = signup_account(store, "A", "B", "PK", "x", "a@b.com",
                                 "password123", supabase_client=fake)
        self.assertFalse(ok)
        self.assertIn("already registered", err)
        self.assertFalse(store.exists())

    def test_login_via_supabase_success(self):
        fake = _FakeSupabase()
        ok, err, mode = login_account(self.store, "a@b.com", "password123",
                                      supabase_client=fake)
        self.assertTrue(ok, err)
        self.assertEqual(mode, "supabase")

    def test_login_via_supabase_rejected_never_opens(self):
        fake = _FakeSupabase(mode="bad-credentials")
        ok, err, _mode = login_account(self.store, "a@b.com",
                                       "wrongpassword",
                                       supabase_client=fake)
        self.assertFalse(ok)
        self.assertEqual(err, ERR_INCORRECT_PASSWORD)
        ok, err, _mode = login_account(self.store, "nobody@b.com",
                                       "wrongpassword",
                                       supabase_client=fake)
        self.assertFalse(ok)
        self.assertEqual(err, ERR_INCORRECT_BOTH)

    def test_login_supabase_unreachable_falls_back_local(self):
        fake = _FakeSupabase(mode="unreachable")
        ok, _err, mode = login_account(self.store, "a@b.com",
                                       "password123",
                                       supabase_client=fake)
        self.assertTrue(ok)
        self.assertEqual(mode, "supabase-offline")
        ok, err, _mode = login_account(self.store, "a@b.com",
                                       "wrongpassword",
                                       supabase_client=fake)
        self.assertFalse(ok)
        self.assertEqual(err, ERR_INCORRECT_PASSWORD)


class TestApiKeyEncrypted(unittest.TestCase):
    def test_key_never_stored_plaintext(self):
        tmp = tempfile.mkdtemp(prefix="nova-key-test-")
        agent = Agent(paths=NovaPaths(Path(tmp)))
        mechanism = agent.save_key("AIzaTestKey1234567890")
        self.assertIn(mechanism, ("fernet", "chacha20-hmac"))
        store_file = Path(tmp) / "keystore" / "gemini_key.json"
        raw = store_file.read_text(encoding="utf-8")
        self.assertNotIn("AIzaTestKey1234567890", raw)
        self.assertEqual(agent.keystore.load_key(), "AIzaTestKey1234567890")
        self.assertTrue(agent.has_key())

    def test_smtp_password_never_stored_plaintext(self):
        tmp = tempfile.mkdtemp(prefix="nova-smtp-test-")
        store = Keystore(Path(tmp) / "smtp")
        store.save_key("smtp-app-password-xyz")
        raw = (Path(tmp) / "smtp" / "gemini_key.json").read_text()
        self.assertNotIn("smtp-app-password-xyz", raw)
        self.assertEqual(store.load_key(), "smtp-app-password-xyz")


if __name__ == "__main__":
    unittest.main()
