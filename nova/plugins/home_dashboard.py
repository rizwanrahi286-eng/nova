"""Home Dashboard — ek nazar mein poora din (Day 25, 2026-12-31).

Khayal: local-first assistant ki home screen jahan subah khulte
hi greeting, aaj ka agenda, background mein chal raha kaam aur
urgent cheezein ek saath dikhein — alag alag command na chalani
pare. Nova ka apna code, kisi aur ka design/code copy nahi.

Morning Rundown (Day 20) se farq: rundown text report hai;
Home Dashboard screen hai — greeting + agenda timeline +
background activity panel + urgent strip, GUI board ke saath.
Saath mein Notes Summary + Follow-up Flagger: lambi notes do,
Nova khulasa aur follow-up wali lines alag nikaal kar deti hai
(extractive, local — koi cloud claim nahi, model ho to us se
behtar khulasa, na ho to bhi kaam karta hai).

Honest layer: sirf maujooda local records (routines, tasks,
inbox, team board, pending approval). Mausam sirf tab jab user
sheher de ya config mein ho — andaza kabhi nahi. Dashboard
khud kuch send/delete/pay nahi karti.
"""

from __future__ import annotations

import re
from datetime import datetime

PLUGIN = {
    "name": "home_dashboard",
    "description": (
        "Nova Home Dashboard: one-glance home screen — greeting, "
        "today's agenda timeline, background activity panel, "
        "urgent strip; plus notes summary with follow-up "
        "flagging from pasted notes (local, extractive). "
        "Actions: dashboard | notes_summary | status."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": "dashboard | notes_summary | status",
                "enum": ["dashboard", "notes_summary", "status"],
            },
            "text": {
                "type": "STRING",
                "description": "Notes text for notes_summary",
            },
        },
        "required": ["action"],
    },
    "tier": "core",
    "brief": "Home dashboard: greeting, agenda, background "
             "kaam, urgent — ek nazar mein. Notes summary + "
             "follow-up flag bhi.",
}

_FOLLOW_WORDS = (
    "follow up", "follow-up", "followup", "call kar", "call kr",
    "phone kar", "bhejna", "bhej dena", "send kar", "pending",
    "baaki", "baki", "reh gaya", "kal ", "tomorrow", "reminder",
    "yaad dilana", "confirm kar", "jawab dena", "reply kar",
    "check kar", "dekhna hai", "karna hai", "lena hai",
    "daina hai", "dena hai", "milna hai",
    "deadline", "due", "urgent", "zaroori",
)


def _safe(fn, default):
    try:
        return fn()
    except Exception:
        return default


def greeting(now: datetime | None = None) -> str:
    now = now or datetime.now()
    h = now.hour
    if h < 5:
        return "Raat ka salaam"
    if h < 12:
        return "Subah bakhair"
    if h < 17:
        return "Dopahar bakhair"
    if h < 21:
        return "Shaam bakhair"
    return "Raat bakhair"


def dashboard_data(session_memory=None,
                   now: datetime | None = None) -> dict:
    """Home screen ka saara data ek dict mein — GUI board aur
    text dono isi se bante hain, taake dono hamesha ek jaise
    sach dikhayein."""
    now = now or datetime.now()
    from . import morning_rundown, persona_hub

    base = _safe(lambda: morning_rundown.collect(session_memory, now),
                 {"pulse": {"focus": [], "overdue": [],
                            "due_today": []},
                  "pending": None, "needs": [], "working": [],
                  "upcoming": [], "urgent": 0})
    team = _safe(lambda: persona_hub.team_board_data(session_memory),
                 {"cards": [], "decision_pending": False})
    activity = []
    for t in base["working"][:4]:
        queue = t.get("queue") or []
        activity.append({
            "label": f"Inbox #{t.get('id')} {t.get('title') or ''}",
            "state": "working",
            "detail": (f"+{len(queue)} queue mein" if queue
                       else "chal raha hai")})
    for c in team["cards"]:
        if c.get("state") in ("working", "faisla_chahiye"):
            activity.append({
                "label": f"Team: {c.get('name')}",
                "state": c.get("state"),
                "detail": str(c.get("summary") or "")[:70]})
    agenda = []
    for nxt, r in base["upcoming"]:
        agenda.append({"when": nxt.strftime("%a %d %b %H:%M"),
                       "title": f"Routine: {r.get('name')}"})
    for t in base["pulse"]["due_today"][:4]:
        agenda.append({"when": "Aaj due",
                       "title": f"[{t['id']}] {t['title']}"})
    return {
        "greeting": greeting(now),
        "date_line": now.strftime("%A, %d %B %Y — %H:%M"),
        "urgent": base["urgent"],
        "pending_approval": bool(base["pending"]),
        "needs_input": len(base["needs"]),
        "overdue": len(base["pulse"]["overdue"]),
        "focus": [{"id": r["id"], "title": r["title"],
                   "why": ", ".join(r["reasons"]) or "open task"}
                  for r in base["pulse"]["focus"]],
        "agenda": agenda[:6],
        "activity": activity[:6],
        "team_decision_pending": bool(team["decision_pending"]),
    }


def dashboard_text(session_memory=None,
                   now: datetime | None = None) -> str:
    d = dashboard_data(session_memory, now)
    lines = [f"🏠 Nova Home — {d['greeting']}!",
             f"📅 {d['date_line']}"]
    if d["urgent"]:
        bits = []
        if d["pending_approval"]:
            bits.append("1 approval pending")
        if d["needs_input"]:
            bits.append(f"{d['needs_input']} inbox sawal")
        if d["overdue"]:
            bits.append(f"{d['overdue']} overdue")
        lines.append("🔴 Urgent: " + ", ".join(bits)
                     + " — 'morning rundown' se tafseel.")
    else:
        lines.append("🟢 Urgent kuch nahi — din saaf shuru.")
    if d["team_decision_pending"]:
        lines.append("🟠 Team ka faisla pending hai — "
                     "'team dikhao', phir 'team approve/reject'.")
    if d["focus"]:
        lines.append("🎯 Aaj ka focus:")
        for i, f in enumerate(d["focus"], 1):
            lines.append(f"  {i}. [{f['id']}] {f['title']} — {f['why']}")
    if d["agenda"]:
        lines.append("🗓️ Agenda:")
        for a in d["agenda"]:
            lines.append(f"  • {a['when']} — {a['title']}")
    else:
        lines.append("🗓️ Agenda khaali — koi routine/due task nahi.")
    if d["activity"]:
        lines.append("⚙️ Background mein chal raha hai:")
        for a in d["activity"]:
            lines.append(f"  • {a['label']} — {a['detail']}")
    else:
        lines.append("⚙️ Background khaali — koi kaam nahi chal raha.")
    lines.append("Notes ka khulasa chahiye to: "
                 "'notes summary: <apni notes>'")
    return "\n".join(lines)


def _sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?۔])\s+|\n+", text or "")
    return [p.strip(" -•\t") for p in parts if len(p.strip()) > 3]


def notes_summary(text: str, session_memory=None) -> str:
    """Extractive khulasa + follow-up lines. Model available ho
    to khulasa us se, warna pehli ahem lines — follow-up flag
    hamesha local keyword scan se, taake koi line chhoote nahi."""
    text = (text or "").strip()
    if len(text) < 20:
        return ("Notes bohat chhoti hain — poori notes dein: "
                "'notes summary: <notes>'")
    sents = _sentences(text)
    follow = [s for s in sents
              if any(w in s.lower() for w in _FOLLOW_WORDS)]
    summary = ""
    model = (session_memory or {}).get("model")
    if callable(model):
        summary = _safe(lambda: model(
            "In notes ka 3 line ka khulasa Roman Urdu mein do, "
            "sirf notes ki baat, kuch apni taraf se nahi:\n\n"
            + text[:4000]) or "", "")
    if not summary:
        picked = []
        for s in sents:
            if s not in follow and len(picked) < 3:
                picked.append(s)
        summary = " ".join(picked) or sents[0]
    lines = ["📝 Notes Summary:", summary.strip()]
    if follow:
        lines.append(f"🚩 Follow-up ({len(follow)}) — ye bhoolna nahi:")
        for s in follow[:8]:
            lines.append(f"  • {s[:140]}")
    else:
        lines.append("🚩 Follow-up: koi line flag nahi hui — "
                     "notes mein pending kaam nazar nahi aaya.")
    return "\n".join(lines)


def run(parameters: dict, player=None, session_memory=None) -> str:
    params = parameters or {}
    action = str(params.get("action") or "dashboard").strip().lower()
    try:
        if action == "notes_summary":
            return notes_summary(str(params.get("text") or ""),
                                 session_memory)
        if action == "status":
            d = dashboard_data(session_memory)
            return (f"🏠 Home Dashboard on hai — urgent {d['urgent']}, "
                    f"focus {len(d['focus'])}, agenda "
                    f"{len(d['agenda'])}, background "
                    f"{len(d['activity'])}. 'home dashboard' bol "
                    "kar screen dekhein.")
        return dashboard_text(session_memory)
    except Exception as exc:  # plugin kabhi raise nahi karta
        return f"Home dashboard nahi ban saka: {exc}"
