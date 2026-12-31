"""Voice Guard — voice auto-on, never auto-stop (2026-12-21).

Muhammad's order: after login voice starts by itself and keeps
listening. It must NEVER switch itself off. Only the user stops it:
the Stop voice button, or saying "Stop Nova". "Hey Nova" turns it
back on. If the live session drops by itself (network, server
close, error), Nova reconnects automatically with fast backoff
instead of sitting silent with a "Start voice" button.

This module is pure logic (no Qt, no audio) so it is unit-testable.
The GUI window owns timers/threads and asks the guard what to do.
"""
from __future__ import annotations

import re

# Fast reconnect ladder (ms), then steady retry. Never gives up
# while the user wants voice on — but never busy-loops either.
RECONNECT_LADDER_MS = (800, 1600, 3000, 5000, 8000)

_STOP_RE = re.compile(
    r"^\s*(?:stop|band|rok|chup)\s+nova\b|^\s*nova\s+(?:stop|band|"
    r"ruk\s*jao|chup\s*karo)\b",
    re.IGNORECASE,
)
_HEY_RE = re.compile(
    r"^\s*(?:hey|hi|hello|okay|ok)\s+nova\b|^\s*nova\s+"
    r"(?:suno|sunno|suniye|start|on|chalao)\b",
    re.IGNORECASE,
)


def is_stop_phrase(text: str) -> bool:
    """'Stop Nova' / 'Nova band karo' at the start of an utterance."""
    return bool(_STOP_RE.match((text or "").strip()))


def is_hey_phrase(text: str) -> bool:
    """'Hey Nova' / 'Nova suno' at the start of an utterance."""
    return bool(_HEY_RE.match((text or "").strip()))


class VoiceGuard:
    """Desired-state machine for always-on voice.

    desired_on starts True (auto-on at login). Only explicit user
    action flips it. Unexpected session end -> reconnect delay.
    """

    def __init__(self) -> None:
        self.desired_on = True
        self._attempt = 0

    # -- user intent -------------------------------------------------
    def user_started(self) -> None:
        self.desired_on = True
        self._attempt = 0

    def user_stopped(self) -> None:
        """Button press or 'Stop Nova' — the ONLY way voice stays off."""
        self.desired_on = False
        self._attempt = 0

    def heard(self, text: str) -> str:
        """Classify a user transcript: 'stop' | 'hey' | ''."""
        if is_stop_phrase(text):
            self.user_stopped()
            return "stop"
        if is_hey_phrase(text):
            self.user_started()
            return "hey"
        return ""

    # -- session lifecycle -------------------------------------------
    def session_started_ok(self) -> None:
        self._attempt = 0

    def session_ended_unexpectedly(self) -> int | None:
        """Return reconnect delay ms, or None if user wants it off."""
        if not self.desired_on:
            return None
        idx = min(self._attempt, len(RECONNECT_LADDER_MS) - 1)
        self._attempt += 1
        return RECONNECT_LADDER_MS[idx]

    @property
    def reconnect_attempts(self) -> int:
        return self._attempt
