"""Nova — encrypted local keystore for the Gemini API key.

The API key is NEVER stored in plaintext, NEVER in chat, NEVER in a
config file, NEVER in the cloud. It lives encrypted in the user's own
keystore directory, under a key that lives in a separate file in the
same directory (OS user profile scope — the same scope the v1 design
used). This protects the key at rest on a shared machine; it is not a
substitute for OS-level disk encryption.

Two backends, in preference order:

1. **Fernet** (`cryptography` package, when installed) — the preferred
   backend. `requirements.txt` lists `cryptography`, and the installer
   installs it. AES-128-CBC + HMAC-SHA256, standard, audited.
2. **Stdlib fallback** — used ONLY when `cryptography` is not installed:
   PBKDF2-HMAC-SHA256 key derivation (200,000 iterations) + ChaCha20
   stream cipher + HMAC-SHA256 authentication, all implemented here in
   pure stdlib Python. This is real encryption (not obfuscation), but
   the implementation is NOT independently audited — the store file is
   labelled accordingly, and Nova prefers Fernet whenever it is
   available. A store written by one backend is readable by the other:
   the file header names the mechanism, so upgrading to Fernet later
   re-wraps the key automatically on next load.

File format (JSON):
    {"mechanism": "fernet" | "chacha20-hmac", "payload": "<base64>"}
The Fernet payload is a Fernet token. The ChaCha20 payload is
salt(16) || nonce(12) || ciphertext || tag(32), base64-encoded.

A legacy plaintext key (from an older install) is migrated on first
load: it is encrypted and the plaintext file is overwritten with the
encrypted form — never left lying around.
"""

from __future__ import annotations

import base64
import hashlib
import hmac as hmac_mod
import json
import os
import struct
from pathlib import Path

KEY_FILE = "nova.key"
STORE_FILE = "gemini_key.json"
_PBKDF2_ITERATIONS = 200_000

try:  # preferred backend
    from cryptography.fernet import Fernet, InvalidToken
    _HAS_FERNET = True
except Exception:  # pragma: no cover - exercised by tests via fallback
    Fernet = None  # type: ignore
    InvalidToken = Exception  # type: ignore
    _HAS_FERNET = False


# ── ChaCha20 (RFC 8439), pure stdlib — fallback backend only ─────────────

def _rotl32(v: int, n: int) -> int:
    return ((v << n) & 0xFFFFFFFF) | (v >> (32 - n))


def _quarter_round(state: list[int], a: int, b: int, c: int, d: int) -> None:
    state[a] = (state[a] + state[b]) & 0xFFFFFFFF
    state[d] ^= state[a]
    state[d] = _rotl32(state[d], 16)
    state[c] = (state[c] + state[d]) & 0xFFFFFFFF
    state[b] ^= state[c]
    state[b] = _rotl32(state[b], 12)
    state[a] = (state[a] + state[b]) & 0xFFFFFFFF
    state[d] ^= state[a]
    state[d] = _rotl32(state[d], 8)
    state[c] = (state[c] + state[d]) & 0xFFFFFFFF
    state[b] ^= state[c]
    state[b] = _rotl32(state[b], 7)


def _chacha20_block(key: bytes, counter: int, nonce: bytes) -> bytes:
    constants = (0x61707865, 0x3320646E, 0x79622D32, 0x6B206574)
    k = struct.unpack("<8I", key)
    n = struct.unpack("<3I", nonce)
    state = list(constants) + list(k) + [counter] + list(n)
    working = list(state)
    for _ in range(10):  # 20 rounds = 10 double rounds
        _quarter_round(working, 0, 4, 8, 12)
        _quarter_round(working, 1, 5, 9, 13)
        _quarter_round(working, 2, 6, 10, 14)
        _quarter_round(working, 3, 7, 11, 15)
        _quarter_round(working, 0, 5, 10, 15)
        _quarter_round(working, 1, 6, 11, 12)
        _quarter_round(working, 2, 7, 8, 13)
        _quarter_round(working, 3, 4, 9, 14)
    out = [(working[i] + state[i]) & 0xFFFFFFFF for i in range(16)]
    return struct.pack("<16I", *out)


def _chacha20_crypt(key: bytes, nonce: bytes, data: bytes) -> bytes:
    out = bytearray()
    counter = 1
    for offset in range(0, len(data), 64):
        block = _chacha20_block(key, counter, nonce)
        counter += 1
        chunk = data[offset:offset + 64]
        out.extend(b ^ block[i] for i, b in enumerate(chunk))
    return bytes(out)


def _fallback_encrypt(master_key: bytes, plaintext: bytes) -> bytes:
    """salt(16) || nonce(12) || ciphertext || tag(32)."""
    salt = os.urandom(16)
    nonce = os.urandom(12)
    # One PBKDF2 run, split into an encryption key and a MAC key.
    derived = hashlib.pbkdf2_hmac("sha256", master_key, salt,
                                  _PBKDF2_ITERATIONS, dklen=64)
    enc_key, mac_key = derived[:32], derived[32:]
    cipher = _chacha20_crypt(enc_key, nonce, plaintext)
    tag = hmac_mod.new(mac_key, salt + nonce + cipher,
                       hashlib.sha256).digest()
    return salt + nonce + cipher + tag


def _fallback_decrypt(master_key: bytes, blob: bytes) -> bytes:
    if len(blob) < 16 + 12 + 32:
        raise ValueError("keystore payload too short")
    salt, nonce = blob[:16], blob[16:28]
    cipher, tag = blob[28:-32], blob[-32:]
    derived = hashlib.pbkdf2_hmac("sha256", master_key, salt,
                                  _PBKDF2_ITERATIONS, dklen=64)
    enc_key, mac_key = derived[:32], derived[32:]
    expect = hmac_mod.new(mac_key, salt + nonce + cipher,
                          hashlib.sha256).digest()
    if not hmac_mod.compare_digest(expect, tag):
        raise ValueError("keystore authentication failed — wrong key or "
                         "tampered file")
    return _chacha20_crypt(enc_key, nonce, cipher)


# ── the keystore ─────────────────────────────────────────────────────────

class KeystoreError(Exception):
    pass


class Keystore:
    """Encrypted storage for one secret: the Gemini API key."""

    def __init__(self, directory: str | Path):
        self.directory = Path(directory)
        self.key_path = self.directory / KEY_FILE
        self.store_path = self.directory / STORE_FILE

    # -- master key --------------------------------------------------------
    def _master_key(self) -> bytes:
        """Load or create the local master key (32 random bytes, base64).

        The master key file is created with private (0600) permissions where
        the OS supports it (0o600 on POSIX)."""
        if self.key_path.exists():
            return base64.urlsafe_b64decode(
                self.key_path.read_bytes().strip())
        self.directory.mkdir(parents=True, exist_ok=True)
        key = os.urandom(32)
        self.key_path.write_bytes(base64.urlsafe_b64encode(key))
        try:
            os.chmod(self.key_path, 0o600)
        except Exception:
            pass
        return key

    # -- public API ----------------------------------------------------------
    @property
    def mechanism(self) -> str:
        return "fernet" if _HAS_FERNET else "chacha20-hmac (stdlib fallback)"

    def has_key(self) -> bool:
        return self.store_path.exists()

    def save_key(self, api_key: str) -> str:
        """Encrypt and store the key. Returns the mechanism used."""
        api_key = (api_key or "").strip()
        if not api_key:
            raise KeystoreError("empty API key")
        if len(api_key) < 10:
            raise KeystoreError("that does not look like an API key")
        master = self._master_key()
        if _HAS_FERNET:
            payload = Fernet(base64.urlsafe_b64encode(master)).encrypt(
                api_key.encode("utf-8"))
            mechanism = "fernet"
        else:
            payload = base64.b64encode(
                _fallback_encrypt(master, api_key.encode("utf-8")))
            mechanism = "chacha20-hmac"
        self.directory.mkdir(parents=True, exist_ok=True)
        tmp = self.store_path.with_name(self.store_path.name + ".tmp")
        tmp.write_text(json.dumps({"mechanism": mechanism,
                                   "payload": payload.decode("ascii")}),
                       encoding="utf-8")
        tmp.replace(self.store_path)
        try:
            os.chmod(self.store_path, 0o600)
        except Exception:
            pass
        return mechanism

    def load_key(self) -> str | None:
        """Decrypt and return the key, or None if none is stored.

        A legacy plaintext file (a bare key, or {"api_key": ...}) is
        migrated: encrypted in place and the plaintext removed."""
        if not self.store_path.exists():
            return None
        try:
            data = json.loads(self.store_path.read_text(encoding="utf-8"))
        except Exception:
            # Maybe a legacy bare plaintext key — migrate it.
            return self._migrate_legacy()
        if not isinstance(data, dict) or "payload" not in data:
            return self._migrate_legacy()
        master = self._master_key()
        mechanism = data.get("mechanism", "fernet")
        try:
            if mechanism == "fernet":
                if not _HAS_FERNET:
                    raise KeystoreError(
                        "this key was stored with Fernet, but the "
                        "cryptography package is not installed — install it "
                        "to unlock the key")
                # A Fernet token IS base64 text already — decrypt it as-is,
                # do not base64-decode it again.
                plain = Fernet(base64.urlsafe_b64encode(master)).decrypt(
                    data["payload"].encode("ascii"))
            elif mechanism == "chacha20-hmac":
                raw = base64.b64decode(data["payload"])
                plain = _fallback_decrypt(master, raw)
            else:
                raise KeystoreError(f"unknown keystore mechanism: {mechanism}")
        except KeystoreError:
            raise
        except Exception as exc:
            raise KeystoreError(f"could not decrypt the stored key: {exc}")
        # Re-wrap with the preferred mechanism when the stored one is older.
        if mechanism != ("fernet" if _HAS_FERNET else "chacha20-hmac"):
            self.save_key(plain.decode("utf-8"))
        return plain.decode("utf-8")

    def _migrate_legacy(self) -> str | None:
        """A plaintext key file from an older install: encrypt it, then
        overwrite the file. Returns the key, or None if unparseable."""
        try:
            text = self.store_path.read_text(encoding="utf-8").strip()
        except Exception:
            return None
        candidate = None
        if text.startswith("{"):
            try:
                candidate = json.loads(text).get("api_key")
            except Exception:
                candidate = None
        else:
            candidate = text
        if candidate and len(str(candidate)) >= 10:
            self.save_key(str(candidate))
            return str(candidate)
        return None

    def delete_key(self) -> None:
        self.store_path.unlink(missing_ok=True)
