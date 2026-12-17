"""Safety Guard — approval modal, Esc x2 stop, audit timeline
(Day 5, 2026-12-16; Muhammad's OpenSkydive order, 2026-12-15 night).

Research basis (verified live 2026-12-16): OpenSkydive
(wr-web/openskydive, Apache-2.0) is an open computer-use agent whose
safety story is enforced in code, not in a prompt: a deterministic
tier-1 classifier + optional tier-2 monitor sit between the planner
and the executor, sensitive clicks (Send, Delete, Star) pause for
approval, Esc twice kills the run, touching the mouse pauses it,
actions stream into a live timeline, and everything runs on a
zero-permission virtual desktop first. Ideas only — this is Nova's
own clean implementation, no upstream code.

Nova's version (safety layer first, computer control next):
  * Two-tier classification of every command, in code: SAFE actions
    run at once; SENSITIVE actions (send / delete / pay / install /
    shutdown / publish / password change — English + Roman Urdu)
    pause and ask for approval first. Questions about a sensitive
    word ("delete ka matlab kya hai") never trigger the gate.
  * Pending approval is stored locally; the user approves or
    rejects by voice/chat ("approve karo" / "nahi karo") or with
    the GUI approval modal buttons. Nothing sensitive runs before
    an explicit yes, and an approval is single-use.
  * Instant stop: Esc twice in the GUI (or "nova stop" / "ruk jao")
    sets the stop flag, interrupts voice, and clears any pending
    approval. "nova resume" / "phir shuru karo" clears it.
  * Mouse takeover: while a computer-control session is armed
    (begin_session, Day 6 demo desktop), user mouse movement
    auto-pauses Nova. Not armed = mouse does nothing.
  * Audit timeline: every gate decision (approval asked / approved
    / rejected / stopped / resumed / takeover pause) is appended
    to memory/audit_log.jsonl, local only, secrets redacted.
    "nova timeline" / "audit log dikhao" shows the last steps.

Honest layer: today the gate guards Nova's own command path.
Real-desktop clicking arrives with the demo-desktop step, behind
this same gate — never before it.
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

PLUGIN = {
    "name": "safety_guard",
    "description": (
        "Nova's safety layer: sensitive actions (send/delete/pay/"
        "install/shutdown/publish) pause for explicit approval "
        "before running; Esc twice or 'nova stop' stops instantly; "
        "mouse takeover auto-pauses an armed control session; every "
        "decision is written to a local audit timeline. Actions: "
        "status | timeline | approve | reject | stop | resume | "
        "check."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": "status | timeline | approve | reject "
                               "| stop | resume | check",
                "enum": ["status", "timeline", "approve", "reject",
                         "stop", "resume", "check"],
            },
            "text": {"type": "STRING",
                     "description": "Command to classify (check only)"},
        },
        "required": ["action"],
    },
    "tier": "core",
    "brief": "Safety guard: sensitive actions need approval, Esc x2 "
             "stops, audit timeline of every decision.",
}

# Tier-1 deterministic classifier: category -> patterns (EN + Roman
# Urdu). Matched on the lowercased command. Deliberately verb-led so
# merely mentioning a topic does not trip the gate.
_SENSITIVE = {
    "send": (
        r"\bsend\b.*\b(email|mail|message|msg|whatsapp|sms)\b",
        r"\b(email|message|msg|whatsapp)\b.*\b(bhej|send)\b",
        r"\bbhej\s*do\b", r"\bbhejo\b",
    ),
    "delete": (
        r"\bdelete\b", r"\bremove\b.*\b(file|folder|photo|video)\b",
        r"\b(file|folder|photo|video|data)\b.*\b(hata|mita|delete)\b",
        r"\b(hata|mita)\s*do\b", r"\bformat\b.*\b(drive|disk|usb|card)\b",
    ),
    "pay": (
        r"\b(pay|payment|transfer)\b.*\b(rs|rupees|paisay|paisa|bank|"
        r"easypaisa|jazzcash|account)\b",
        r"\b(paisay|paisa|payment)\b.*\b(bhej|transfer|kar)\b",
        r"\bbuy\b", r"\bkharid", r"\border\s*kar",
    ),
    "install": (
        r"\binstall\b", r"\buninstall\b",
        r"\b(software|app|program)\b.*\b(lagao|install)\b",
    ),
    "system": (
        r"\b(shutdown|restart|reboot)\b",
        r"\b(computer|pc|laptop)\b.*\b(band|restart|off)\b",
        r"\bpassword\b.*\b(change|badal|reset)\b",
        r"\bpassword\s+(change|badal)",
    ),
    "publish": (
        r"\b(post|publish|upload)\b.*\b(facebook|instagram|youtube|"
        r"linkedin|video|photo|reel)\b",
        r"\b(facebook|instagram|youtube)\b.*\b(post|upload|lagao)\b",
    ),
}

# Questions / explanations about a sensitive word are SAFE.
_QUESTION_HINTS = ("kya hai", "matlab", "kaise", "kyun", "what is",
                   "how to", "how do", "explain", "samjhao", "?")

_CATEGORY_URDU = {
    "send": "message/email bhejna",
    "delete": "delete karna (wapas nahi aata)",
    "pay": "payment/khareedari",
    "install": "install/uninstall karna",
    "system": "system band/restart ya password change",
    "publish": "public post/upload karna",
}

_SECRET_RE = re.compile(
    r"(password|passwd|api[_\s-]?key|token|secret|otp|pin)\s*[:=]?\s*"
    r"\S+", re.IGNORECASE)
_LONG_DIGITS_RE = re.compile(r"\b\d{7,}\b")


def classify(text: str) -> tuple[bool, str]:
    """(is_sensitive, category). Deterministic, code-enforced."""
    low = (text or "").strip().lower()
    if not low:
        return False, ""
    if any(hint in low for hint in _QUESTION_HINTS):
        return False, ""
    for category in ("pay", "delete", "system", "install",
                     "publish", "send"):
        patterns = _SENSITIVE[category]
        for pattern in patterns:
            if re.search(pattern, low):
                return True, category
    return False, ""


def redact(text: str) -> str:
    """Secrets never reach the audit log."""
    text = _SECRET_RE.sub(r"\1 [redacted]", text or "")
    return _LONG_DIGITS_RE.sub("[redacted]", text)


def _paths(session_memory):
    paths = (session_memory or {}).get("paths")
    if paths is None:
        from ..paths import NovaPaths
        paths = NovaPaths()
    return paths


def _file(session_memory, name: str) -> Path:
    return _paths(session_memory).memory_dir / name


def _load_json(session_memory, name: str, default: dict) -> dict:
    try:
        data = json.loads(_file(session_memory, name)
                          .read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return data
    except Exception:
        pass
    return dict(default)


def _save_json(session_memory, name: str, data: dict) -> None:
    path = _file(session_memory, name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


# -- audit timeline -----------------------------------------------------------

def audit(session_memory, event: str, detail: str = "",
          now: datetime | None = None) -> dict:
    """Append one decision to the local audit timeline."""
    now = now or datetime.now()
    entry = {"ts": now.strftime("%Y-%m-%d %H:%M:%S"),
             "event": event, "detail": redact(detail)[:200]}
    path = _file(session_memory, "audit_log.jsonl")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry) + "\n")
    return entry


def timeline(session_memory=None, limit: int = 10) -> list[dict]:
    path = _file(session_memory, "audit_log.jsonl")
    entries = []
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                entries.append(json.loads(line))
            except Exception:
                continue
    except Exception:
        pass
    return entries[-limit:]


_EVENT_LABEL = {
    "approval_asked": "⏸ approval manga",
    "approved": "✅ approve hua",
    "rejected": "🚫 reject hua",
    "stopped": "🛑 STOP (Esc x2 / nova stop)",
    "resumed": "▶ dobara shuru",
    "takeover_pause": "🖱 mouse takeover — pause",
    "session_armed": "🎛 control session armed (demo)",
    "session_ended": "🎛 control session khatam",
    "demo_step": "🖥️ demo step",
    "demo_paused_approval": "⏸ demo plan approval par ruka",
    "demo_resumed": "▶ demo plan dobara chala",
    "demo_cancelled": "🚫 demo plan cancel",
}


def timeline_text(session_memory=None, limit: int = 10) -> str:
    entries = timeline(session_memory, limit)
    if not entries:
        return ("Nova Timeline: abhi koi safety decision record nahi "
                "hua. Jab koi sensitive action aayega (send/delete/"
                "pay/install), woh pehle approval mangega aur yahan "
                "record hoga.")
    lines = ["Nova Timeline (aakhri safety decisions):"]
    for entry in entries:
        label = _EVENT_LABEL.get(entry.get("event", ""),
                                 entry.get("event", ""))
        detail = entry.get("detail", "")
        lines.append(f"• {entry.get('ts', '')} — {label}"
                     + (f": {detail}" if detail else ""))
    return "\n".join(lines)


# -- pending approval ---------------------------------------------------------

def request_approval(session_memory, text: str, category: str,
                     now: datetime | None = None) -> str:
    """Store the pending sensitive action; return the ask message."""
    now = now or datetime.now()
    _save_json(session_memory, "pending_approval.json", {
        "text": text, "category": category,
        "created": now.strftime("%Y-%m-%d %H:%M:%S")})
    audit(session_memory, "approval_asked",
          f"{category}: {text}", now=now)
    what = _CATEGORY_URDU.get(category, category)
    return (f"⏸ Rukiye — ye sensitive action hai ({what}):\n"
            f"“{redact(text)}”\n"
            "Main ye aapki ijazat ke baghair nahi karoon ga. "
            "Approve karne ke liye bolein/likhein 'approve karo' "
            "ya modal par Approve dabayein; mana karne ke liye "
            "'nahi karo'. Esc do dafa = sab stop.")


def pending(session_memory=None) -> dict | None:
    data = _load_json(session_memory, "pending_approval.json", {})
    return data if data.get("text") else None


def approve(session_memory) -> str | None:
    """Consume the pending approval (single-use); return its text."""
    data = pending(session_memory)
    if not data:
        return None
    _save_json(session_memory, "pending_approval.json", {})
    audit(session_memory, "approved",
          f"{data.get('category', '')}: {data.get('text', '')}")
    return data["text"]


def reject(session_memory) -> str:
    data = pending(session_memory)
    if not data:
        return "Koi pending approval nahi hai — kuch reject karne ko nahi."
    _save_json(session_memory, "pending_approval.json", {})
    audit(session_memory, "rejected",
          f"{data.get('category', '')}: {data.get('text', '')}")
    return (f"🚫 Theek hai, cancel kar diya — ye nahi hoga: "
            f"“{redact(data['text'])}”. Timeline mein record ho gaya.")


# -- stop / resume / takeover ---------------------------------------------------

def _state(session_memory) -> dict:
    return _load_json(session_memory, "safety_state.json",
                      {"stopped": False, "session_armed": False,
                       "paused": False})


def is_stopped(session_memory=None) -> bool:
    return bool(_state(session_memory).get("stopped"))


def session_armed(session_memory=None) -> bool:
    state = _state(session_memory)
    return bool(state.get("session_armed")) and not state.get("paused")


def request_stop(session_memory, reason: str = "nova stop") -> str:
    state = _state(session_memory)
    state.update({"stopped": True, "paused": False,
                  "session_armed": False})
    _save_json(session_memory, "safety_state.json", state)
    _save_json(session_memory, "pending_approval.json", {})
    audit(session_memory, "stopped", reason)
    return ("🛑 STOP — sab ruk gaya. Pending approval bhi cancel. "
            "Dobara shuru karne ke liye bolein 'nova resume'.")


def resume(session_memory) -> str:
    state = _state(session_memory)
    state.update({"stopped": False, "paused": False})
    _save_json(session_memory, "safety_state.json", state)
    audit(session_memory, "resumed", "")
    return "▶ Theek hai, main dobara hazir hoon. Safety guard on hai."


def begin_session(session_memory) -> str:
    """Arm a computer-control session (demo desktop, Day 6)."""
    state = _state(session_memory)
    state.update({"session_armed": True, "paused": False,
                  "stopped": False})
    _save_json(session_memory, "safety_state.json", state)
    audit(session_memory, "session_armed", "")
    return ("🎛 Control session armed — mouse hilayein ge to main "
            "khud pause ho jaoon ga, Esc do dafa = full stop.")


def end_session(session_memory) -> str:
    state = _state(session_memory)
    state.update({"session_armed": False, "paused": False})
    _save_json(session_memory, "safety_state.json", state)
    audit(session_memory, "session_ended", "")
    return "🎛 Control session khatam."


def takeover_pause(session_memory) -> str | None:
    """User grabbed the mouse during an armed session -> pause."""
    if not session_armed(session_memory):
        return None
    state = _state(session_memory)
    state["paused"] = True
    _save_json(session_memory, "safety_state.json", state)
    audit(session_memory, "takeover_pause", "user mouse movement")
    return ("🖱 Aap ne mouse sambhal liya — main pause ho gaya. "
            "'nova resume' bolein to aage barhoon.")


def status_text(session_memory=None) -> str:
    state = _state(session_memory)
    pend = pending(session_memory)
    lines = [
        "Nova Safety Guard: ON (two-tier — safe action foran, "
        "sensitive action pehle approval).",
        f"Stop state: {'🛑 STOPPED' if state.get('stopped') else '▶ chal raha hai'}",
        f"Control session: {'armed' if state.get('session_armed') else 'band (demo desktop Day 6)'}"
        + (" — paused (mouse takeover)" if state.get("paused") else ""),
        ("Pending approval: “" + redact(pend["text"]) + "”"
         if pend else "Pending approval: koi nahi"),
        "Esc do dafa = instant stop. 'nova timeline' = audit log.",
    ]
    return "\n".join(lines)


def run(parameters: dict, player=None, session_memory=None) -> str:
    action = (parameters or {}).get("action", "status")
    if action == "timeline":
        return timeline_text(session_memory)
    if action == "approve":
        text = approve(session_memory)
        return (f"✅ Approve ho gaya: “{redact(text)}”"
                if text else "Koi pending approval nahi hai.")
    if action == "reject":
        return reject(session_memory)
    if action == "stop":
        return request_stop(session_memory)
    if action == "resume":
        return resume(session_memory)
    if action == "check":
        text = (parameters or {}).get("text", "")
        sensitive, category = classify(text)
        if sensitive:
            return (f"Sensitive hai ({_CATEGORY_URDU.get(category, category)}) "
                    "— pehle approval lagega.")
        return "Safe hai — baghair approval chal sakta hai."
    return status_text(session_memory)
