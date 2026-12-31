"""Template Automations — saved template, schedule ya event par
khud chale (Day 13, 2026-12-24).

Research basis (Dec 2026): saved workflows running on a schedule
or an event went mainstream — ChatGPT scheduled + event tasks,
Claude scheduled tasks, Gemini schedules/triggers. The shared gap
Nova already filled on Day 10 (fill-in {variables} with a plain
"missing value" ask instead of a guess) now extends to automations:
the values are captured when the automation is created, so a
scheduled/event run never has to guess at run time. Ideas only —
Nova's own clean build, on Day 9 Routines + Day 11 Event Triggers
+ Day 10 Chain Templates + Day 5 Safety Guard.

Nova's version:
  * "template invoice roz subah 9 baje chalao message=Assalamualaikum,
     amount=100, tax=17" — the saved template runs daily at 09:00
     with exactly those values. English too: "schedule template
     invoice daily 9am with message=...".
  * "template invoice jab file '~/orders.txt' change ho to chalao
     message=..." (folder + nayi file variant too) — baseline
     snapshot, one change fires once (signature guard), metadata
     only, secret paths refused.
  * Missing required {variable} at create time = plain refusal,
     NOTHING is created, and Nova names the value it needs.
     {var=default} may fall back to its default. Secret-looking
     values (password/api key/token) are refused, never stored.
     Unknown template = plain refusal, nothing scheduled.
  * Runs go through the real Chain Templates run path: the demo
     Send step still pauses for Safety Guard approval — a schedule
     or event never bypasses approval. Manual run-now keeps the
     Task Chain duplicate guard ('dobara' overrides); a due slot /
     real change is a legitimately new run, protected instead by
     the slot guard / signature guard so it can never double-run.
  * Missed schedule slot catches up once at next check-in/open,
     labelled; pause/resume/delete/list/history/run-now test;
     resume re-baselines events (no late fire) and schedules wait
     for the next slot. Every transition in the audit timeline,
     values never logged.
  * Honest limit: automations run while Nova is running, or catch
    up at next check-in/open — no cloud claim. The chain runs on
    the demo desktop, exactly like templates do; the real desktop
    is untouched.

Commands (English + Roman Urdu):
  "template invoice roz subah 9 baje chalao message=..., amount=100"
  "schedule template invoice daily 9am with message=..."
  "template invoice jab file 'D:\\orders.txt' change ho to chalao
   message=..."
  "template invoice jab folder 'D:\\inbox' mein nayi file aaye to
   chalao message=..."
  "template automations dikhao" / "template automations list"
  "template automation 1 chalao" (run-now test)
  "template automation 1 pause karo" / "resume karo" / "delete karo"
  "template automations check" / "template automations history"
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta
from pathlib import Path

from . import chain_templates as _ct
from . import computer_control as _cc
from . import event_triggers as _et
from . import routines as _rt
from . import safety_guard as _sg

PLUGIN = {
    "name": "template_automations",
    "description": (
        "Template automations: run a saved Chain Template on a "
        "plain-words schedule (daily/weekdays/weekly, English + "
        "Roman Urdu) or when a local file/folder changes. Fill-in "
        "values are captured at create time — a missing required "
        "value or a secret-looking value is refused plainly and "
        "nothing is created; unknown template refused. Slot guard "
        "and signature guard prevent double-runs, missed slots "
        "catch up once labelled, pause/resume/delete/list/history/"
        "run-now, and the chain Send still pauses for Safety Guard "
        "approval. Actions: create | list | run_now | pause | "
        "resume | delete | check | history."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": "create | list | run_now | pause | "
                               "resume | delete | check | history",
                "enum": ["create", "list", "run_now", "pause",
                         "resume", "delete", "check", "history"],
            },
            "text": {"type": "STRING",
                     "description": "Automation description in "
                                    "plain words, or automation id"},
        },
        "required": ["action"],
    },
    "tier": "core",
    "brief": "Template Automations: saved template roz schedule ya "
             "file change par khud chale — values pehle, approval "
             "phir bhi pehle.",
}

_NAME = r"([a-zA-Z0-9][a-zA-Z0-9_-]*)"
_RESERVED = {"automation", "automations", "banao", "list", "dikhao",
             "history", "check", "chalao", "delete", "pause",
             "resume", "import", "export", "save", "create",
             "schedule", "template", "templates"}
_SECRET_SEGMENTS = {"password", "passwd", "secret", "token", "otp",
                    "apikey"}
_KV = re.compile(r"\b([a-zA-Z_][a-zA-Z0-9_]*)\s*=\s*")


# -- persisted automations -------------------------------------------------------

def _file(session_memory) -> Path:
    return (_cc._paths(session_memory).memory_dir
            / "template_automations.json")


def load_automations(session_memory=None) -> list[dict]:
    try:
        data = json.loads(_file(session_memory)
                          .read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(
                data.get("automations"), list):
            return data["automations"]
    except Exception:
        pass
    return []


def _save(session_memory, automations: list[dict]) -> None:
    path = _file(session_memory)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"automations": automations[-30:]},
                               indent=2), encoding="utf-8")


# -- command recognition (used by the agent router) --------------------------------

def _head(text: str) -> str:
    """Text before the first key=value — schedule/event words live
    here; values may legitimately contain words like 'roz'."""
    m = _KV.search(text or "")
    return (text or "")[:m.start()] if m else (text or "")


def looks_like_create(text: str) -> bool:
    """True for 'template X roz/daily/jab file ... chalao k=v' and
    'schedule template X ...' — never for a plain immediate
    'template X chalao k=v' run or a 'template banao X:' save."""
    low = _head(text).lower()
    if "template" not in low:
        return False
    if re.search(r"template\s+(?:banao|bana do|save karo|create)\s+"
                 r"[a-z0-9][a-z0-9_-]*\s*:", low):
        return False  # template save, not an automation
    if re.search(r"\bschedule\s+template\b", low):
        return True
    if re.search(r"\b(jab|when)\b[^.]*\b(file|folder)\b", low):
        return True
    return bool(re.search(
        r"\b(roz|daily|weekdays|hafta ke din|working day|mon-fri|"
        r"peer se jumma|har\s+(monday|tuesday|wednesday|thursday|"
        r"friday|saturday|sunday|peer|mangal|budh|jumerat|jumma|"
        r"hafta|itwar)|every\s+(day|monday|tuesday|wednesday|"
        r"thursday|friday|saturday|sunday))\b", low))


def _template_name(text: str) -> str:
    head = _head(text)
    for pattern in (
            rf"\bschedule\s+template\s+{_NAME}",
            rf"\btemplate\s+automation\s+(?:banao|bana do|create|"
            rf"set karo)?\s*:?\s*(?:template\s+)?{_NAME}",
            rf"\btemplate\s+{_NAME}\s+(?:roz|daily|weekdays|har|"
            rf"jab|when|schedule|every)\b",
            rf"\btemplate\s+{_NAME}\b"):
        m = re.search(pattern, head, re.IGNORECASE)
        if m and m.group(1).lower() not in _RESERVED:
            return m.group(1)
    return ""


# -- values: captured at create time, never guessed at run time -------------------

def _secret_key(key: str) -> bool:
    low = key.lower()
    if low in ("api_key", "apikey"):
        return True
    return any(seg in _SECRET_SEGMENTS for seg in low.split("_"))


def _extract_values(text: str, var_names: list[str]) -> dict:
    """key=value pairs for the template's variables. A value runs
    until the next comma or the next known variable's key=."""
    values: dict[str, str] = {}
    starts = {}
    for name in var_names:
        m = re.search(rf"\b{re.escape(name)}\s*=\s*", text or "")
        if m:
            starts[name] = m
    for name, m in starts.items():
        end = len(text)
        comma = text.find(",", m.end())
        if comma >= 0:
            end = min(end, comma)
        for other, om in starts.items():
            if om.start() > m.start():
                end = min(end, om.start())
        value = text[m.end():end].strip().strip(" '\"")
        # 'with message=...' style tails / trailing command words.
        value = re.sub(r"\s+(chalao|run karo)\s*$", "", value,
                       flags=re.IGNORECASE).strip()
        if value:
            values[name] = value
    return values


def _secret_refusal(text: str, values: dict) -> str:
    for m in _KV.finditer(text or ""):
        if _secret_key(m.group(1)):
            return ("🛡️ Automation mein secret value (password/"
                    "api key/token) save nahi karta — woh hamesha "
                    "aap ke paas rahega. Secret hata kar phir "
                    "banao; automation nahi bani.")
    joined = ", ".join(f"{k}={v}" for k, v in values.items())
    if _ct._SECRET.search(joined) or re.search(
            r"\b(bearer\s+\S+|sk-[a-zA-Z0-9]{8,})", joined,
            re.IGNORECASE):
        return ("🛡️ Values mein secret jaisa content hai — "
                "automation mein secret save nahi hota. Secret "
                "hata kar phir banao; automation nahi bani.")
    return ""


# -- create ------------------------------------------------------------------------

_EXAMPLE = ("Try karein: 'template invoice roz subah 9 baje chalao "
            "message=Assalamualaikum, amount=100, tax=17' ya "
            "'template invoice jab file 'D:\\\\orders.txt' change "
            "ho to chalao message=...'.")


def create_automation(session_memory, text: str,
                      now: datetime | None = None) -> str:
    now = now or datetime.now()
    name = _template_name(text)
    if not name:
        return ("🤖 Template ka naam clear nahi mila — automation "
                "nahi bani. " + _EXAMPLE)
    template = _ct._find(_ct.load_templates(session_memory), name)
    if template is None:
        return (f"🤖 Template '{name}' nahi mila — kuch schedule "
                "nahi kiya. Pehle template banao, phir automation "
                "lagao.\n" + _ct.list_text(session_memory))
    var_defs = _ct.variables(template["body"])
    values = _extract_values(text, [v["name"] for v in var_defs])
    refusal = _secret_refusal(text, values)
    if refusal:
        return refusal
    missing = [v["name"] for v in var_defs
               if v["default"] is None and v["name"] not in values]
    if missing:
        example = ", ".join(f"{m}=..." for m in missing)
        return (f"🤖 Template '{template['name']}' ki automation "
                f"ke liye ye values abhi chahiyein: "
                f"{', '.join(missing)}. Mein run time par guess "
                "nahi karunga, is liye automation NAHI bani — "
                f"values ke saath poora bolein: {example}. "
                + _EXAMPLE)
    head = _head(text)
    low = head.lower()
    is_event = bool(re.search(r"\b(jab|when)\b", low)) and \
        ("file" in low or "folder" in low)
    record = {
        "id": 1, "template": template["name"], "values": values,
        "enabled": True,
        "created": now.strftime("%Y-%m-%d %H:%M"),
        "last_slot": None, "last_run": None, "runs": [],
    }
    if is_event:
        path_str = _et._extract_path(head)
        if not path_str:
            return ("🤖 Event automation ke liye file ya folder "
                    "ka path clear nahi mila — automation nahi "
                    "bani. Path quotes mein bataein. " + _EXAMPLE)
        if any(h in path_str.lower() for h in _et._SECRET_HINTS):
            return ("🤖 Ye path secret jaisa lagta hai — Nova "
                    "secret files watch nahi karti. Automation "
                    "nahi bani; koi aam file/folder chunein.")
        sig = _et.signature(path_str)
        if sig is None:
            return (f"🤖 '{path_str}' mila nahi — automation "
                    "nahi bani. Path check karke dobara bataein; "
                    "Nova guess nahi karti.")
        record.update({"kind": "event", "path": path_str,
                       "watch_kind": sig["kind"], "baseline": sig})
        when = (f"jab {sig['kind']} '{path_str}' change ho")
    else:
        sch = _rt.parse_schedule(head)
        if sch is None:
            return ("🤖 Schedule ka waqt clear nahi mila — "
                    "automation nahi bani. " + _EXAMPLE)
        record.update({"kind": "schedule", "schedule": sch})
        when = _rt.schedule_label(sch)
    automations = load_automations(session_memory)
    record["id"] = (automations[-1]["id"] + 1) if automations else 1
    automations.append(record)
    _save(session_memory, automations)
    _sg.audit(session_memory, "template_automation_created",
              f"automation #{record['id']} template "
              f"{record['template']} {record['kind']} {when}")
    captured = ", ".join(values) or "koi value nahi (defaults)"
    nxt = ""
    if record["kind"] == "schedule":
        nxt = (f" Agli dafa: "
               f"{_rt.next_run(record['schedule'], now).strftime('%A %d %b %H:%M')}.")
    return (f"🤖 Template automation #{record['id']} ban gayi — "
            f"template '{record['template']}', {when}. Values "
            f"capture ho gayi ({captured}); run time par guess "
            f"nahi hoga.{nxt}\n"
            f"Test ke liye abhi: 'template automation "
            f"{record['id']} chalao'. Nova band ho to slot/change "
            "miss nahi hoga — agle check-in/open par aik dafa "
            "catch-up chalegi, do dafa kabhi nahi. Chain ka Send "
            "step schedule/event par bhi pehle approval mangega — "
            "automation approval ko bypass nahi karti.")


# -- manage --------------------------------------------------------------------------

def _find(automations: list[dict], text: str) -> dict | None:
    m = re.search(r"automation\s*#?(\d+)", (text or "").lower())
    if m:
        aid = int(m.group(1))
        return next((a for a in automations if a["id"] == aid),
                    None)
    return automations[-1] if automations else None


def _when_label(a: dict,
                now: datetime | None = None) -> str:
    if a["kind"] == "event":
        return f"{a['watch_kind']} '{a['path']}' change par"
    label = _rt.schedule_label(a["schedule"])
    if a["enabled"] and now is not None:
        label += (" · agli: " + _rt.next_run(a["schedule"], now)
                  .strftime("%a %d %b %H:%M"))
    return label


def list_text(session_memory=None,
              now: datetime | None = None) -> str:
    now = now or datetime.now()
    automations = load_automations(session_memory)
    if not automations:
        return ("🤖 Abhi koi template automation nahi. "
                + _EXAMPLE)
    lines = [f"🤖 Nova Template Automations ({len(automations)}):"]
    for a in automations:
        state = "ON" if a["enabled"] else "PAUSED"
        vals = ", ".join(a.get("values") or {}) or "defaults"
        lines.append(
            f"#{a['id']} [{state}] template '{a['template']}' — "
            f"{_when_label(a, now)} · values: {vals} · "
            f"runs: {len(a['runs'])}")
    return "\n".join(lines)


def _manage(session_memory, text: str, action: str,
            now: datetime | None = None) -> str:
    now = now or datetime.now()
    automations = load_automations(session_memory)
    a = _find(automations, text)
    if a is None:
        return list_text(session_memory, now)
    if action == "delete":
        automations = [x for x in automations
                       if x["id"] != a["id"]]
        _save(session_memory, automations)
        _sg.audit(session_memory, "template_automation_deleted",
                  f"automation #{a['id']} template {a['template']}")
        return (f"🤖 Template automation #{a['id']} "
                f"('{a['template']}') delete ho gayi.")
    a["enabled"] = action == "resume"
    if action == "resume":
        if a["kind"] == "event":
            # Re-baseline: changes while paused never fire late.
            sig = _et.signature(a["path"])
            if sig is not None:
                a["baseline"] = sig
        else:
            # Next slot only: consume any slot missed while paused.
            slot = _rt.due_slot(a["schedule"], now)
            if slot is not None:
                a["last_slot"] = slot.strftime("%Y-%m-%d %H:%M")
    _save(session_memory, automations)
    _sg.audit(session_memory, f"template_automation_{action}d",
              f"automation #{a['id']} template {a['template']}")
    if action == "pause":
        return (f"⏸ Template automation #{a['id']} "
                f"('{a['template']}') pause — 'template "
                f"automation {a['id']} resume karo' se phir "
                "chalegi.")
    return (f"▶ Template automation #{a['id']} "
            f"('{a['template']}') resume — "
            + ("baseline fresh save ho gayi, purani change par "
               "fire nahi hoga." if a["kind"] == "event" else
               f"agli: {_rt.next_run(a['schedule'], now).strftime('%A %d %b %H:%M')}."))


# -- execution -------------------------------------------------------------------------

def _run_one(session_memory, automations, a, now, slot_key,
             caught: bool, force: bool, note: str = "") -> str:
    result = _ct.run_template(session_memory, a["template"],
                              dict(a.get("values") or {}),
                              force=force)
    if slot_key is not None:
        a["last_slot"] = slot_key
    a["last_run"] = now.strftime("%Y-%m-%d %H:%M")
    a["runs"] = (a["runs"] + [{
        "at": a["last_run"], "slot": slot_key,
        "caught_up": caught,
        "result": result.splitlines()[0][:120] if result else "",
    }])[-10:]
    _save(session_memory, automations)
    _sg.audit(session_memory, "template_automation_run",
              f"automation #{a['id']} template {a['template']} "
              f"{a['kind']}"
              + (" (missed slot catch-up)" if caught else "")
              + (f" ({note})" if note else ""))
    head = (f"🤖 Template automation #{a['id']} "
            f"('{a['template']}', {_when_label(a)})"
            + (" — miss hua slot, catch-up chala:" if caught
               else " chali:"))
    return head + "\n" + result


def run_now(session_memory, text: str,
            now: datetime | None = None) -> str:
    now = now or datetime.now()
    automations = load_automations(session_memory)
    a = _find(automations, text)
    if a is None:
        return list_text(session_memory, now)
    # Manual test: does not consume today's slot, and the Task
    # Chain duplicate guard still applies ('dobara' overrides).
    return _run_one(session_memory, automations, a, now, None,
                    caught=False, force="dobara" in (text or "").lower())


def run_due(session_memory=None,
            now: datetime | None = None) -> str:
    """Due schedule automations; a slot runs at most once (slot
    guard), a missed slot catches up once labelled. '' if none."""
    now = now or datetime.now()
    automations = load_automations(session_memory)
    out = []
    for a in automations:
        if not a["enabled"] or a["kind"] != "schedule":
            continue
        slot = _rt.due_slot(a["schedule"], now)
        if slot is None:
            continue
        key = slot.strftime("%Y-%m-%d %H:%M")
        if a.get("last_slot") == key:
            continue
        if a.get("last_slot") is None and a["created"] >= key:
            continue  # created after slot: first run is next slot
        caught = (now - slot) > timedelta(minutes=30)
        out.append(_run_one(session_memory, automations, a, now,
                            key, caught, force=True))
    return "\n\n".join(out)


def check_events(session_memory=None,
                 now: datetime | None = None) -> str:
    """Fire event automations whose watched path changed since
    baseline; each change once (baseline moves before running)."""
    now = now or datetime.now()
    automations = load_automations(session_memory)
    out = []
    for a in automations:
        if not a["enabled"] or a["kind"] != "event":
            continue
        sig = _et.signature(a["path"])
        if sig is None:
            continue  # path gone: stay quiet, keep baseline
        changes = _et._changed(a["baseline"], sig)
        if not changes:
            continue
        a["baseline"] = sig
        out.append(_run_one(
            session_memory, automations, a, now, None,
            caught=False, force=True,
            note="; ".join(changes[:3])))
        out[-1] = (f"🤖 Template automation #{a['id']} "
                   f"('{a['template']}') fire hui — "
                   f"{'; '.join(changes[:5])}:\n"
                   + out[-1].split("\n", 1)[1])
    return "\n\n".join(out)


def check_all(session_memory=None,
              now: datetime | None = None) -> str:
    parts = [p for p in (run_due(session_memory, now),
                         check_events(session_memory, now)) if p]
    return "\n\n".join(parts)


def check_text(session_memory=None) -> str:
    result = check_all(session_memory)
    if result:
        return result
    return ("🤖 Koi template automation due nahi hai aur koi "
            "change nahi mili abhi.\n" + list_text(session_memory))


def history_text(session_memory=None) -> str:
    automations = load_automations(session_memory)
    rows = []
    for a in automations:
        for run in a["runs"]:
            rows.append((run["at"], a, run))
    if not rows:
        return ("🤖 Template automation history khaali hai — "
                "abhi koi run nahi hua.")
    lines = ["🤖 Template automation history (aakhri 5 runs):"]
    for at, a, run in sorted(rows, reverse=True)[:5]:
        lines.append(f"#{a['id']} template '{a['template']}' — "
                     f"{at}"
                     + (" (catch-up)" if run["caught_up"] else "")
                     + f": {run['result']}")
    return "\n".join(lines)


def run(parameters: dict, player=None, session_memory=None) -> str:
    params = parameters or {}
    action = str(params.get("action") or "list").strip().lower()
    text = str(params.get("text") or "")
    if action == "create":
        return create_automation(session_memory, text)
    if action == "list":
        return list_text(session_memory)
    if action in ("pause", "resume", "delete"):
        return _manage(session_memory, text, action)
    if action == "run_now":
        result = run_now(session_memory, text)
    elif action == "check":
        result = check_text(session_memory)
    elif action == "history":
        result = history_text(session_memory)
    else:
        return ("Template automation action bataein: create, "
                "list, run_now, pause, resume, delete, check ya "
                "history.")
    agent = (session_memory or {}).get("agent")
    hook = getattr(agent, "on_demo_desktop", None)
    if hook is not None:
        try:
            hook(_cc.load_state(session_memory))
        except Exception:
            pass
    return result
