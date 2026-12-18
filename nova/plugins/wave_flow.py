"""Wave Flow plugin — dashboard ambient animation control (Day 7).

'wave flow off' / 'lehren band karo' freezes the dashboard waves
to one calm static frame (reduced motion); 'wave flow on' resumes;
'wave flow status' reports. The setting persists locally
(memory/wave_flow.json) and the GUI reads it at boot + live via
the agent callback. Default ON, slow navy/cyan, behind the panels.
"""

from __future__ import annotations

import json
from pathlib import Path

PLUGIN = {
    "name": "wave_flow",
    "description": (
        "Nova Wave Flow: slow navy/cyan fluid waves behind the "
        "dashboard, reacting to idle/listening/thinking/speaking. "
        "Actions: status | on | off (off = static frame, reduced "
        "motion). Commands: 'wave flow on/off/status', "
        "'lehren band karo'."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": "status | on | off",
                "enum": ["status", "on", "off"],
            },
        },
        "required": ["action"],
    },
    "tier": "core",
    "brief": "Wave Flow background: state-reactive navy/cyan lehren.",
}


def _state_file(session_memory) -> Path:
    paths = (session_memory or {}).get("paths")
    if paths is None:
        from ..paths import NovaPaths
        paths = NovaPaths()
    return paths.memory_dir / "wave_flow.json"


def motion_on(session_memory=None) -> bool:
    try:
        data = json.loads(_state_file(session_memory)
                          .read_text(encoding="utf-8"))
        return bool(data.get("motion", True))
    except Exception:
        return True


def set_motion(session_memory, on: bool) -> str:
    path = _state_file(session_memory)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"motion": bool(on)}, indent=2),
                    encoding="utf-8")
    agent = (session_memory or {}).get("agent")
    callback = getattr(agent, "on_wave_flow_changed", None)
    if callable(callback):
        try:
            callback(bool(on))
        except Exception:
            pass
    if on:
        return ("Wave Flow ON — dashboard ke peeche navy/cyan lehren "
                "chal rahi hain, Nova ki halat (sunna/sochna/bolna) "
                "ke saath tez-dheemi hoti hain.")
    return ("Wave Flow OFF — lehren ruk gayi hain, background ab "
            "ek saakin frame hai. Dobara chalane ke liye bolein: "
            "'wave flow on'.")


def status_text(session_memory=None) -> str:
    state = "ON (chal rahi hain)" if motion_on(session_memory) \
        else "OFF (saakin frame)"
    return (f"Nova Wave Flow: {state}. Dashboard ke peeche halki "
            "navy/cyan lehren hain — idle mein dheemi, sunte waqt "
            "zinda, sochte waqt ghoomti, bolte waqt sab se tez. "
            "Panels upar hain, text bilkul saaf rehta hai.")


def run(parameters: dict, player=None, session_memory=None) -> str:
    action = (parameters or {}).get("action", "status")
    if action == "on":
        return set_motion(session_memory, True)
    if action == "off":
        return set_motion(session_memory, False)
    return status_text(session_memory)
