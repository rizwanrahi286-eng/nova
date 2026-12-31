"""Routine Suggestions — evidence-based mashware, suggest-only
(Day 16 daily upgrade, v0.22.0, 2026-12-27).

Nova sirf maujooda local records parh kar routine ke mashware
deti hai — koi naya data collect nahi hota, aur mashwara
DEKHNE se kuch create nahi hota:

  1. Koi Pulse routine nahi -> roz subah 9 baje Pulse check-in
     ka mashwara.
  2. Koi shaam report reminder nahi -> roz shaam 8 baje
     'nova report' reminder ka mashwara.
  3. Chain Template jo >=2 dafa chala ho aur uski template
     automation na ho -> usay schedule karne ka mashwara exact
     command ke saath. Accept par bhi Nova khud schedule NAHI
     karti — values user khud dega, command wohi chalaye ga.
  4. Prompt App maujood ho (aur uska reminder na ho) -> roz
     reminder ka mashwara taake woh command roz yaad aaye.

Har mashware ke saath wajah/evidence saaf likhi hoti hai
(records mein kya mila / kya nahi mila) — guess kabhi nahi.

Suggest-only rule pakka:
  * "routine mashwara" / "routine suggestions" sirf parhta hai.
  * "mashwara 1 accept karo" sirf SAFE pulse/reminder routine
    banata hai (routines.create_routine ke zariye), duplicate
    guard ke saath — pehle se hai to dobara nahi banta.
  * Chain/send wala kaam accept se kabhi auto-create nahi hota.
  * "mashwara 1 dismiss karo" persisted hai — dismissed
    mashwara dobara kabhi nahi aata.
  * "suggestions history" accept/dismiss ka record dikhata hai.

Commands (English + Roman Urdu):
  "routine suggestions" / "routine mashwara"
  "mashwara 1 accept karo" / "suggestion 1 accept"
  "mashwara 1 dismiss karo" / "suggestion 1 dismiss"
  "suggestions history" / "mashwara history"
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

from . import agent_inbox as _ai
from . import chain_templates as _ct
from . import computer_control as _cc
from . import routines as _rt
from . import safety_guard as _sg
from . import template_automations as _ta

PLUGIN = {
    "name": "routine_suggestions",
    "description": (
        "Routine Suggestions (suggest-only): reads only existing "
        "local records (routines, chain templates + run counts, "
        "template automations, Prompt Apps) and suggests routines "
        "with the evidence for each — a daily 09:00 Pulse check-in "
        "when no Pulse routine exists, a daily 20:00 'nova report' "
        "reminder when no evening report reminder exists, scheduling "
        "a Chain Template that already ran >=2 times but has no "
        "template automation (exact command given; accept NEVER "
        "auto-schedules it — the user supplies the values), and a "
        "daily reminder for a saved Prompt App. Viewing suggestions "
        "creates nothing; accept only creates a safe pulse/reminder "
        "routine through routines.create_routine with a duplicate "
        "guard; dismiss is persisted so a dismissed suggestion "
        "never returns. Actions: list | accept | dismiss | history."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": "list | accept | dismiss | history",
                "enum": ["list", "accept", "dismiss", "history"],
            },
            "text": {"type": "STRING",
                     "description": "Suggestion command in plain "
                                    "words, e.g. 'mashwara 1 "
                                    "accept karo'"},
        },
        "required": ["action"],
    },
    "tier": "core",
    "brief": "Routine Suggestions: records parh kar evidence ke "
             "saath mashware — suggest-only, accept par sirf safe "
             "pulse/reminder, chain kabhi auto nahi.",
}


# -- persisted dismissals + history -------------------------------------------

def _file(session_memory) -> Path:
    return (_cc._paths(session_memory).memory_dir
            / "routine_suggestions.json")


def _load(session_memory) -> dict:
    try:
        data = json.loads(_file(session_memory)
                          .read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data.setdefault("dismissed", [])
            data.setdefault("history", [])
            return data
    except Exception:
        pass
    return {"dismissed": [], "history": []}


def _save(session_memory, data: dict) -> None:
    path = _file(session_memory)
    path.parent.mkdir(parents=True, exist_ok=True)
    data["history"] = data["history"][-50:]
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False),
                    encoding="utf-8")


def _log(data, event, now=None):
    data["history"].append({
        "at": (now or datetime.now()).strftime("%Y-%m-%d %H:%M"),
        "event": event})


# -- suggestion building (read-only) --------------------------------------------

def _has_pulse(routines: list[dict]) -> bool:
    return any(r.get("kind") == "pulse" for r in routines)


def _has_report_reminder(routines: list[dict]) -> bool:
    return any(r.get("kind") == "reminder"
               and "report" in (r.get("payload") or "").lower()
               for r in routines)


def _has_prompt_reminder(routines: list[dict], name: str) -> bool:
    low = name.lower()
    return any(r.get("kind") == "reminder"
               and "prompt app" in (r.get("payload") or "").lower()
               and low in (r.get("payload") or "").lower()
               for r in routines)


def build_suggestions(session_memory=None) -> list[dict]:
    """Evidence-based suggestions from existing local records.
    Read-only: this never creates a routine/automation, and
    dismissed suggestions never come back."""
    routines = _rt.load_routines(session_memory)
    dismissed = set(_load(session_memory)["dismissed"])
    out: list[dict] = []

    if not _has_pulse(routines):
        out.append({
            "key": "pulse_morning", "kind": "pulse",
            "title": "Roz subah 9 baje Pulse check-in",
            "evidence": "routines records mein koi Pulse routine "
                        "nahi hai — din ka focus/Top-3 khud nahi "
                        "aata jab tak aap khud na poochein",
            "command": "routine banao: roz subah 9 baje pulse "
                       "check-in",
            "create_text": "roz subah 9 baje pulse check-in",
        })

    if not _has_report_reminder(routines):
        out.append({
            "key": "evening_report", "kind": "reminder",
            "title": "Roz shaam 8 baje 'nova report' reminder",
            "evidence": "koi shaam report reminder routine nahi "
                        "hai — din bhar ke runs/approvals ka "
                        "hisab shaam ko khud yaad nahi aata",
            "command": "routine banao: roz shaam 8 baje reminder "
                       "nova report chalao",
            "create_text": "roz shaam 8 baje reminder nova report "
                           "chalao",
        })

    automated = {a.get("template", "").lower()
                 for a in _ta.load_automations(session_memory)}
    for t in _ct.load_templates(session_memory):
        runs = int(t.get("runs", 0) or 0)
        if runs < 2 or t["name"].lower() in automated:
            continue
        vars_ = [v["name"] for v in _ct.variables(t["body"])
                 if v["default"] is None]
        values = (", ".join(f"{v}=..." for v in vars_)
                  if vars_ else "")
        command = (f"template {t['name']} roz subah 9 baje chalao"
                   + (f" {values}" if values else ""))
        out.append({
            "key": f"template:{t['name'].lower()}",
            "kind": "template",
            "title": f"Template '{t['name']}' ko schedule karein",
            "evidence": f"ye template pehle hi {runs} dafa chal "
                        f"chuka hai (aakhri: "
                        f"{t.get('last_run') or 'record nahi'}) "
                        f"aur iski koi template automation nahi "
                        f"hai — har dafa haath se chalana parta hai",
            "command": command,
            "create_text": "",  # accept par auto-schedule NAHI
        })

    for p in _ai._load(session_memory)["prompts"]:
        if _has_prompt_reminder(routines, p["name"]):
            continue
        out.append({
            "key": f"prompt_app:{p['name'].lower()}",
            "kind": "reminder",
            "title": f"Prompt App '{p['name']}' ka roz reminder",
            "evidence": f"Prompt App '{p['name']}' save hai "
                        f"(command: \"{p['command']}\") lekin "
                        f"uske liye koi reminder routine nahi — "
                        f"roz chalana yaad rakhna parta hai",
            "command": f"routine banao: roz subah 10 baje "
                       f"reminder prompt app chalao {p['name']}",
            "create_text": f"roz subah 10 baje reminder prompt "
                           f"app chalao {p['name']}",
        })

    return [s for s in out if s["key"] not in dismissed]


def suggestions_text(session_memory=None) -> str:
    suggestions = build_suggestions(session_memory)
    if not suggestions:
        return ("💡 Abhi koi naya routine mashwara nahi — records "
                "dekh liye: jo routines honi chahiyein woh ya to "
                "pehle se hain, ya aap dismiss kar chuke hain. "
                "Kuch create nahi kiya (suggest-only).")
    lines = [f"💡 Routine Mashware ({len(suggestions)}) — "
             "suggest-only, dekhne se kuch create nahi hota:"]
    for i, s in enumerate(suggestions, 1):
        lines.append(f"\n{i}. {s['title']}")
        lines.append(f"   Wajah (evidence): {s['evidence']}.")
        lines.append(f"   Command: \"{s['command']}\"")
        if s["kind"] == "template":
            lines.append(
                f"   Accept par bhi mein khud schedule NAHI "
                f"karunga — values aap dein ge, command aap "
                f"chalayein ge. \"mashwara {i} dismiss karo\" se "
                f"ye mashwara hamesha ke liye hat jayega.")
        else:
            lines.append(
                f"   \"mashwara {i} accept karo\" = ye safe "
                f"routine ban jayegi · \"mashwara {i} dismiss "
                f"karo\" = ye mashwara dobara nahi aayega.")
    return "\n".join(lines)


# -- accept / dismiss / history ---------------------------------------------------

def _number(text: str) -> int | None:
    m = re.search(r"\b(?:mashwara|suggestion)\s*#?(\d+)\b",
                  text or "", re.IGNORECASE)
    if m:
        return int(m.group(1))
    m = re.match(r"\s*#?(\d+)\b", text or "")
    return int(m.group(1)) if m else None


def _pick(session_memory, text: str) -> dict | None:
    n = _number(text)
    suggestions = build_suggestions(session_memory)
    if n is None or not (1 <= n <= len(suggestions)):
        return None
    return suggestions[n - 1]


def accept(session_memory, text: str, now=None) -> str:
    s = _pick(session_memory, text)
    if s is None:
        return ("💡 Konsa mashwara? Pehle \"routine mashwara\" "
                "se number dekhein, phir \"mashwara 1 accept "
                "karo\" bolein.")
    data = _load(session_memory)
    if s["kind"] == "template":
        # Chain/send wala kaam accept se auto-create NAHI hota —
        # values user dega, command user chalaye ga.
        _log(data, f"accept (command diya, schedule nahi kiya): "
                   f"{s['title']}", now)
        _save(session_memory, data)
        _sg.audit(session_memory, "routine_suggestion_accept",
                  f"{s['key']} (command only, nothing scheduled)")
        return (f"💡 Mashwara accept record ho gaya: {s['title']}."
                f"\nMein khud schedule NAHI karunga — chain ki "
                f"values aap dein ge. Jab ready hon, ye exact "
                f"command chaladein:\n\"{s['command']}\"\n"
                f"Abhi kuch create nahi hua.")
    # Safe pulse/reminder hi banta hai — duplicate guard pehle.
    routines = _rt.load_routines(session_memory)
    if s["key"] == "pulse_morning" and _has_pulse(routines):
        return ("💡 Pulse routine pehle se maujood hai — "
                "duplicate nahi banayi.")
    if s["key"] == "evening_report" and \
            _has_report_reminder(routines):
        return ("💡 Report reminder pehle se maujood hai — "
                "duplicate nahi banayi.")
    if s["key"].startswith("prompt_app:") and _has_prompt_reminder(
            routines, s["key"].split(":", 1)[1]):
        return ("💡 Is Prompt App ka reminder pehle se maujood "
                "hai — duplicate nahi banayi.")
    result = _rt.create_routine(session_memory, s["create_text"],
                                now=now)
    _log(data, f"accept: {s['title']}", now)
    _save(session_memory, data)
    _sg.audit(session_memory, "routine_suggestion_accept",
              s["key"])
    return f"💡 Mashwara accept ho gaya: {s['title']}.\n{result}"


def dismiss(session_memory, text: str, now=None) -> str:
    s = _pick(session_memory, text)
    if s is None:
        return ("💡 Konsa mashwara? Pehle \"routine mashwara\" "
                "se number dekhein, phir \"mashwara 1 dismiss "
                "karo\" bolein.")
    data = _load(session_memory)
    if s["key"] not in data["dismissed"]:
        data["dismissed"].append(s["key"])
    _log(data, f"dismiss: {s['title']}", now)
    _save(session_memory, data)
    _sg.audit(session_memory, "routine_suggestion_dismiss",
              s["key"])
    return (f"💡 Mashwara dismiss ho gaya: {s['title']}. Ye "
            f"mashwara dobara nahi aayega.")


def history_text(session_memory=None) -> str:
    data = _load(session_memory)
    if not data["history"]:
        return ("💡 Suggestions history khali hai — abhi koi "
                "mashwara accept/dismiss nahi hua.")
    lines = ["💡 Suggestions history (aakhri 10):"]
    lines += [f"  {h['at']} — {h['event']}"
              for h in data["history"][-10:]]
    if data["dismissed"]:
        lines.append(f"Dismissed mashware: "
                     f"{len(data['dismissed'])} (dobara nahi "
                     f"aate).")
    return "\n".join(lines)


def run(parameters: dict, player=None, session_memory=None) -> str:
    params = parameters or {}
    action = str(params.get("action") or "list").strip().lower()
    text = str(params.get("text") or "")
    try:
        if action == "accept":
            return accept(session_memory, text)
        if action == "dismiss":
            return dismiss(session_memory, text)
        if action == "history":
            return history_text(session_memory)
        return suggestions_text(session_memory)
    except Exception as exc:  # plugin contract: never raise
        return f"💡 Routine Suggestions mein masla: {exc}"
