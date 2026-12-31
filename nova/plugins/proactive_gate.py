"""Proactive Gate — login rundown once a day + nudge policy
the user controls in plain words (Day 23, 2026-12-31).

Research basis (verified live 2026-12-31): Dec 2026 proactive
assistants (Gemini agent 14 Dec, ChatGPT Dots, Claude Duet,
Copilot Today) compile a morning briefing on their own, stay
quiet unless something demands attention, and let the user say
in plain language how often / how directly to speak up;
consequential actions still need explicit approval.

Nova already had the rundown (v0.26.0) but only when asked.
This gate adds the missing proactive half, own clean code:
  * Login rundown: dashboard khulne par din mein SIRF aik dafa
    Morning Rundown khud chat mein aati hai (date guard —
    dobara login par repeat nahi, agle din phir).
  * Nudge policy teen mode, plain words mein:
      quiet    — login par sirf urgent ho to dikhao, warna
                 khamosh; proactive nudge kabhi nahi.
      balanced — (default) login rundown roz aik dafa poori;
                 nudge sirf urgent par, 4 ghante cooldown.
      active   — login rundown poori; nudge urgent par,
                 1 ghanta cooldown.
  * Duplicate guard: wohi urgent signature cooldown ke andar
    dobara nudge nahi banti — spam nahi.
  * 'login rundown off/on', 'nudge mode quiet/balanced/active',
    'proactive gate status' — sab persisted local JSON mein.

Honest layer: sirf maujooda local records (Morning Rundown ke
zariye); koi naya data collect nahi, cloud claim nahi. Gate
khud kuch send/delete/pay nahi karti aur pending approval
consume nahi karti — faisla hamesha user ka hai.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path

PLUGIN = {
    "name": "proactive_gate",
    "description": (
        "Nova Proactive Gate: login rundown once per day on "
        "dashboard open + user-controlled nudge policy "
        "(quiet/balanced/active) with cooldown and duplicate "
        "guard. Actions: status | login_check | nudge_check | "
        "set_mode | login_on | login_off."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": ("status | login_check | "
                                "nudge_check | set_mode | "
                                "login_on | login_off"),
                "enum": ["status", "login_check", "nudge_check",
                         "set_mode", "login_on", "login_off"],
            },
            "text": {"type": "STRING",
                     "description": "mode name for set_mode"},
        },
        "required": ["action"],
    },
    "tier": "core",
    "brief": "Login rundown roz aik dafa + nudge policy "
             "quiet/balanced/active user ke control mein.",
}

MODES = ("quiet", "balanced", "active")
_COOLDOWN_HOURS = {"quiet": None, "balanced": 4, "active": 1}
_DEFAULTS = {"mode": "balanced", "login_enabled": True,
             "last_login_date": "", "last_nudge_at": "",
             "last_nudge_sig": "", "history": []}


def _paths(session_memory):
    paths = (session_memory or {}).get("paths")
    if paths is None:
        from ..paths import NovaPaths
        paths = NovaPaths()
    return paths


def _state_file(session_memory) -> Path:
    return _paths(session_memory).memory_dir / "proactive_gate.json"


def load_state(session_memory=None) -> dict:
    state = dict(_DEFAULTS)
    try:
        raw = json.loads(_state_file(session_memory)
                         .read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            state.update({k: raw[k] for k in _DEFAULTS
                          if k in raw})
    except Exception:
        pass
    if state.get("mode") not in MODES:
        state["mode"] = "balanced"
    return state


def _save(session_memory, state: dict) -> None:
    path = _state_file(session_memory)
    path.parent.mkdir(parents=True, exist_ok=True)
    state["history"] = (state.get("history") or [])[-50:]
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1),
                   encoding="utf-8")
    tmp.replace(path)


def _log(state: dict, now: datetime, event: str) -> None:
    state.setdefault("history", []).append(
        {"at": now.isoformat(timespec="seconds"), "event": event})


def login_check(session_memory=None,
                now: datetime | None = None) -> str:
    """Dashboard open par: aaj ki rundown dikhani hai to text,
    warna khaali string (caller kuch nahi dikhata)."""
    from . import morning_rundown as mr
    now = now or datetime.now()
    state = load_state(session_memory)
    if not state["login_enabled"]:
        return ""
    today = now.strftime("%Y-%m-%d")
    if state["last_login_date"] == today:
        return ""
    data = mr.collect(session_memory, now)
    if state["mode"] == "quiet" and not data["urgent"]:
        # Quiet mode: urgent na ho to khamosh — date mark NAHI
        # karte, taake din mein urgent aaye to login par dikhe.
        return ""
    text = mr.rundown_text(session_memory, now)
    state["last_login_date"] = today
    _log(state, now, f"login rundown shown ({state['mode']}, "
                     f"urgent={data['urgent']})")
    _save(session_memory, state)
    return ("🔔 Nova Proactive Gate — aaj ki login rundown "
            f"(mode: {state['mode']}, din mein aik dafa; "
            "'login rundown off' se band):\n" + text)


def nudge_check(session_memory=None,
                now: datetime | None = None) -> str:
    """Proactive nudge policy ke andar: mode + cooldown +
    duplicate signature teeno pass hon tab hi nudge."""
    from . import morning_rundown as mr
    now = now or datetime.now()
    state = load_state(session_memory)
    cooldown = _COOLDOWN_HOURS[state["mode"]]
    if cooldown is None:
        return ""
    nudge = mr.nudge_text(session_memory, now)
    if not nudge:
        return ""
    if nudge == state["last_nudge_sig"] and state["last_nudge_at"]:
        try:
            last = datetime.fromisoformat(state["last_nudge_at"])
        except ValueError:
            last = None
        if last and now - last < timedelta(hours=cooldown):
            return ""
    state["last_nudge_at"] = now.isoformat(timespec="seconds")
    state["last_nudge_sig"] = nudge
    _log(state, now, f"nudge sent ({state['mode']})")
    _save(session_memory, state)
    return nudge


def set_mode(session_memory, mode: str) -> str:
    mode = (mode or "").strip().lower()
    aliases = {"khamosh": "quiet", "silent": "quiet",
               "normal": "balanced", "darmiyana": "balanced",
               "zyada": "active", "tez": "active"}
    mode = aliases.get(mode, mode)
    if mode not in MODES:
        return ("Nudge mode samajh nahi aaya — 'nudge mode "
                "quiet', 'nudge mode balanced' ya 'nudge mode "
                "active' bolein. Kuch change nahi hua.")
    state = load_state(session_memory)
    state["mode"] = mode
    _log(state, datetime.now(), f"mode -> {mode}")
    _save(session_memory, state)
    detail = {
        "quiet": "login par sirf urgent dikhega, proactive "
                 "nudge kabhi nahi",
        "balanced": "login rundown roz aik dafa poori, nudge "
                    "sirf urgent par 4 ghante cooldown ke saath",
        "active": "login rundown poori, nudge urgent par "
                   "1 ghanta cooldown ke saath",
    }[mode]
    return f"✅ Nudge mode '{mode}' set — {detail}."


def set_login(session_memory, enabled: bool) -> str:
    state = load_state(session_memory)
    state["login_enabled"] = bool(enabled)
    _log(state, datetime.now(),
         f"login rundown {'on' if enabled else 'off'}")
    _save(session_memory, state)
    if enabled:
        return ("✅ Login rundown ON — dashboard khulne par "
                "din mein aik dafa khud aayegi.")
    return ("✅ Login rundown OFF — ab rundown sirf "
            "'morning rundown' bolne par aayegi.")


def status_text(session_memory=None) -> str:
    state = load_state(session_memory)
    cooldown = _COOLDOWN_HOURS[state["mode"]]
    return (
        "🔔 Nova Proactive Gate status:\n"
        f"  • Nudge mode: {state['mode']}"
        + (f" (cooldown {cooldown}h)" if cooldown else
           " (proactive nudge band)") + "\n"
        f"  • Login rundown: "
        f"{'ON' if state['login_enabled'] else 'OFF'}"
        f" — aakhri dafa: {state['last_login_date'] or 'kabhi nahi'}\n"
        f"  • Aakhri nudge: {state['last_nudge_at'] or 'kabhi nahi'}\n"
        "Badalna ho to: 'nudge mode quiet/balanced/active', "
        "'login rundown on/off'.")


def run(parameters: dict, player=None, session_memory=None) -> str:
    params = parameters or {}
    action = str(params.get("action") or "status").strip().lower()
    try:
        if action == "login_check":
            return login_check(session_memory) or (
                "🟢 Login rundown: aaj ki ho chuki hai ya "
                "policy ke mutabiq khamosh — kuch naya nahi.")
        if action == "nudge_check":
            return nudge_check(session_memory) or (
                "🟢 Nudge check: policy ke andar koi nudge "
                "nahi — Nova khamosh rahegi.")
        if action == "set_mode":
            return set_mode(session_memory,
                            str(params.get("text") or ""))
        if action == "login_on":
            return set_login(session_memory, True)
        if action == "login_off":
            return set_login(session_memory, False)
        return status_text(session_memory)
    except Exception as exc:  # plugin kabhi raise nahi karta
        return f"Proactive gate nahi chal saki: {exc}"
