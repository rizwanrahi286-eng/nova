"""Event Triggers — jab kuch badle, Nova khud jaage (Day 11,
2026-12-22).

Research basis (verified live 2026-12-22): event/content triggers
went mainstream alongside schedules — Glean task agents (17 Dec
2026) run on a schedule OR when connected content changes (Slack
mention, new Gmail, Calendar/GitHub change), private to the user,
with approval rules before sending; ChatGPT Work similarly repeats
on schedule or event. Shared shape: describe the event once in
plain words -> watcher notices the change -> agent prepares/acts ->
consequential actions still pause for approval. Ideas only —
Nova's own clean build, local-first.

Nova's version, on Day 9 Routines + Day 8 Task Chains + Day 5
Safety:
  * Watch a local file or folder: "trigger banao: jab file
    'C:\\Users\\me\\notes.txt' change ho to reminder report
    parhni hai". Folder watch fires on a new/changed/removed
    file inside it.
  * Baseline snapshot at creation — what already exists never
    fires; only a real change after that fires, once per change
    (signature guard, same change never fires twice).
  * Three actions: reminder, pulse check-in, or a Task Chain on
    the demo desktop. A chain's Send still pauses for Safety
    Guard approval — an event never bypasses approval.
  * Pause/resume/delete/list/history, manual "triggers check",
    and automatic check at every Nova check-in.
  * Honest limit: checks run while Nova is running or at next
    check-in/open — no fake cloud/background claim. Watching is
    metadata only (name/size/modified time); file contents are
    never read or logged.
  * Secret-looking paths (.env, credentials, keys) are refused.

Commands (English + Roman Urdu):
  "trigger banao: jab file 'D:\\report.txt' change ho to
   reminder report tayyar hai"
  "trigger banao: jab folder 'D:\\inbox' mein nayi file aaye to
   pulse check-in"
  "triggers dikhao" / "triggers check" / "trigger 1 pause karo"
  "trigger 1 resume karo" / "trigger 1 delete karo"
  "trigger history"
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

from . import computer_control as _cc
from . import safety_guard as _sg

PLUGIN = {
    "name": "event_triggers",
    "description": (
        "Event triggers: watch a local file or folder and run a "
        "reminder, Pulse check-in, or Task Chain when it changes "
        "(plain words, English + Roman Urdu). Baseline snapshot "
        "so existing files never fire, once-per-change signature "
        "guard, pause/resume/delete/history, chain sends still "
        "pause for Safety Guard approval. Metadata only, file "
        "contents never read. Actions: create | list | check | "
        "pause | resume | delete | history."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": "create | list | check | pause | "
                               "resume | delete | history",
                "enum": ["create", "list", "check", "pause",
                         "resume", "delete", "history"],
            },
            "text": {"type": "STRING",
                     "description": "Trigger description in plain "
                                    "words, or trigger id"},
        },
        "required": ["action"],
    },
    "tier": "core",
    "brief": "Event Triggers: file/folder change par reminder, "
             "pulse ya chain khud chale — approval phir bhi pehle.",
}

_SECRET_HINTS = (".env", "credential", "secret", ".pem", ".key",
                 "id_rsa", "password", "token")
_QUOTED = re.compile(r"'([^']+)'|\"([^\"]+)\"")
_PATHISH = re.compile(r"([A-Za-z]:\\[^\s]+|/[^\s]+|~[/\\][^\s]+)")


# -- persisted triggers ----------------------------------------------------------

def _file(session_memory) -> Path:
    return _cc._paths(session_memory).memory_dir / "event_triggers.json"


def load_triggers(session_memory=None) -> list[dict]:
    try:
        data = json.loads(_file(session_memory)
                          .read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(
                data.get("triggers"), list):
            return data["triggers"]
    except Exception:
        pass
    return []


def _save(session_memory, triggers: list[dict]) -> None:
    path = _file(session_memory)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"triggers": triggers[-30:]},
                               indent=2), encoding="utf-8")


# -- watching (metadata only, contents never read) --------------------------------

def signature(path_str: str) -> dict | None:
    """Metadata signature of a file/folder, or None if missing."""
    p = Path(path_str).expanduser()
    try:
        if p.is_file():
            st = p.stat()
            return {"kind": "file",
                    "entries": {p.name: [st.st_size,
                                         st.st_mtime_ns]}}
        if p.is_dir():
            entries = {}
            for child in sorted(p.iterdir())[:500]:
                try:
                    st = child.stat()
                    entries[child.name] = [st.st_size,
                                           st.st_mtime_ns]
                except OSError:
                    continue
            return {"kind": "folder", "entries": entries}
    except OSError:
        return None
    return None


def _changed(old: dict, new: dict) -> list[str]:
    """Human labels of what changed between two signatures."""
    out = []
    old_e, new_e = old.get("entries", {}), new.get("entries", {})
    for name in sorted(new_e):
        if name not in old_e:
            out.append(f"nayi file: {name}")
        elif new_e[name] != old_e[name]:
            out.append(f"change hui: {name}")
    for name in sorted(old_e):
        if name not in new_e:
            out.append(f"hat gayi: {name}")
    return out


# -- create / manage ---------------------------------------------------------------

def _extract_path(text: str) -> str | None:
    for m in _QUOTED.finditer(text or ""):
        cand = (m.group(1) or m.group(2) or "").strip()
        if "\\" in cand or "/" in cand:
            return cand
    m = _PATHISH.search(text or "")
    return m.group(1).strip(".,") if m else None


def _kind_and_payload(text: str) -> tuple[str, str]:
    low = (text or "").lower()
    if "chain" in low or ("note" in low and "mail" in low):
        return "chain", text
    if any(w in low for w in ("pulse", "check-in", "checkin",
                              "focus", "briefing", "aaj ka plan")):
        return "pulse", ""
    return "reminder", text


def create_trigger(session_memory, text: str,
                   now: datetime | None = None) -> str:
    now = now or datetime.now()
    path_str = _extract_path(text)
    if not path_str:
        return ("👀 Trigger ke liye file ya folder ka path clear "
                "nahi mila — path quotes mein bataein. Try "
                "karein: \"trigger banao: jab file "
                "'D:\\\\report.txt' change ho to reminder report "
                "tayyar hai\".")
    if any(h in path_str.lower() for h in _SECRET_HINTS):
        return ("👀 Ye path secret jaisa lagta hai — Nova secret "
                "files watch nahi karti. Koi aam file/folder "
                "chunein.")
    sig = signature(path_str)
    if sig is None:
        return (f"👀 '{path_str}' mila nahi — path check karke "
                "dobara bataein. Nova guess nahi karti.")
    kind, payload = _kind_and_payload(text)
    triggers = load_triggers(session_memory)
    name = {"pulse": "Pulse check-in", "chain": "Task Chain",
            "reminder": "Reminder"}[kind]
    record = {
        "id": (triggers[-1]["id"] + 1) if triggers else 1,
        "name": name, "kind": kind, "payload": (payload or "")[:300],
        "path": path_str, "watch_kind": sig["kind"],
        "baseline": sig, "enabled": True,
        "created": now.strftime("%Y-%m-%d %H:%M"),
        "last_fired": None, "fires": [],
    }
    triggers.append(record)
    _save(session_memory, triggers)
    _sg.audit(session_memory, "trigger_created",
              f"trigger #{record['id']} {kind} watch "
              f"{sig['kind']} {Path(path_str).name}")
    return (f"👀 Trigger #{record['id']} ban gaya — {name}, jab "
            f"{sig['kind']} '{path_str}' change ho.\n"
            "Abhi ki haalat baseline save ho gayi, is liye purani "
            "files par fire nahi hoga — sirf nayi change par, aik "
            "change par aik dafa. Check Nova chalte hue ya agle "
            "check-in par hota hai ('triggers check' se abhi bhi)."
            + ("\nChain ka Send step event par bhi pehle approval "
               "mangega — event approval ko bypass nahi karta."
               if kind == "chain" else ""))


def _find(triggers: list[dict], text: str) -> dict | None:
    m = re.search(r"trigger\s*#?(\d+)", (text or "").lower())
    if m:
        tid = int(m.group(1))
        return next((t for t in triggers if t["id"] == tid), None)
    return triggers[-1] if triggers else None


def list_text(session_memory=None) -> str:
    triggers = load_triggers(session_memory)
    if not triggers:
        return ("👀 Abhi koi trigger nahi. Try karein: \"trigger "
                "banao: jab file 'D:\\\\report.txt' change ho to "
                "reminder report tayyar hai\".")
    lines = [f"👀 Nova Event Triggers ({len(triggers)}):"]
    for t in triggers:
        state = "ON" if t["enabled"] else "PAUSED"
        lines.append(f"#{t['id']} [{state}] {t['name']} — "
                     f"{t['watch_kind']} '{t['path']}' · fires: "
                     f"{len(t['fires'])}")
    return "\n".join(lines)


def _manage(session_memory, text: str, action: str) -> str:
    triggers = load_triggers(session_memory)
    t = _find(triggers, text)
    if t is None:
        return list_text(session_memory)
    if action == "delete":
        triggers = [x for x in triggers if x["id"] != t["id"]]
        _save(session_memory, triggers)
        _sg.audit(session_memory, "trigger_deleted",
                  f"trigger #{t['id']}")
        return f"👀 Trigger #{t['id']} ({t['name']}) delete ho gaya."
    t["enabled"] = action == "resume"
    if action == "resume":
        # Re-baseline so changes made while paused don't fire late.
        sig = signature(t["path"])
        if sig is not None:
            t["baseline"] = sig
    _save(session_memory, triggers)
    _sg.audit(session_memory, f"trigger_{action}d",
              f"trigger #{t['id']}")
    if action == "pause":
        return (f"⏸ Trigger #{t['id']} ({t['name']}) pause — "
                f"'trigger {t['id']} resume karo' se phir chalega.")
    return f"▶ Trigger #{t['id']} ({t['name']}) resume — baseline fresh save ho gayi."


# -- firing ------------------------------------------------------------------------

def _execute(session_memory, t: dict) -> str:
    if t["kind"] == "pulse":
        from . import context_engine as _ce
        return _ce.checkin_text(session_memory)
    if t["kind"] == "chain":
        from . import task_chains as _tc
        return _tc.run_chain(session_memory, t["payload"],
                             force=True)
    return f"🔔 Reminder: {t['payload']}"


def check_triggers(session_memory=None,
                   now: datetime | None = None) -> str:
    """Fire every enabled trigger whose watched path changed since
    its baseline. '' when nothing changed. Each change fires once:
    the baseline moves to the new signature before executing."""
    now = now or datetime.now()
    triggers = load_triggers(session_memory)
    out = []
    for t in triggers:
        if not t["enabled"]:
            continue
        sig = signature(t["path"])
        if sig is None:
            continue  # path gone: stay quiet, keep baseline
        changes = _changed(t["baseline"], sig)
        if not changes:
            continue
        t["baseline"] = sig
        result = _execute(session_memory, t)
        t["last_fired"] = now.strftime("%Y-%m-%d %H:%M")
        t["fires"] = (t["fires"] + [{
            "at": t["last_fired"], "changes": changes[:5],
            "result": result.splitlines()[0][:120] if result else "",
        }])[-10:]
        _save(session_memory, triggers)
        _sg.audit(session_memory, "trigger_fired",
                  f"trigger #{t['id']} {t['kind']} "
                  f"({'; '.join(changes[:3])})")
        out.append(f"👀 Trigger #{t['id']} ({t['name']}) fire hua — "
                   f"{'; '.join(changes[:5])}:\n" + result)
    return "\n\n".join(out)


def check_text(session_memory=None) -> str:
    result = check_triggers(session_memory)
    if result:
        return result
    return ("👀 Koi change nahi mili abhi — sab triggers khamosh "
            "hain.\n" + list_text(session_memory))


def history_text(session_memory=None) -> str:
    triggers = load_triggers(session_memory)
    rows = []
    for t in triggers:
        for fire in t["fires"]:
            rows.append((fire["at"], t, fire))
    if not rows:
        return "👀 Trigger history khaali hai — abhi koi fire nahi hua."
    lines = ["👀 Trigger history (aakhri 5 fires):"]
    for at, t, fire in sorted(rows, reverse=True)[:5]:
        lines.append(f"#{t['id']} {t['name']} — {at}: "
                     f"{'; '.join(fire['changes'][:3])}")
    return "\n".join(lines)


def run(parameters: dict, player=None, session_memory=None) -> str:
    params = parameters or {}
    action = str(params.get("action") or "list").strip().lower()
    text = str(params.get("text") or "")
    if action == "create":
        return create_trigger(session_memory, text)
    if action == "list":
        return list_text(session_memory)
    if action in ("pause", "resume", "delete"):
        return _manage(session_memory, text, action)
    if action == "check":
        result = check_text(session_memory)
    elif action == "history":
        return history_text(session_memory)
    else:
        return ("Trigger action bataein: create, list, check, "
                "pause, resume, delete ya history.")
    agent = (session_memory or {}).get("agent")
    hook = getattr(agent, "on_demo_desktop", None)
    if hook is not None:
        try:
            hook(_cc.load_state(session_memory))
        except Exception:
            pass
    return result
