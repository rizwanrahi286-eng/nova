"""Nova — local account + password reset (pure logic, no Qt).

The account lives on this machine only: ``account.json`` under the
Nova data dir, password hashed with scrypt, never stored in plaintext.
This module is the single source of truth for the auth rules; the GUI
(nova.gui.auth_window) and the old LoginOverlay both delegate to it,
and the unit tests exercise it headless.

Auth flow (exactly as ordered):
  1. First run, no valid account yet: SIGN-UP ONLY — First Name,
     Last Name, Country, About, Email, Password (all required, valid
     email, password minimum 8 characters). No log-in form is shown
     before an account exists.
  2. After sign-up: LOG IN — Email + Password only, checked exactly
     against the signed-up credentials. A wrong email or password
     shows the exact error and opens nothing:
       email not registered        -> "Incorrect email"
       email right, password wrong -> "Incorrect password"
       both wrong                  -> "Email and password incorrect"
  3. After log-in: API KEY — Gemini key, stored encrypted in the
     existing keystore (never plaintext). On later runs the API step
     is skipped when a key is already stored.

Password reset — a real email, never a dummy:
  A local desktop app has no email server of its own, so a reset
  email can only be sent through a sender the user sets up:
    a) Supabase Auth (when supabase.url + supabase.anon_key are in
       config.json): Supabase sends the real reset email (a reset
       link). Sign-up / log-in also go through Supabase then, so the
       account the reset works against is the same account.
    b) SMTP (Settings -> email server, e.g. smtp.gmail.com:587 with
       STARTTLS + a Gmail App Password, stored encrypted in the
       keystore): Nova sends a real 6-digit code to the registered
       email address. The screen says "code sent" ONLY after the
       SMTP send actually succeeds; a failure shows the real error.
    c) Neither configured: the reset screen says plainly that no
       email can be sent yet and points at Settings. NO code is ever
       shown on screen, and no email is ever claimed sent when it
       was not.
  The code is stored hashed, expires after 15 minutes, and is
  single-use. The old password is never stored or displayed.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import smtplib
import ssl
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from pathlib import Path

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
RESET_CODE_TTL = timedelta(minutes=15)
RESET_CODE_LENGTH = 6

# Exact log-in error messages (the user ordered these words).
ERR_INCORRECT_EMAIL = "Incorrect email"
ERR_INCORRECT_PASSWORD = "Incorrect password"
ERR_INCORRECT_BOTH = "Email and password incorrect"


def validate_signup(first_name: str, last_name: str, country: str,
                    about: str, email: str, password: str) -> list[str]:
    """Return a list of validation errors (empty = valid).

    Field order is the sign-up form order: First Name, Last Name,
    Country, About, Email, Password.
    """
    errors: list[str] = []
    if not (first_name or "").strip():
        errors.append("First name is required.")
    if not (last_name or "").strip():
        errors.append("Last name is required.")
    if not (country or "").strip():
        errors.append("Country is required.")
    if not (about or "").strip():
        errors.append("About is required.")
    if not (email or "").strip():
        errors.append("Email is required.")
    elif not _EMAIL_RE.match(email.strip()):
        errors.append("Enter a valid email address.")
    if not password:
        errors.append("Password is required.")
    elif len(password) < 8:
        errors.append("Password must be at least 8 characters.")
    return errors


def _hash_password(password: str, salt: bytes) -> str:
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, n=16384,
                          r=8, p=1, dklen=32).hex()


def _hash_code(code: str, salt: bytes) -> str:
    return hashlib.sha256(salt + code.encode("utf-8")).hexdigest()


def _password_matches(password: str, data: dict) -> bool:
    """Check a password against the stored scrypt hash (any email)."""
    try:
        salt = bytes.fromhex(data["salt"])
    except Exception:
        return False
    return secrets.compare_digest(
        _hash_password(password or "", salt), data.get("password_hash", ""))


class AccountStore:
    """Local-first account stored in ``account.json`` (scrypt hash)."""

    def __init__(self, path: str | Path):
        self.path = Path(path)

    # -- existence / profile ------------------------------------------------
    def exists(self) -> bool:
        """True ONLY for a complete, valid account.

        A missing file, a corrupt file, or a file without an email +
        password hash is NOT an account — the app must open on the
        sign-up form then, never on log-in. (The old check returned
        True for any existing file, which is how a first run could
        land on the log-in screen with no account to log into.)
        """
        data = self._read()
        return bool(data.get("email") and data.get("password_hash")
                    and data.get("salt"))

    def profile(self) -> dict:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except Exception:
            return {}
        return {k: data.get(k, "") for k in
                ("first_name", "last_name", "country", "email", "about",
                 "language", "timezone", "created", "cloud")}

    def update_profile(self, first_name: str, last_name: str,
                       country: str, about: str,
                       language: str = "auto",
                       timezone: str = "") -> dict:
        """Edit-profile (Settings -> Profile, 2026-12-23).

        Updates the display profile fields only. Email is the login
        identity and is deliberately NOT editable here (changing it
        would silently break log-in + password reset); the password
        hash/salt and reset state are untouched. Returns the new
        profile. Raises ValueError with a plain message on invalid
        input — nothing is written then."""
        if not self.exists():
            raise ValueError("No account exists yet — sign up first.")
        errors = []
        if not (first_name or "").strip():
            errors.append("First name is required.")
        if not (last_name or "").strip():
            errors.append("Last name is required.")
        if not (country or "").strip():
            errors.append("Country is required.")
        if not (about or "").strip():
            errors.append("About is required.")
        if errors:
            raise ValueError(" ".join(errors))
        data = self._read()
        data.update({
            "first_name": first_name.strip(),
            "last_name": last_name.strip(),
            "country": country.strip(),
            "about": about.strip(),
            "language": language or "auto",
            "timezone": timezone.strip(),
        })
        self._write(data)
        return self.profile()

    def change_password(self, current_password: str,
                        new_password: str) -> None:
        """Settings -> Profile password change: current password must
        match exactly, new one >= 8 chars. Raises ValueError plainly
        otherwise; nothing changes on failure."""
        if not self.exists():
            raise ValueError("No account exists yet — sign up first.")
        data = self._read()
        if not _password_matches(current_password or "", data):
            raise ValueError("Current password is incorrect.")
        if len(new_password or "") < 8:
            raise ValueError("New password must be at least 8 characters.")
        self.set_password(new_password)

    # -- sign-up / log-in ---------------------------------------------------
    def create(self, first_name: str, last_name: str, email: str,
               password: str, about: str = "", country: str = "",
               language: str = "auto", timezone: str = "") -> None:
        errors = validate_signup(first_name, last_name, country, about,
                                 email, password)
        if errors:
            raise ValueError(" ".join(errors))
        salt = secrets.token_bytes(16)
        data = {
            "first_name": first_name.strip(),
            "last_name": last_name.strip(),
            "country": country.strip(),
            "email": email.strip().lower(),
            "about": about.strip(),
            "language": language,
            "timezone": timezone,
            "password_hash": _hash_password(password, salt),
            "salt": salt.hex(),
            "created": datetime.now().isoformat(timespec="seconds"),
            "cloud": "local-only (Supabase not set up — P2)",
            "reset_code_hash": None,
            "reset_code_salt": None,
            "reset_code_expires": None,
        }
        self._write(data)

    def verify(self, email: str, password: str) -> bool:
        """True only when email AND password both match the account."""
        data = self._read()
        if not data:
            return False
        if data.get("email", "").lower() != (email or "").strip().lower():
            return False
        return _password_matches(password, data)

    def login_error(self, email: str, password: str) -> str | None:
        """Exact log-in error, or None when the credentials are right.

        The email is checked first, then the password:
          email not registered -> "Incorrect email"
          email right, password wrong -> "Incorrect password"
          both wrong -> "Email and password incorrect"
        """
        data = self._read()
        if not data or not data.get("email"):
            return ERR_INCORRECT_EMAIL
        email_ok = data.get("email", "").lower() == (
            email or "").strip().lower()
        password_ok = _password_matches(password, data)
        if email_ok and password_ok:
            return None
        if not email_ok and not password_ok:
            return ERR_INCORRECT_BOTH
        if not email_ok:
            return ERR_INCORRECT_EMAIL
        return ERR_INCORRECT_PASSWORD

    def set_password(self, new_password: str) -> None:
        if len(new_password or "") < 8:
            raise ValueError("Password must be at least 8 characters.")
        data = self._read()
        if not data:
            raise ValueError("No account exists yet.")
        salt = secrets.token_bytes(16)
        data["password_hash"] = _hash_password(new_password, salt)
        data["salt"] = salt.hex()
        data["reset_code_hash"] = None
        data["reset_code_salt"] = None
        data["reset_code_expires"] = None
        self._write(data)

    def mirror_cloud_account(self, email: str, password: str) -> None:
        """Create the local mirror for an account that already exists
        in the cloud (signed up on another device, so the cloud
        sign-in succeeded but this device has no local account yet).
        Profile fields stay blank until filled in; log-in works on
        email + password, including offline afterwards."""
        salt = secrets.token_bytes(16)
        self._write({
            "first_name": "", "last_name": "", "country": "",
            "email": email.strip().lower(), "about": "",
            "language": "auto", "timezone": "",
            "password_hash": _hash_password(password, salt),
            "salt": salt.hex(),
            "created": datetime.now().isoformat(timespec="seconds"),
            "cloud": "supabase (mirrored on sign-in)",
            "reset_code_hash": None, "reset_code_salt": None,
            "reset_code_expires": None,
        })

    # -- password reset -----------------------------------------------------
    def request_reset(self, email: str, smtp: dict | None = None,
                      smtp_password: str | None = None,
                      supabase_client=None) -> dict:
        """Request a password reset for the registered email.

        Returns a dict: {"ok": bool, "error": str, "emailed": bool,
        "via": "smtp" | "supabase" | None, "needs_setup": bool,
        "send_error": str}. ``code`` is NEVER returned — no code is
        ever shown on screen. When the email does not match the
        registered account, ok=False and nothing is generated/sent.

        Delivery, in priority order:
          1. Supabase (when a client is passed): Supabase Auth sends
             the real reset email (a reset link). No local code is
             created — the link is the reset.
          2. SMTP (when configured): a real 6-digit code is emailed
             to the registered address. "Sent" is reported ONLY when
             the SMTP send actually succeeds; a failure returns
             ok=False with the real SMTP error.
          3. Neither: ok=False, needs_setup=True — the UI must say
             plainly that no email can be sent yet and point at
             Settings. Nothing is generated, nothing is sent.
        """
        data = self._read()
        if not data or data.get("email", "").lower() != (
                email or "").strip().lower():
            return {"ok": False,
                    "error": "No account with that email address.",
                    "emailed": False, "via": None, "needs_setup": False,
                    "send_error": ""}
        registered = data["email"]
        # 1. Supabase Auth sends the real reset email (a link).
        if supabase_client is not None and getattr(
                supabase_client, "configured", True):
            try:
                supabase_client.reset_password(registered)
            except Exception as exc:
                return {"ok": False,
                        "error": f"Reset email could not be sent: {exc}",
                        "emailed": False, "via": None,
                        "needs_setup": False, "send_error": str(exc)}
            return {"ok": True, "error": "", "emailed": True,
                    "via": "supabase", "needs_setup": False,
                    "send_error": ""}
        # 2. SMTP: send a real code. No SMTP -> no code, no pretence.
        if not smtp_configured(smtp, smtp_password):
            return {"ok": False,
                    "error": "No email sender is set up yet. Set up the "
                             "sender email in Settings first, then try again.",
                    "emailed": False, "via": None, "needs_setup": True,
                    "send_error": ""}
        code = "".join(secrets.choice("0123456789")
                       for _ in range(RESET_CODE_LENGTH))
        salt = secrets.token_bytes(16)
        data["reset_code_hash"] = _hash_code(code, salt)
        data["reset_code_salt"] = salt.hex()
        data["reset_code_expires"] = (
            datetime.now(timezone.utc) + RESET_CODE_TTL).isoformat()
        self._write(data)
        sent, err = send_reset_email(smtp, smtp_password, registered, code)
        if not sent:
            # The email never went out — do not leave a live code that
            # can never be delivered.
            data["reset_code_hash"] = None
            data["reset_code_salt"] = None
            data["reset_code_expires"] = None
            self._write(data)
            return {"ok": False,
                    "error": f"Reset email could not be sent: {err}",
                    "emailed": False, "via": None, "needs_setup": False,
                    "send_error": err}
        return {"ok": True, "error": "", "emailed": True, "via": "smtp",
                "needs_setup": False, "send_error": ""}

    def verify_reset_code(self, email: str, code: str) -> bool:
        data = self._read()
        if not data or data.get("email", "").lower() != (
                email or "").strip().lower():
            return False
        if not data.get("reset_code_hash") or not data.get("reset_code_expires"):
            return False
        try:
            expires = datetime.fromisoformat(data["reset_code_expires"])
        except Exception:
            return False
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=timezone.utc)
        if datetime.now(timezone.utc) > expires:
            return False
        try:
            salt = bytes.fromhex(data["reset_code_salt"])
        except Exception:
            return False
        return secrets.compare_digest(
            _hash_code((code or "").strip(), salt),
            data["reset_code_hash"])

    def reset_password(self, email: str, code: str,
                       new_password: str) -> None:
        """Reset the password with a valid one-time code (single-use)."""
        if len(new_password or "") < 8:
            raise ValueError("Password must be at least 8 characters.")
        if not self.verify_reset_code(email, code):
            raise ValueError("Reset code is wrong or has expired.")
        self.set_password(new_password)  # clears the code (single-use)

    # -- storage ------------------------------------------------------------
    def _read(self) -> dict:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except Exception:
            return {}
        return data if isinstance(data, dict) else {}

    def _write(self, data: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(self.path.name + ".tmp")
        tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
        tmp.replace(self.path)
        try:
            os.chmod(self.path, 0o600)
        except Exception:
            pass


# ── email delivery ─────────────────────────────────────────────────────────

def smtp_configured(smtp: dict | None, smtp_password: str | None) -> bool:
    """True only when a sender email is fully set up (server + port +
    username + app password). Anything less cannot send a real email."""
    if not smtp or not smtp.get("enabled"):
        return False
    return bool(str(smtp.get("server", "")).strip()
                and str(smtp.get("username", "")).strip()
                and smtp_password)


def send_reset_email(smtp: dict, smtp_password: str | None, to_email: str,
                     code: str) -> tuple[bool, str]:
    """Send the reset code by email, using the user's own SMTP settings.

    Returns (True, "") on success, (False, reason) otherwise. No email
    is ever claimed sent when this returns False. Default is STARTTLS
    (smtp.gmail.com:587); a server that does not offer STARTTLS falls
    back to plain SMTP only when the settings explicitly say so
    ("tls": False — used by local test servers).
    """
    try:
        server = str(smtp.get("server", "")).strip()
        port = int(smtp.get("port") or 587)
        username = str(smtp.get("username", "")).strip()
        if not server or not username or not smtp_password:
            return False, "SMTP is not fully configured."
        msg = EmailMessage()
        msg["Subject"] = "Nova — your password reset code"
        msg["From"] = username
        msg["To"] = to_email
        msg.set_content(
            "Your Nova password reset code is: " + code + "\n\n"
            "It expires in 15 minutes and can be used once. "
            "If you did not ask for a reset, ignore this email.\n")
        context = ssl.create_default_context()
        with smtplib.SMTP(server, port, timeout=15) as client:
            client.ehlo()
            use_tls = smtp.get("tls", True)
            if use_tls:
                try:
                    client.starttls(context=context)
                except smtplib.SMTPException:
                    # A server that does not offer STARTTLS: plain SMTP
                    # is acceptable ONLY on loopback (local test servers).
                    # A remote server must use TLS — never downgrade
                    # credentials in transit to a real mail server.
                    if server not in ("127.0.0.1", "localhost", "::1"):
                        raise
                client.ehlo()
            client.login(username, smtp_password)
            client.send_message(msg)
        return True, ""
    except Exception as exc:
        return False, str(exc)


def test_smtp_login(smtp: dict, smtp_password: str | None,
                    send_test_to: str | None = None) -> tuple[bool, str]:
    """Check an SMTP sender setup: log in, and if send_test_to is
    given, send a real test email to that address. Returns
    (True, "") on success, (False, real error) otherwise."""
    try:
        server = str(smtp.get("server", "")).strip()
        port = int(smtp.get("port") or 587)
        username = str(smtp.get("username", "")).strip()
        if not server or not username or not smtp_password:
            return False, "Fill in server, username and app password first."
        context = ssl.create_default_context()
        with smtplib.SMTP(server, port, timeout=15) as client:
            client.ehlo()
            use_tls = smtp.get("tls", True)
            if use_tls:
                try:
                    client.starttls(context=context)
                except smtplib.SMTPException:
                    # Plain fallback only on loopback (local test
                    # servers); a remote server must use TLS.
                    if server not in ("127.0.0.1", "localhost", "::1"):
                        raise
                client.ehlo()
            client.login(username, smtp_password)
            if send_test_to:
                msg = EmailMessage()
                msg["Subject"] = "Nova — test email"
                msg["From"] = username
                msg["To"] = send_test_to
                msg.set_content(
                    "This is a test email from Nova. Your email server "
                    "is set up — password reset codes will arrive here.\n")
                client.send_message(msg)
        return True, ""
    except Exception as exc:
        return False, str(exc)


# ── Supabase-aware sign-up / log-in ────────────────────────────────────────

def signup_account(store: AccountStore, first_name: str, last_name: str,
                   country: str, about: str, email: str, password: str,
                   supabase_client=None, language: str = "auto",
                   timezone: str = "") -> tuple[bool, str]:
    """Create the account, through Supabase Auth first when it is
    configured (so the cloud account and the local account are the
    same one), then locally. Returns (True, "") or (False, error).
    A Supabase failure stops sign-up — no divergent local-only
    account is created behind the user's back."""
    errors = validate_signup(first_name, last_name, country, about,
                             email, password)
    if errors:
        return False, " ".join(errors)
    if supabase_client is not None and getattr(
            supabase_client, "configured", True):
        try:
            supabase_client.sign_up(email.strip().lower(), password,
                                    first_name.strip(), last_name.strip())
        except Exception as exc:
            return False, f"Sign-up failed: {exc}"
    try:
        store.create(first_name, last_name, email, password, about=about,
                     country=country, language=language, timezone=timezone)
    except ValueError as exc:
        return False, str(exc)
    return True, ""


def login_account(store: AccountStore, email: str, password: str,
                  supabase_client=None) -> tuple[bool, str, str]:
    """Log in. Returns (ok, error, mode) where mode is "local",
    "supabase", or "supabase-offline" (cloud unreachable, local
    credentials checked instead).

    When Supabase is configured, the cloud sign-in is tried first:
    success opens the app; a rejected sign-in never opens it (the
    exact local error — Incorrect email / Incorrect password /
    Email and password incorrect — is shown instead of Supabase's
    generic message); an unreachable cloud falls back to the local
    account, offline.
    """
    local_error = store.login_error(email, password)
    if supabase_client is None or not getattr(
            supabase_client, "configured", True):
        return (local_error is None, local_error or "", "local")
    try:
        supabase_client.sign_in((email or "").strip().lower(), password)
    except Exception as exc:
        text = str(exc)
        if "unreachable" in text or "timed out" in text.lower() \
                or "Temporary failure" in text or "Name or service" in text:
            # Cloud unreachable — offline log-in on the local account.
            return (local_error is None, local_error or "",
                    "supabase-offline")
        # Cloud rejected the sign-in: never open; show the exact error.
        return False, local_error or ERR_INCORRECT_BOTH, "supabase"
    # Cloud accepted: keep the local mirror in step for offline use.
    if local_error is None:
        return True, "", "supabase"
    try:
        if not store.exists():
            store.mirror_cloud_account((email or "").strip().lower(),
                                       password)
        else:
            store.set_password(password)
    except Exception:
        pass
    return True, "", "supabase"
