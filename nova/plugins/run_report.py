"""Nova Run Report — aik unified report, sab local records se
(Day 14, 2026-12-25).

Research basis (Dec 2026, verified): Claude Duet morning brief,
ChatGPT/Claude/Gemini scheduled tasks ke past-runs pages, Grok
routines suggest karta hai khud set nahi karta. Nova ke paas
routines (Day 9), event triggers (Day 11), template automations
(Day 13) aur safety audit timeline (Day 5) sab hai — lekin aik
unified report nahi thi. Ye plugin wahi gap bharta hai: koi naya
data collect nahi hota, sirf jo local files mein pehle se record
hai (routines.json, event_triggers.json, template_automations
.json, audit_log.jsonl, pending_approval.json) woh aik jagah
jama karke dikhata hai. Ideas only — Nova's own clean build.

Report mein:
  * Summary pehle: total runs (routines / triggers / template
    automations alag alag), catch-up kitne, approval manga /
    approve / reject / stop kitne (safety audit se).
  * Phir period ke runs time order mein (cap 10 lines, zyada
    hon to "+N aur").
  * Pending approval ho to saaf dikhta hai (redacted).
  * Agla scheduled: active routines + schedule template
    automations ki asal next-run (routines.next_run helper se);
    event watches ka koi fixed time nahi hota, woh count ke
    saath alag likha jata hai — guess kabhi nahi.
  * Khaali period: honest "is period mein koi run record nahi"
    + active automations count. Fake numbers kabhi nahi.
  * Secrets: har detail safety_guard.redact se guzarti hai.

Commands (English + Roman Urdu):
  "nova report" / "run report" / "report dikhao" (default aaj)
  "aaj ki report" / "today report"
  "kal ki report" / "yesterday report"
  "haftay ki report" / "weekly report" (aakhri 7 din)
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta

from . import event_triggers as _et
from . import keyword_watch as _kw
from . import routines as _rt
from . import safety_guard as _sg
from . import template_automations as _ta

PLUGIN = {
    "name": "run_report",
    "description": (
        "Nova Run Report: one unified local report of what Nova "
        "actually ran — routine runs, event trigger fires, "
        "template automation runs (catch-ups labelled) and Safety "
        "Guard approval decisions (asked/approved/rejected/stop), "
        "plus any pending approval and the next scheduled runs. "
        "Periods: today (aaj), yesterday (kal), week (hafta, "
        "last 7 days). Reads only existing local records, "
        "collects nothing new, secrets redacted, empty period "
        "reported honestly. Actions: report | today | yesterday "
        "| week."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": "report | today | yesterday | week",
                "enum": ["report", "today", "yesterday", "week"],
            },
            "text": {"type": "STRING",
                     "description": "Report command in plain words "
                                    "(period is read from it)"},
        },
        "required": ["action"],
    },
    "tier": "core",
    "brief": "Run Report: aaj/kal/haftay ke sab runs, approvals "
             "aur agla scheduled — aik report, sirf local record.",
}

_MAX_ROWS = 10
_REPORT_RE = re.compile(
    r"^(?:hey\s+|nova\s+)?"
    r"(?:aaj ki|kal ki|haftay ki|hafte ki|weekly|today'?s?|"
    r"yesterday'?s?|run)?\s*report"
    r"(?:\s+(?:dikhao|dikha do|batao|please|karo))?$")


def looks_like_report(text: str) -> bool:
    """True sirf chhoti report commands par ('aaj ki report',
    'nova report', 'report dikhao'...). Lambi commands jin mein
    'report' sirf payload hai ('routine banao: ... reminder
    weekly report', 'template report roz ...') kabhi hijack
    nahi hoti — woh apni jagah (routines/templates) chalti hain,
    aur 'routine history' / 'nova timeline' / 'template
    automations history' bhi is pattern se bahar hain."""
    low = re.sub(r"\s+", " ", (text or "").strip().lower())
    low = low.strip(" .!?")
    return bool(_REPORT_RE.match(low))


def parse_period(text: str = "", action: str = "") -> str:
    """'today' | 'yesterday' | 'week' — action jeet-ta hai,
    warna text ke alfaaz (kal/hafta/aaj), default aaj."""
    action = (action or "").strip().lower()
    if action in ("today", "yesterday", "week"):
        return action
    low = (text or "").lower()
    if any(w in low for w in ("kal", "yesterday")):
        return "yesterday"
    if any(w in low for w in ("hafta", "hafte", "week")):
        return "week"
    return "today"


def _window(period: str, now: datetime):
    """(start, end, label) — end exclusive."""
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    if period == "yesterday":
        start = today - timedelta(days=1)
        return start, today, f"kal ({start.strftime('%d %b %Y')})"
    if period == "week":
        start = today - timedelta(days=6)
        return (start, today + timedelta(days=1),
                f"hafta — aakhri 7 din ({start.strftime('%d %b')} "
                f"– {today.strftime('%d %b %Y')})")
    return (today, today + timedelta(days=1),
            f"aaj ({today.strftime('%d %b %Y')})")


def _parse_at(value) -> datetime | None:
    text = str(value or "").strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def _in(at: datetime | None, start: datetime, end: datetime) -> bool:
    return at is not None and start <= at < end


def _clean(text, limit: int = 90) -> str:
    return _sg.redact(str(text or "")).strip()[:limit]


def report_text(session_memory=None, period: str = "today",
                now: datetime | None = None) -> str:
    now = now or datetime.now()
    period = parse_period("", period) if period != "report" \
        else "today"
    start, end, label = _window(period, now)

    routines = _rt.load_routines(session_memory)
    triggers = _et.load_triggers(session_memory)
    kwatches = _kw.load_watches(session_memory)
    automations = _ta.load_automations(session_memory)

    rows: list[tuple[datetime, str]] = []
    counts = {"routine": 0, "trigger": 0, "automation": 0}
    catchups = 0
    for r in routines:
        for run in r.get("runs") or []:
            at = _parse_at(run.get("at"))
            if not _in(at, start, end):
                continue
            counts["routine"] += 1
            caught = bool(run.get("caught_up"))
            catchups += 1 if caught else 0
            rows.append((at,
                         f"⏰ {at.strftime('%d %b %H:%M')} Routine "
                         f"#{r.get('id')} {r.get('name', '')}"
                         + (" (catch-up)" if caught else "")
                         + (f": {_clean(run.get('result'))}"
                            if run.get("result") else "")))
    for t in triggers:
        for fire in t.get("fires") or []:
            at = _parse_at(fire.get("at"))
            if not _in(at, start, end):
                continue
            counts["trigger"] += 1
            changes = "; ".join(_clean(c, 60) for c in
                                (fire.get("changes") or [])[:3])
            rows.append((at,
                         f"👀 {at.strftime('%d %b %H:%M')} Trigger "
                         f"#{t.get('id')} {t.get('name', '')} fire "
                         "hua"
                         + (f" — {changes}" if changes else "")
                         + (f": {_clean(fire.get('result'))}"
                            if fire.get("result") else "")))
    for w in kwatches:
        for fire in w.get("fires") or []:
            at = _parse_at(fire.get("at"))
            if not _in(at, start, end):
                continue
            counts["trigger"] += 1
            rows.append((at,
                         f"🔎 {at.strftime('%d %b %H:%M')} Keyword "
                         f"watch #{w.get('id')} "
                         f"'{_clean(w.get('keyword'), 40)}' "
                         f"+{fire.get('new_hits', 0)} naye"
                         + (f": {_clean(fire.get('result'))}"
                            if fire.get("result") else "")))
    for a in automations:
        for run in a.get("runs") or []:
            at = _parse_at(run.get("at"))
            if not _in(at, start, end):
                continue
            counts["automation"] += 1
            caught = bool(run.get("caught_up"))
            catchups += 1 if caught else 0
            rows.append((at,
                         f"🤖 {at.strftime('%d %b %H:%M')} Template "
                         f"automation #{a.get('id')} "
                         f"'{a.get('template', '')}'"
                         + (" (catch-up)" if caught else "")
                         + (f": {_clean(run.get('result'))}"
                            if run.get("result") else "")))
    rows.sort(key=lambda row: row[0])
    total = sum(counts.values())

    # Safety audit decisions is period mein (detail redacted pehle
    # se hai; counts sirf event type se bante hain).
    asked = approved = rejected = stopped = 0
    for entry in _sg.timeline(session_memory, limit=100000):
        if not _in(_parse_at(entry.get("ts")), start, end):
            continue
        event = entry.get("event", "")
        # Sirf approval_asked gina jata hai: demo pause par
        # demo_paused_approval bhi usi aik pause ki annotation
        # hai — dono ginne se aik pause do dafa gin jayega.
        if event == "approval_asked":
            asked += 1
        elif event == "approved":
            approved += 1
        elif event == "rejected":
            rejected += 1
        elif event == "stopped":
            stopped += 1

    active_routines = [r for r in routines if r.get("enabled")]
    active_triggers = ([t for t in triggers if t.get("enabled")]
                       + [w for w in kwatches if w.get("enabled")])
    active_autos = [a for a in automations if a.get("enabled")]
    active_total = (len(active_routines) + len(active_triggers)
                    + len(active_autos))

    lines = [f"📋 Nova Run Report — {label}",
             f"Summary: total runs {total} (routines "
             f"{counts['routine']}, triggers {counts['trigger']}, "
             f"template automations {counts['automation']}) · "
             f"catch-up {catchups} · approval par ruke {asked} "
             f"(approve {approved}, reject {rejected}) · "
             f"stop {stopped}"]

    pend = _sg.pending(session_memory)
    if pend:
        lines.append(
            f"⏸ Approval pending hai: “{_clean(pend.get('text'))}”"
            + (f" ({pend.get('category')})"
               if pend.get("category") else "")
            + " — 'approve karo' ya 'nahi karo' bolein, tab tak "
              "ye kaam ruka hai.")

    if rows:
        lines.append("Runs (time order mein):")
        lines.extend(line for _at, line in rows[:_MAX_ROWS])
        extra = len(rows) - _MAX_ROWS
        if extra > 0:
            lines.append(
                f"+{extra} aur runs is period mein — poori "
                "history ke liye 'routine history', 'template "
                "automations history' ya 'nova timeline' dekhein.")
    else:
        lines.append(
            "Is period mein koi run record nahi hai — routines, "
            "triggers aur template automations mein se kuch nahi "
            f"chala. Active automations abhi {active_total} hain "
            f"(routines {len(active_routines)}, triggers "
            f"{len(active_triggers)}, template automations "
            f"{len(active_autos)}).")

    # Agla scheduled: asal next-run helper se, guess nahi. Event
    # watches ka fixed time nahi hota — count alag likha hai.
    upcoming: list[tuple[datetime, str]] = []
    for r in active_routines:
        try:
            nxt = _rt.next_run(r["schedule"], now)
            upcoming.append((nxt, f"Routine #{r.get('id')} "
                                  f"{r.get('name', '')} — "
                                  f"{nxt.strftime('%a %d %b %H:%M')} "
                                  f"({_rt.schedule_label(r['schedule'])})"))
        except Exception:
            continue
    for a in active_autos:
        if a.get("kind") != "schedule":
            continue
        try:
            nxt = _rt.next_run(a["schedule"], now)
            upcoming.append((nxt, f"Template automation "
                                  f"#{a.get('id')} "
                                  f"'{a.get('template', '')}' — "
                                  f"{nxt.strftime('%a %d %b %H:%M')} "
                                  f"({_rt.schedule_label(a['schedule'])})"))
        except Exception:
            continue
    upcoming.sort(key=lambda row: row[0])
    event_watches = (len(active_triggers)
                     + sum(1 for a in active_autos
                           if a.get("kind") == "event"))
    if upcoming:
        lines.append("Agla scheduled:")
        lines.extend(f"• {text}" for _at, text in upcoming[:3])
        if len(upcoming) > 3:
            lines.append(f"• +{len(upcoming) - 3} aur scheduled "
                         "active hain.")
    else:
        lines.append("Agla scheduled: koi schedule active nahi "
                     "hai abhi.")
    if event_watches:
        lines.append(f"Event watch active: {event_watches} "
                     "(file/folder change par fire hoga — in ka "
                     "fixed time nahi hota).")
    lines.append("Ye report sirf local records se bani hai — "
                 "koi naya data collect nahi hua.")
    return "\n".join(lines)


def run(parameters: dict, player=None, session_memory=None) -> str:
    params = parameters or {}
    action = str(params.get("action") or "report").strip().lower()
    if action not in ("report", "today", "yesterday", "week"):
        return ("Report action bataein: report, today, "
                "yesterday ya week.")
    period = parse_period(str(params.get("text") or ""), action)
    return report_text(session_memory, period)
