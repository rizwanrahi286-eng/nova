"""Nova — non-secret settings.

config.json holds ONLY non-secret settings: language preference, voice,
wake word, appearance, daily brief times, first-run flags. API keys and
passwords NEVER live here — they belong to nova.keystore.

Atomic writes (temp file + os.replace), corrupt file quarantined, never
deleted. Stdlib only.
"""

from __future__ import annotations

import json
import time
from datetime import datetime
from pathlib import Path

DEFAULTS: dict = {
    "version": 1,
    "profile": {
        "first_name": "",
        "last_name": "",
        "country": "",
        "about": "",
        "language": "auto",          # auto | en | roman_urdu | sindhi
        "personality": "ceo",  # butler | dost | ceo | assistant | mentor
                               # default CEO (Muhammad verdict 2026-12-30)
        "assistant_name": "Nova",    # Persona Hub naam (Day 21)
        "timezone": "",              # auto-detected at first run
    },
    "voice": {
        "enabled": True,
        "voice": "auto",             # auto | piper_fasih | kokoro_heart
        "gender": "female",          # female (default, 2026-12-07 — Nova
                                     # sounds like Stonic's woman) | male
        "live_voice": "Aoede",       # Gemini Live voice (female)
        "speed": 1.0,
        "voice_replies": True,
        "reply_mode": "always",      # always | voice_only | off (Day 21)
        "hands_free": True,          # DEFAULT (2026-12-08 order):
                                     # always listening, no button
                                     # needed. False: push-to-talk
        "auto_start": True,          # voice auto-starts + Nova
                                     # greets by name as soon as the
                                     # dashboard opens after log-in
        "ptt_key": "`",              # push-to-talk key (window-focused
                                     # toggle; not a global hotkey)
    },
    "wake_word": {
        "enabled": False,            # "Hey Nova" needs a trained model — not built yet
        "phrase": "hey nova",
    },
    "awareness": {
        "enabled": True,             # top-bar Awareness toggle:
                                     # real context watch (local);
                                     # OFF = privacy, context cleared
        "check_seconds": 30,         # active-window title watch tick
    },
    "camera": {
        "enabled": False,            # camera is OFF by default; Nova
                                     # does not use the camera unless
                                     # the user turns this on
    },
    "appearance": {
        "theme": "dark",
        "animations": True,
    },
    "privacy": {
        "memory_on_device": True,
        "save_voice_recordings": False,
        "analytics": False,
        "crash_reports": False,
    },
    "data": {
        "auto_backup": True,
        "backup_frequency": "daily",
        "clear_cache_on_exit": False,
    },
    "notifications": {
        "daily_brief": True,
        "task_reminders": True,
        "headline_alerts": False,
    },
    "updates": {
        "auto_check": True,       # sirf fresh open par GitHub
                                  # release check; prompt kaam
                                  # shuru hone se pehle, running
                                  # session mein kabhi nahi;
                                  # download/apply sirf user ke
                                  # Update dabane se, data preserve
        "skipped_version": "",    # Skip kiya hua version — ye
                                  # dobara nahi dikhta; is se naya
                                  # version aaye to tab prompt aata hai
    },
    "startup": {
        "launch_on_boot": False,
        "daily_brief_time": "08:00",
        "evening_summary_time": "19:00",
    },
    "first_run": {
        "greeting_shown": False,
        "setup_done": False,
    },
    "supabase": {
        "enabled": False,            # P2: true only when a project exists
        "url": "",
        "anon_key": "",              # anon (public) key only — never a service key
    },
    "smtp": {
        # Optional email server for password-reset codes. When this is
        # empty/disabled, Nova CANNOT send a reset email at all — the
        # reset screen says so plainly and points at Settings (see
        # nova/auth.py). The SMTP password itself is NEVER stored
        # here — it lives encrypted in keystore/smtp/.
        "enabled": False,
        "server": "",
        "port": 587,
        "username": "",
    },
}


def _deep_merge(base: dict, override: dict) -> dict:
    out = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = value
    return out


class Config:
    """Settings store: load with defaults merged in, save atomically."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self._data: dict = {}

    def load(self) -> dict:
        if not self.path.exists():
            self._data = json.loads(json.dumps(DEFAULTS))
            return self._data
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                raise ValueError("config is not a JSON object")
            self._data = _deep_merge(
                json.loads(json.dumps(DEFAULTS)), raw)
        except Exception as exc:
            print(f"[Config] Load error: {exc}")
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            try:
                self.path.replace(
                    self.path.with_name(f"{self.path.name}.broken-{stamp}"))
                print(f"[Config] Corrupt config kept as "
                      f"{self.path.name}.broken-{stamp} — starting fresh.")
            except Exception:
                pass
            self._data = json.loads(json.dumps(DEFAULTS))
        return self._data

    def save(self, data: dict | None = None) -> None:
        if data is not None:
            self._data = data
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(self.path.name + ".tmp")
        tmp.write_text(json.dumps(self._data, indent=2, ensure_ascii=False),
                       encoding="utf-8")
        for attempt in range(20):
            try:
                tmp.replace(self.path)
                return
            except PermissionError:
                if attempt == 19:
                    raise
                time.sleep(0.05)

    def get(self, *keys, default=None):
        data = self._data or self.load()
        for key in keys:
            if not isinstance(data, dict):
                return default
            data = data.get(key)
            if data is None:
                return default
        return data

    def set(self, *keys, value) -> None:
        data = self._data or self.load()
        node = data
        for key in keys[:-1]:
            node = node.setdefault(key, {})
        node[keys[-1]] = value
        self.save(data)
