"""Nova — data paths.

Where Nova keeps its data, per OS, per user. Nothing is written outside
the user's own data directory, and nothing secret ever goes in a file
that is not the encrypted keystore (see nova.keystore).

    Windows:  %APPDATA%\\Nova\\
    macOS:    ~/Library/Application Support/Nova/
    Linux:    ~/.local/share/nova/   (XDG_DATA_HOME respected)

Layout under the base dir:
    config.json          non-secret settings
    keystore/            encrypted API key + key file
    memory/long_term.json   facts (nova.core.memory)
    memory/tasks.json       task memory
    memory/daily_state.json + daily_runs.jsonl   daily engine
    memory/nova.db          per-user SQLite store (profiles, user_memory,
                            daily_runs) — local mirror of Supabase schema
    memory/backups/         rotated backups
    logs/                   run logs

A custom base can be passed (tests / portable installs) — every module
takes a base dir, and NovaPaths is the one place that decides the default.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path


def default_base() -> Path:
    if sys.platform.startswith("win"):
        appdata = os.environ.get("APPDATA")
        if appdata:
            return Path(appdata) / "Nova"
        return Path.home() / "AppData" / "Roaming" / "Nova"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "Nova"
    xdg = os.environ.get("XDG_DATA_HOME")
    if xdg:
        return Path(xdg) / "nova"
    return Path.home() / ".local" / "share" / "nova"


class NovaPaths:
    """All of Nova's file locations, derived from one base directory."""

    def __init__(self, base: str | Path | None = None):
        self.base = Path(base) if base is not None else default_base()
        self.config_file = self.base / "config.json"
        self.keystore_dir = self.base / "keystore"
        self.memory_dir = self.base / "memory"
        self.long_term_file = self.memory_dir / "long_term.json"
        self.tasks_file = self.memory_dir / "tasks.json"
        self.daily_state_file = self.memory_dir / "daily_state.json"
        self.daily_log_file = self.memory_dir / "daily_runs.jsonl"
        self.db_file = self.memory_dir / "nova.db"
        self.log_dir = self.base / "logs"
        self.assets_dir = Path(__file__).resolve().parent.parent / "assets"

    def ensure(self) -> None:
        """Create the directories Nova writes to (never the keystore key —
        that is created by the keystore itself, on first save)."""
        for d in (self.base, self.memory_dir, self.log_dir):
            d.mkdir(parents=True, exist_ok=True)

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"NovaPaths({self.base})"
