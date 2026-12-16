"""Wake Word + Quiet Mode — "Hey Nova" (Day 4, 2026-12-15).

Research basis (Dec 2026, verified live 2026-12-15): Google's new
Gemini agent (14 Dec) stays quiet unless something is worth the
nudge, with a morning rundown and approval for important actions;
Home Assistant 2026.12 shipped a two-step wake word — a small model
wakes, a bigger one double-checks, so false wake-ups die and the
command can follow the wake word in one sentence, no beep-wait.

Nova's version is honest about its layer: Nova already listens
always (Step 1.1 Auto Voice, Muhammad's order). This plugin adds
the missing control on the transcript stream:

  * Wake phrases at the START of an utterance only — "Hey Nova",
    "Hi Nova", "Okay Nova", "Nova suno", "Nova, ..." — so the word
    "nova" mid-sentence never triggers (false-positive guard).
  * One-breath commands: "Hey Nova, aaj focus kya hai" strips the
    phrase and runs the rest immediately. Bare "Hey Nova" answers
    "Ji, sun raha hoon" + today's focus (Context Engine check-in).
  * Quiet Mode (OFF by default, so always-listening is untouched):
    "quiet mode on" / "sirf hey nova par jawab do" — voice
    transcripts without a wake phrase are ignored silently (no
    chat bubble, no spoken reply); typed chat always works, and
    "quiet mode off" / "chup mode band karo" restores normal.
  * Every wake is counted + timestamped locally
    (memory/wake_word.json); "wake word status" reports honestly.

No fake claim: this is phrase detection on the speech transcript,
not a DSP hotword model — the mic/voice session behaviour is
unchanged until Quiet Mode is switched on by the user.
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

PLUGIN = {
    "name": "wake_word",
    "description": (
        "Nova's wake word + quiet mode: 'Hey Nova' / 'Nova suno' at "
        "the start of a sentence wakes Nova and runs the rest of "
        "the command in one breath; mid-sentence 'nova' never "
        "triggers. Quiet mode (off by default) makes voice reply "
        "only after a wake phrase. Actions: status | quiet_on | "
        "quiet_off | test."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": "status | quiet_on | quiet_off | test",
                "enum": ["status", "quiet_on", "quiet_off", "test"],
            },
            "text": {"type": "STRING",
                     "description": "Utterance to test (test only)"},
        },
        "required": ["action"],
    },
    "tier": "core",
    "brief": "Wake word 'Hey Nova' + quiet mode: reply only when called.",
}

# Wake phrase anchored at the start (after optional greeting filler).
# Group 1 = the rest of the command (may be empty).
_WAKE_RE = re.compile(
    r"^\s*(?:hey|hi|hello|okay|ok|assalam[-\s]?o[-\s]?alaikum)?\s*"
    r"nova\b[\s,!.:\-]*(?:suno|sunno|suniye)?[\s,!.:\-]*(.*)$",
    re.IGNORECASE | re.DOTALL,
)
# "Nova suno ..." with no hey: also a wake (covered above), but a bare
# sentence merely STARTING with the word nova as a subject ("Nova ek
# acha assistant hai") must not trigger: require hey/hi/okay, or
# "suno", or punctuation right after nova, or nothing after nova.
_STRONG_RE = re.compile(
    r"^\s*(?:(?:hey|hi|hello|okay|ok)\s+nova\b"
    r"|nova\s+(?:suno|sunno|suniye)\b"
    r"|nova\s*[,!:.\-]"
    r"|nova\s*$)",
    re.IGNORECASE,
)


def detect(text: str) -> tuple[bool, str]:
    """(is_wake, command_rest). Only start-anchored strong phrases."""
    text = (text or "").strip()
    if not text or not _STRONG_RE.match(text):
        return False, ""
    match = _WAKE_RE.match(text)
    if not match:
        return False, ""
    return True, (match.group(1) or "").strip(" ,.!:-")


def _paths(session_memory):
    paths = (session_memory or {}).get("paths")
    if paths is None:
        from ..paths import NovaPaths
        paths = NovaPaths()
    return paths


def _state_file(session_memory) -> Path:
    return _paths(session_memory).memory_dir / "wake_word.json"


def _load(session_memory) -> dict:
    try:
        data = json.loads(_state_file(session_memory)
                          .read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return data
    except Exception:
        pass
    return {"quiet_mode": False, "wake_count": 0, "last_wake": ""}


def _save(session_memory, state: dict) -> None:
    path = _state_file(session_memory)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, indent=2), encoding="utf-8")


def quiet_mode(session_memory=None) -> bool:
    return bool(_load(session_memory).get("quiet_mode"))


def set_quiet(session_memory, on: bool) -> str:
    state = _load(session_memory)
    state["quiet_mode"] = bool(on)
    _save(session_memory, state)
    if on:
        return ("Quiet Mode ON — ab main voice par sirf tab jawab "
                "doon ga jab aap 'Hey Nova' ya 'Nova suno' keh kar "
                "bulayein ge. Likha hua chat hamesha chalega. Band "
                "karne ke liye bolein: 'quiet mode off'.")
    return ("Quiet Mode OFF — main pehle ki tarah hamesha sun kar "
            "jawab doon ga. 'Hey Nova' phir bhi chalega.")


def note_wake(session_memory, now: datetime | None = None) -> dict:
    """Count + timestamp a wake; returns the updated state."""
    now = now or datetime.now()
    state = _load(session_memory)
    state["wake_count"] = int(state.get("wake_count") or 0) + 1
    state["last_wake"] = now.strftime("%Y-%m-%d %H:%M")
    _save(session_memory, state)
    return state


def status_text(session_memory=None) -> str:
    state = _load(session_memory)
    quiet = "ON (sirf 'Hey Nova' par voice jawab)" \
        if state.get("quiet_mode") else \
        "OFF (hamesha sun kar jawab — default)"
    last = state.get("last_wake") or "abhi tak nahi"
    return (f"Nova Wake Word: 'Hey Nova' / 'Nova suno' sentence ke "
            f"shuru mein bolein — beech mein 'nova' aaye to galti se "
            f"trigger nahi hota. Quiet Mode: {quiet}. "
            f"Ab tak {int(state.get('wake_count') or 0)} dafa bulaya "
            f"gaya, aakhri dafa: {last}.")


def run(parameters: dict, player=None, session_memory=None) -> str:
    action = (parameters or {}).get("action", "status")
    if action == "quiet_on":
        return set_quiet(session_memory, True)
    if action == "quiet_off":
        return set_quiet(session_memory, False)
    if action == "test":
        text = (parameters or {}).get("text", "")
        is_wake, rest = detect(text)
        if is_wake:
            return (f"Wake phrase mila — command: "
                    f"{rest or '(koi nahi, sirf bulaya)'}")
        return "Wake phrase nahi mila — ye aam baat hai, trigger nahi."
    return status_text(session_memory)
