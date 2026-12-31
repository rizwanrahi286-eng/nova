"""Routines — scheduled kaam jo khud chale (Day 9, 2026-12-20).

Research basis (verified live 2026-12-20): scheduled AI routines
went mainstream in Dec 2026 — ChatGPT Tasks (one-time/recurring,
3-15 active by plan, event triggers), Gemini schedules (up to 10
active), Claude scheduled tasks (hourly/daily/weekly/weekdays,
run-now test), Grok Automations. Shared shape: describe once in
plain words -> runs on a timer -> "run now" to test -> actions
that send/change external data pause for approval -> quiet runs
report only what matters. Ideas only — Nova's own clean build.

Nova's version, on Day 1 Pulse + Day 8 Task Chains + Day 5 Safety:
  * Plain-words schedule, English + Roman Urdu: "roz subah 9 baje",
    "weekdays 8:30", "har jumma shaam 7 baje", "daily at 21:00".
  * Three routine kinds: pulse (check-in + Top-3 focus), chain
    (a saved Task Chain on the demo desktop), reminder (a note
    Nova surfaces at the slot). Chain routines still pause at
    Safety Guard approval before any demo Send — a schedule never
    bypasses approval.
  * Due engine: a slot runs at most once (slot key guard, no
    double-run); a slot missed while Nova was off runs once as
    catch-up on the next check (login check-in / 'routines
    check'), labelled as missed — never silently, never twice.
  * Run-now test, pause/resume, delete, list with next run,
    run history; every transition in the audit timeline.
  * Honest limit: Nova runs routines while Nova is running (or
    catches up at next open) — no fake cloud claim.

Commands (English + Roman Urdu):
  "routine banao: roz subah 9 baje pulse check-in"
  "routine banao: weekdays 8:30 chain note mein 'Standup ready
   hai' likho, calculator par 5+5 karo, phir mail mein note aur
   jawab bhej do"
  "routines dikhao" / "routine 1 chalao" / "routine 1 pause karo"
  "routine 1 resume karo" / "routine 1 delete karo"
  "routines check" / "routine history"
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta
from pathlib import Path

from . import computer_control as _cc
from . import safety_guard as _sg

PLUGIN = {
    "name": "routines",
    "description": (
        "Scheduled routines: plain-words daily/weekday/weekly "
        "schedules (English + Roman Urdu) that run a Pulse "
        "check-in, a saved Task Chain, or a reminder; run-now "
        "test, pause/resume/delete, missed-slot catch-up once, "
        "slot guard against double-runs, chain sends still pause "
        "for Safety Guard approval. Actions: create | list | "
        "run_now | pause | resume | delete | due | history."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": "create | list | run_now | pause | "
                               "resume | delete | due | history",
                "enum": ["create", "list", "run_now", "pause",
                         "resume", "delete", "due", "history"],
            },
            "text": {"type": "STRING",
                     "description": "Routine description in plain "
                                    "words, or routine id/name"},
        },
        "required": ["action"],
    },
    "tier": "core",
    "brief": "Routines: roz/weekday scheduled pulse, chain ya "
             "reminder — khud chale, approval phir bhi pehle.",
}

_DAYS = {  # weekday(): Monday=0
    "monday": 0, "peer": 0, "tuesday": 1, "mangal": 1,
    "wednesday": 2, "budh": 2, "thursday": 3, "jumerat": 3,
    "friday": 4, "jumma": 4, "saturday": 5, "hafta": 5,
    "sunday": 6, "itwar": 6,
}
_DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday",
              "Friday", "Saturday", "Sunday"]
_TIME = re.compile(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)?\b")


# -- persisted routines --------------------------------------------------------

def _file(session_memory) -> Path:
    return _cc._paths(session_memory).memory_dir / "routines.json"


def load_routines(session_memory=None) -> list[dict]:
    try:
        data = json.loads(_file(session_memory)
                          .read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(
                data.get("routines"), list):
            return data["routines"]
    except Exception:
        pass
    return []


def _save(session_memory, routines: list[dict]) -> None:
    path = _file(session_memory)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"routines": routines[-30:]},
                               indent=2), encoding="utf-8")


# -- schedule parsing ------------------------------------------------------------

def parse_schedule(text: str) -> dict | None:
    """Plain words -> {kind: daily|weekdays|weekly, weekday, hour,
    minute}. None when no clear time (never guesses a schedule)."""
    low = (text or "").lower()
    hour = minute = None
    for m in _TIME.finditer(low):
        h, mins, ap = int(m.group(1)), int(m.group(2) or 0), m.group(3)
        tail = low[m.end():m.end() + 12]
        near = low[max(0, m.start() - 14):m.start()]
        if not (ap or mins or "baje" in tail or "at " in near
                or ":" in m.group(0)):
            continue  # bare number (e.g. calc 25+17), not a time
        if h > 23 or mins > 59:
            continue
        hour, minute = h, mins
        if ap == "pm" and hour < 12:
            hour += 12
        elif ap == "am" and hour == 12:
            hour = 0
        elif not ap and hour <= 12:
            if any(w in low for w in ("shaam", "evening", "raat",
                                      "night", "dopahar",
                                      "afternoon")) and hour != 12:
                hour += 12
            elif hour == 12 and any(w in low for w in
                                    ("raat", "night")):
                hour = 0
        break
    if hour is None:
        return None
    if any(w in low for w in ("weekday", "hafta ke din",
                              "working day", "mon-fri",
                              "monday to friday", "peer se jumma")):
        return {"kind": "weekdays", "weekday": None,
                "hour": hour, "minute": minute}
    for name, wd in _DAYS.items():
        if re.search(rf"\b{name}\b", low):
            return {"kind": "weekly", "weekday": wd,
                    "hour": hour, "minute": minute}
    return {"kind": "daily", "weekday": None,
            "hour": hour, "minute": minute}


def schedule_label(sch: dict) -> str:
    t = f"{sch['hour']:02d}:{sch['minute']:02d}"
    if sch["kind"] == "daily":
        return f"roz {t}"
    if sch["kind"] == "weekdays":
        return f"weekdays (Mon-Fri) {t}"
    return f"har {_DAY_NAMES[sch['weekday']]} {t}"


def _slot_on(sch: dict, day: datetime) -> datetime | None:
    if sch["kind"] == "weekdays" and day.weekday() > 4:
        return None
    if sch["kind"] == "weekly" and day.weekday() != sch["weekday"]:
        return None
    return day.replace(hour=sch["hour"], minute=sch["minute"],
                       second=0, microsecond=0)


def next_run(sch: dict, now: datetime) -> datetime:
    for offset in range(0, 9):
        slot = _slot_on(sch, now + timedelta(days=offset))
        if slot and slot > now:
            return slot
    return now + timedelta(days=7)  # unreachable for valid kinds


def due_slot(sch: dict, now: datetime) -> datetime | None:
    """Most recent slot at/before now (today, else look back a
    week so a missed weekly slot is still caught once)."""
    for offset in range(0, 8):
        slot = _slot_on(sch, now - timedelta(days=offset))
        if slot and slot <= now:
            return slot
    return None


# -- create / manage -------------------------------------------------------------

def _kind_and_payload(text: str) -> tuple[str, str]:
    low = (text or "").lower()
    if "rundown" in low:
        return "rundown", ""
    if "chain" in low or ("note" in low and "mail" in low):
        return "chain", text
    if any(w in low for w in ("pulse", "check-in", "checkin",
                              "focus", "briefing", "aaj ka plan")):
        return "pulse", ""
    if any(w in low for w in ("remind", "yaad dilao", "yaad karana")):
        return "reminder", text
    return "reminder", text


def create_routine(session_memory, text: str,
                   now: datetime | None = None) -> str:
    now = now or datetime.now()
    sch = parse_schedule(text)
    if sch is None:
        return ("⏰ Routine ke liye waqt clear nahi mila — time "
                "lazmi bataein. Try karein: 'routine banao: roz "
                "subah 9 baje pulse check-in' ya 'routine banao: "
                "har jumma shaam 7 baje reminder report bhejni "
                "hai'.")
    kind, payload = _kind_and_payload(text)
    routines = load_routines(session_memory)
    name = {"pulse": "Pulse check-in", "chain": "Task Chain",
            "reminder": "Reminder",
            "rundown": "Morning Rundown"}[kind]
    record = {
        "id": (routines[-1]["id"] + 1) if routines else 1,
        "name": name, "kind": kind, "payload": (payload or "")[:300],
        "schedule": sch, "enabled": True,
        "created": now.strftime("%Y-%m-%d %H:%M"),
        "last_slot": None, "last_run": None, "runs": [],
    }
    routines.append(record)
    _save(session_memory, routines)
    _sg.audit(session_memory, "routine_created",
              f"routine #{record['id']} {kind} "
              f"{schedule_label(sch)}")
    nxt = next_run(sch, now)
    return (f"⏰ Routine #{record['id']} ban gayi — {name}, "
            f"{schedule_label(sch)}. Agli dafa: "
            f"{nxt.strftime('%A %d %b %H:%M')}.\n"
            f"Test ke liye abhi: 'routine {record['id']} chalao'. "
            "Nova band ho to slot miss nahi hoga — agle open par "
            "aik dafa catch-up chalegi, do dafa kabhi nahi."
            + ("\nChain ka Send step schedule par bhi pehle "
               "approval mangega — schedule approval ko bypass "
               "nahi karta." if kind == "chain" else ""))


def _find(routines: list[dict], text: str) -> dict | None:
    m = re.search(r"routine\s*#?(\d+)", (text or "").lower())
    if m:
        rid = int(m.group(1))
        return next((r for r in routines if r["id"] == rid), None)
    low = (text or "").lower()
    for r in routines:
        if r["name"].lower() in low:
            return r
    return routines[-1] if routines else None


def list_text(session_memory=None,
              now: datetime | None = None) -> str:
    now = now or datetime.now()
    routines = load_routines(session_memory)
    if not routines:
        return ("⏰ Abhi koi routine nahi. Try karein: 'routine "
                "banao: roz subah 9 baje pulse check-in'.")
    lines = [f"⏰ Nova Routines ({len(routines)}):"]
    for r in routines:
        state = "ON" if r["enabled"] else "PAUSED"
        nxt = (next_run(r["schedule"], now)
               .strftime("%a %d %b %H:%M") if r["enabled"] else "—")
        lines.append(f"#{r['id']} [{state}] {r['name']} — "
                     f"{schedule_label(r['schedule'])} · agli: "
                     f"{nxt} · runs: {len(r['runs'])}")
    return "\n".join(lines)


def _manage(session_memory, text: str, action: str) -> str:
    routines = load_routines(session_memory)
    r = _find(routines, text)
    if r is None:
        return list_text(session_memory)
    if action == "delete":
        routines = [x for x in routines if x["id"] != r["id"]]
        _save(session_memory, routines)
        _sg.audit(session_memory, "routine_deleted",
                  f"routine #{r['id']}")
        return f"⏰ Routine #{r['id']} ({r['name']}) delete ho gayi."
    r["enabled"] = action == "resume"
    _save(session_memory, routines)
    _sg.audit(session_memory, f"routine_{action}d",
              f"routine #{r['id']}")
    if action == "pause":
        return (f"⏸ Routine #{r['id']} ({r['name']}) pause — "
                f"'routine {r['id']} resume karo' se phir chalegi.")
    nxt = next_run(r["schedule"], datetime.now())
    return (f"▶ Routine #{r['id']} ({r['name']}) resume — agli: "
            f"{nxt.strftime('%A %d %b %H:%M')}.")


# -- execution -------------------------------------------------------------------

def _execute(session_memory, r: dict) -> str:
    if r["kind"] == "rundown":
        from . import morning_rundown as _mr
        return _mr.rundown_text(session_memory)
    if r["kind"] == "pulse":
        from . import context_engine as _ce
        return _ce.checkin_text(session_memory)
    if r["kind"] == "chain":
        from . import task_chains as _tc
        # force: slot guard already prevents double-runs; a new
        # slot is a legitimately new run of the same chain.
        return _tc.run_chain(session_memory, r["payload"],
                             force=True)
    return f"🔔 Reminder: {r['payload']}"


def _run_one(session_memory, routines, r, now, slot_key, caught):
    result = _execute(session_memory, r)
    r["last_slot"] = slot_key
    r["last_run"] = now.strftime("%Y-%m-%d %H:%M")
    r["runs"] = (r["runs"] + [{
        "at": r["last_run"], "slot": slot_key,
        "caught_up": caught,
        "result": result.splitlines()[0][:120] if result else "",
    }])[-10:]
    _save(session_memory, routines)
    _sg.audit(session_memory, "routine_run",
              f"routine #{r['id']} {r['kind']}"
              + (" (missed slot catch-up)" if caught else ""))
    head = (f"⏰ Routine #{r['id']} ({r['name']}, "
            f"{schedule_label(r['schedule'])})"
            + (" — miss hua slot, catch-up chala:" if caught
               else " chali:"))
    return head + "\n" + result


def run_now(session_memory, text: str,
            now: datetime | None = None) -> str:
    now = now or datetime.now()
    routines = load_routines(session_memory)
    r = _find(routines, text)
    if r is None:
        return list_text(session_memory, now)
    # Manual test does not consume today's slot.
    return _run_one(session_memory, routines, r, now,
                    r.get("last_slot"), caught=False)


def run_due(session_memory=None,
            now: datetime | None = None) -> str:
    """Run every enabled routine whose latest slot passed and has
    not run for that slot. '' when nothing is due."""
    now = now or datetime.now()
    routines = load_routines(session_memory)
    out = []
    for r in routines:
        if not r["enabled"]:
            continue
        slot = due_slot(r["schedule"], now)
        if slot is None:
            continue
        key = slot.strftime("%Y-%m-%d %H:%M")
        if r.get("last_slot") == key:
            continue
        if r.get("last_slot") is None and \
                r["created"] >= key:
            continue  # created after slot: first run is next slot
        caught = (now - slot) > timedelta(minutes=30)
        out.append(_run_one(session_memory, routines, r, now,
                            key, caught))
    return "\n\n".join(out)


def due_text(session_memory=None,
             now: datetime | None = None) -> str:
    result = run_due(session_memory, now)
    if result:
        return result
    return ("⏰ Koi routine due nahi hai abhi.\n"
            + list_text(session_memory, now))


def history_text(session_memory=None) -> str:
    routines = load_routines(session_memory)
    rows = []
    for r in routines:
        for run in r["runs"]:
            rows.append((run["at"], r, run))
    if not rows:
        return "⏰ Routine history khaali hai — abhi koi run nahi hua."
    lines = ["⏰ Routine history (aakhri 5 runs):"]
    for at, r, run in sorted(rows, reverse=True)[:5]:
        lines.append(f"#{r['id']} {r['name']} — {at}"
                     + (" (catch-up)" if run["caught_up"] else "")
                     + f": {run['result']}")
    return "\n".join(lines)


def run(parameters: dict, player=None, session_memory=None) -> str:
    params = parameters or {}
    action = str(params.get("action") or "list").strip().lower()
    text = str(params.get("text") or "")
    if action == "create":
        return create_routine(session_memory, text)
    if action == "list":
        return list_text(session_memory)
    if action == "run_now":
        result = run_now(session_memory, text)
    elif action in ("pause", "resume", "delete"):
        return _manage(session_memory, text, action)
    elif action == "due":
        result = due_text(session_memory)
    elif action == "history":
        return history_text(session_memory)
    else:
        return ("Routine action bataein: create, list, run_now, "
                "pause, resume, delete, due ya history.")
    agent = (session_memory or {}).get("agent")
    hook = getattr(agent, "on_demo_desktop", None)
    if hook is not None:
        try:
            hook(_cc.load_state(session_memory))
        except Exception:
            pass
    return result
