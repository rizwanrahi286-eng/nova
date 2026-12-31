"""Front Activation + Background Presence (Day 18, 2026-12-29).

Muhammad's 2026-12-27 order: Nova should activate and come to the
front of the screen when he says "Nova" while doing anything on the
laptop, without opening folders or manually running a file.

Research basis (verified live 2026-12-29): current desktop
assistants keep a background/tray presence — closing the window
keeps the assistant in the notification area, and saying its name
brings it forward (ankitjha67/JARVIS, Dec 2026); on-device wake
detection is the privacy bar — audio is only watched locally for
the trigger phrase (openWakeWord / Hermes wake-word docs, Dec
2026).

Nova's honest version, own clean code:
  * Background Presence ON by default: closing the dashboard (X)
    hides Nova to the system tray instead of quitting — voice
    session keeps running, so "Hey Nova" still works from any app.
    Tray menu: "Open Nova" / "Quit Nova" (real quit stays one
    click away, never trapped).
  * Front Activation: a final voice transcript starting with a
    strong wake phrase ("Hey Nova", "Nova suno", bare "Nova",
    "Nova samne aao") brings the dashboard to the front
    (showNormal + raise + activate) and the rest of the command
    runs in the same breath through the existing wake routing.
    Mid-sentence "nova" never triggers. A 3-second cooldown stops
    repeated transcripts from yanking focus again and again.
  * Every activation is counted + timestamped locally
    (memory/front_activation.json); "front activation status"
    reports honestly, including the limits.

No fake claim: this is phrase detection on the live voice
transcript, not a DSP hotword model. Nova must be running (tray
counts) with the voice session on and mic allowed. Fully quit,
mic off, or laptop off = Nova cannot hear. Windows may sometimes
limit foreground stealing to a taskbar flash — that is an OS rule,
not something Nova can promise away.
"""

from __future__ import annotations

import json
import re
import time
from datetime import datetime
from pathlib import Path

PLUGIN = {
    "name": "front_activation",
    "description": (
        "Nova Front Activation + Background Presence: closing the "
        "dashboard hides Nova to the system tray (voice keeps "
        "running) and saying 'Hey Nova' / 'Nova suno' / 'Nova "
        "samne aao' brings Nova to the front of the screen from "
        "any app; mid-sentence 'nova' never triggers, 3s "
        "cooldown. Actions: status | on | off | tray_on | "
        "tray_off | test."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": "status | on | off | tray_on | "
                               "tray_off | test",
                "enum": ["status", "on", "off", "tray_on",
                         "tray_off", "test"],
            },
            "text": {"type": "STRING",
                     "description": "Utterance to test (test only)"},
        },
        "required": ["action"],
    },
    "tier": "core",
    "brief": "Say 'Hey Nova' anywhere — Nova comes to the front; "
             "close = tray, not quit.",
}

COOLDOWN_SECONDS = 3.0

# Explicit "come to front" calls, start-anchored.
_FRONT_RE = re.compile(
    r"^\s*(?:hey\s+|hi\s+|okay\s+|ok\s+)?nova\b[\s,!.:-]*"
    r"(?:samne\s+(?:aao|ao|aa\s*jao)|front\s+(?:par\s+)?"
    r"(?:aao|ao|lao)|screen\s+par\s+(?:aao|ao)|khul\s*jao|"
    r"come\s+(?:here|to\s+front)|show\s+yourself)\b[\s,!.:-]*(.*)$",
    re.IGNORECASE | re.DOTALL,
)


def detect_front_call(text: str) -> tuple[bool, str]:
    """(is_call, command_rest). Strong wake phrases + explicit
    front calls only; mid-sentence 'nova' never triggers."""
    text = (text or "").strip()
    if not text:
        return False, ""
    match = _FRONT_RE.match(text)
    if match:
        return True, (match.group(1) or "").strip(" ,.!:-")
    from . import wake_word as _ww
    return _ww.detect(text)


def _paths(session_memory):
    paths = (session_memory or {}).get("paths")
    if paths is None:
        from ..paths import NovaPaths
        paths = NovaPaths()
    return paths


def _state_file(session_memory) -> Path:
    return _paths(session_memory).memory_dir / "front_activation.json"


_DEFAULTS = {"enabled": True, "tray_on_close": True,
             "activations": 0, "last_activation": "",
             "last_source": ""}


def _load(session_memory) -> dict:
    state = dict(_DEFAULTS)
    try:
        data = json.loads(_state_file(session_memory)
                          .read_text(encoding="utf-8"))
        if isinstance(data, dict):
            state.update({k: data[k] for k in _DEFAULTS if k in data})
    except Exception:
        pass
    return state


def _save(session_memory, state: dict) -> None:
    path = _state_file(session_memory)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, indent=2), encoding="utf-8")


def enabled(session_memory=None) -> bool:
    return bool(_load(session_memory).get("enabled", True))


def tray_on_close(session_memory=None) -> bool:
    state = _load(session_memory)
    return bool(state.get("enabled", True)
                and state.get("tray_on_close", True))


def should_activate(text: str, session_memory=None,
                    last_at: float = 0.0,
                    now: float | None = None) -> tuple[bool, str]:
    """Decision for one final voice transcript: enabled + strong
    call + cooldown passed. Returns (activate, command_rest)."""
    if not enabled(session_memory):
        return False, ""
    is_call, rest = detect_front_call(text)
    if not is_call:
        return False, ""
    now = time.time() if now is None else now
    if last_at and (now - last_at) < COOLDOWN_SECONDS:
        return False, ""
    return True, rest


def note_activation(session_memory, source: str = "voice",
                    now: datetime | None = None) -> dict:
    now = now or datetime.now()
    state = _load(session_memory)
    state["activations"] = int(state.get("activations") or 0) + 1
    state["last_activation"] = now.strftime("%Y-%m-%d %H:%M")
    state["last_source"] = source
    _save(session_memory, state)
    return state


def set_enabled(session_memory, on: bool) -> str:
    state = _load(session_memory)
    state["enabled"] = bool(on)
    _save(session_memory, state)
    if on:
        return ("Front Activation ON — dashboard band (X) karne par "
                "Nova system tray mein background mein rahegi, voice "
                "chalti rahegi. Kisi bhi app mein 'Hey Nova' ya "
                "'Nova samne aao' bolein, Nova screen ke samne aa "
                "jayegi. Sachi limit: Nova poori quit ho, mic band "
                "ho ya laptop band ho to sunai nahi dega.")
    return ("Front Activation OFF — 'Hey Nova' par window samne "
            "nahi aayegi aur X dabane par Nova aam tareeqe se band "
            "hogi. Dobara on karne ke liye bolein: 'front "
            "activation on'.")


def set_tray(session_memory, on: bool) -> str:
    state = _load(session_memory)
    state["tray_on_close"] = bool(on)
    _save(session_memory, state)
    if on:
        return ("Background Presence ON — X dabane par Nova tray "
                "mein chali jayegi, quit nahi hogi. Asal quit tray "
                "icon par right-click -> 'Quit Nova'.")
    return ("Background Presence OFF — X dabane par Nova poori "
            "band ho jayegi, phir 'Hey Nova' sunai nahi dega jab "
            "tak Nova dobara na khulein.")


def status_text(session_memory=None) -> str:
    state = _load(session_memory)
    on = "ON" if state.get("enabled", True) else "OFF"
    tray = "ON (X = tray, quit nahi)" if tray_on_close(
        session_memory) else "OFF (X = poori band)"
    last = state.get("last_activation") or "abhi tak nahi"
    return (
        f"Nova Front Activation: {on}. Background Presence: {tray}. "
        f"Kisi bhi app mein 'Hey Nova', 'Nova suno' ya 'Nova samne "
        f"aao' bolein — Nova samne aa jayegi aur baaki command "
        f"usi saans mein chalegi; sentence ke beech mein 'nova' "
        f"aaye to trigger nahi hota, aur 3 second cooldown hai "
        f"taake focus baar baar na khiche. Ab tak "
        f"{int(state.get('activations') or 0)} dafa samne aayi, "
        f"aakhri dafa: {last}. Sachi limit: ye live voice "
        f"transcript par phrase detection hai, alag hotword model "
        f"abhi nahi — Nova chal rahi ho (tray bhi chalega), voice "
        f"on ho aur mic allowed ho tabhi sunegi; Windows kabhi "
        f"samne lane ki bajaye taskbar flash tak mehdood kar "
        f"sakta hai.")


def run(parameters: dict, player=None, session_memory=None) -> str:
    action = (parameters or {}).get("action", "status")
    if action == "on":
        return set_enabled(session_memory, True)
    if action == "off":
        return set_enabled(session_memory, False)
    if action == "tray_on":
        return set_tray(session_memory, True)
    if action == "tray_off":
        return set_tray(session_memory, False)
    if action == "test":
        text = (parameters or {}).get("text", "")
        is_call, rest = detect_front_call(text)
        if is_call:
            return ("Front call mila — Nova samne aayegi, command: "
                    f"{rest or '(koi nahi, sirf bulaya)'}")
        return ("Front call nahi mila — ye aam baat hai, window "
                "samne nahi aayegi.")
    return status_text(session_memory)
