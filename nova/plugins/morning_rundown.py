"""Morning Rundown — one tailored start-of-day rundown, quiet
unless it counts (Day 20, 2026-12-30).

Research basis (verified live 2026-12-30): Google's Gemini agent
(blog.google, 14 Dec 2026) posts a tailored morning rundown —
top priorities, clashes, key updates — then stays quiet unless
something is worth the nudge, with approval before consequential
actions. Claude Duet / ChatGPT Dots follow the same shape.

Nova's own version, from records Nova already keeps locally:
  * Urgent pehle: pending Safety Guard approval, Agent Inbox
    Needs Input sawal, overdue tasks — ye teen hi interrupt
    ke laiq hain.
  * Aaj ka focus: Pulse Top-3 (ranked, wajah ke saath).
  * Chal raha hai: Inbox Working kaam + queue.
  * Agla scheduled: enabled routines ki agli 3 runs asal
    next_run se.
  * Quiet check: urgent kuch na ho to nudge khaali — Nova
    khamosh rehti hai, noise nahi bhejti.
  * Routine kind "rundown": "routine banao: roz subah 8 baje
    morning rundown" schedule par bhi chalti hai; missed slot
    catch-up routines engine ka hi rule hai.

Honest layer: sirf maujooda local records parhti hai — koi naya
data collect nahi, inbox/calendar cloud claim nahi. Rundown
khud kuch send/delete/pay nahi karti; pending approval ka faisla
hamesha user ka hai.
"""

from __future__ import annotations

from datetime import datetime

PLUGIN = {
    "name": "morning_rundown",
    "description": (
        "Nova Morning Rundown: one start-of-day rundown from "
        "local records — urgent first (pending approval, inbox "
        "needs-input, overdue), Pulse Top-3 focus, working "
        "tasks, next scheduled routines; quiet check stays "
        "silent when nothing is urgent. Actions: rundown | "
        "quiet_check | status."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": "rundown | quiet_check | status",
                "enum": ["rundown", "quiet_check", "status"],
            },
        },
        "required": ["action"],
    },
    "tier": "core",
    "brief": "Morning rundown: urgent pehle, focus, agla "
             "scheduled — urgent na ho to khamosh.",
}


def _safe(fn, default):
    try:
        return fn()
    except Exception:
        return default


def collect(session_memory=None, now: datetime | None = None) -> dict:
    """Assemble the rundown facts. Har source fail-safe hai —
    aik record kharab ho to baaki rundown phir bhi banti hai."""
    now = now or datetime.now()
    from . import agent_inbox, proactive_pulse, routines, safety_guard

    pulse = _safe(lambda: proactive_pulse.scan(session_memory, now),
                  {"ranked": [], "overdue": [], "due_today": [],
                   "focus": [], "snoozed": []})
    pending = _safe(lambda: safety_guard.pending(session_memory),
                    None)
    inbox = _safe(lambda: agent_inbox._load(session_memory),
                  {"tasks": []})
    tasks = inbox.get("tasks") or []
    needs = [t for t in tasks if t.get("status") == "needs_input"]
    working = [t for t in tasks if t.get("status") == "working"]

    upcoming = []
    for r in _safe(lambda: routines.load_routines(session_memory),
                   []):
        if not r.get("enabled"):
            continue
        nxt = _safe(lambda r=r: routines.next_run(r["schedule"],
                                                  now), None)
        if nxt is not None:
            upcoming.append((nxt, r))
    upcoming.sort(key=lambda pair: pair[0])

    urgent = (1 if pending else 0) + len(needs) \
        + len(pulse["overdue"])
    return {"now": now, "pulse": pulse, "pending": pending,
            "needs": needs, "working": working,
            "upcoming": upcoming[:3], "urgent": urgent}


def rundown_text(session_memory=None,
                 now: datetime | None = None) -> str:
    data = collect(session_memory, now)
    now, pulse = data["now"], data["pulse"]
    lines = [f"🌅 Nova Morning Rundown — "
             f"{now.strftime('%A, %d %B %H:%M')}"]
    if data["urgent"]:
        lines.append(f"🔴 Urgent ({data['urgent']}) — pehle ye:")
        if data["pending"]:
            text = str(data["pending"].get("text") or "")[:120]
            lines.append(f"  • Approval pending: {text} — "
                         "'approve karo' ya 'nahi karo'")
        for t in data["needs"][:3]:
            q = str(t.get("question") or "")[:100]
            lines.append(f"  • Inbox #{t.get('id')} jawab chahiye"
                         + (f": {q}" if q else "")
                         + f" — 'inbox {t.get('id')} jawab 1'")
        for r in pulse["overdue"][:3]:
            lines.append(f"  • Overdue: [{r['id']}] {r['title']}"
                         + (f" (due {r['due']})" if r["due"]
                            else ""))
    else:
        lines.append("🟢 Koi urgent cheez nahi — approval, "
                     "sawal, overdue sab saaf.")
    if pulse["focus"]:
        lines.append("🎯 Aaj ka focus (Top 3):")
        for i, r in enumerate(pulse["focus"], 1):
            why = ", ".join(r["reasons"]) or "open task"
            lines.append(f"  {i}. [{r['id']}] {r['title']} — {why}")
        if pulse["due_today"]:
            lines.append(f"📌 Aaj due: {len(pulse['due_today'])} "
                         "task")
    else:
        lines.append("🎯 Focus list khaali hai — koi open task "
                     "nahi.")
    if data["working"]:
        lines.append(f"⚙️ Chal raha hai ({len(data['working'])}):")
        for t in data["working"][:3]:
            queue = t.get("queue") or []
            lines.append(f"  • #{t.get('id')} {t.get('title')}"
                         + (f" (+{len(queue)} queue mein)"
                            if queue else ""))
    if data["upcoming"]:
        lines.append("⏰ Agla scheduled:")
        for nxt, r in data["upcoming"]:
            lines.append(f"  • {nxt.strftime('%a %d %b %H:%M')} — "
                         f"#{r.get('id')} {r.get('name')}")
    else:
        lines.append("⏰ Koi routine scheduled nahi — 'routine "
                     "banao: roz subah 8 baje morning rundown'.")
    return "\n".join(lines)


def nudge_text(session_memory=None,
               now: datetime | None = None) -> str:
    """Quiet-unless-it-counts: urgent na ho to khaali string —
    caller kuch nahi bhejta. Urgent ho to aik short nudge."""
    data = collect(session_memory, now)
    if not data["urgent"]:
        return ""
    bits = []
    if data["pending"]:
        bits.append("1 approval pending")
    if data["needs"]:
        bits.append(f"{len(data['needs'])} inbox sawal")
    if data["pulse"]["overdue"]:
        bits.append(f"{len(data['pulse']['overdue'])} overdue")
    return ("🔔 Nova nudge: " + ", ".join(bits)
            + " — 'morning rundown' bol kar tafseel dekhein.")


def run(parameters: dict, player=None, session_memory=None) -> str:
    action = str((parameters or {}).get("action")
                 or "rundown").strip().lower()
    try:
        if action == "quiet_check":
            nudge = nudge_text(session_memory)
            return nudge or ("🟢 Quiet check: koi urgent cheez "
                             "nahi, Nova khamosh rahegi.")
        if action == "status":
            data = collect(session_memory)
            return (f"🌅 Morning Rundown on hai — urgent "
                    f"{data['urgent']}, focus "
                    f"{len(data['pulse']['focus'])}, working "
                    f"{len(data['working'])}, scheduled "
                    f"{len(data['upcoming'])}. 'morning rundown' "
                    "bol kar poori rundown dekhein.")
        return rundown_text(session_memory)
    except Exception as exc:  # plugin kabhi raise nahi karta
        return f"Morning rundown nahi ban saki: {exc}"
