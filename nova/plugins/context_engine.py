"""Context Engine — Nova actually USES what it knows (Day 3, 2026-12-14).

Research basis (Dec 2026): proactive agents went mainstream —
Claude Duet left preview 2026-12-10 (daily brief, fewer check-ins),
ChatGPT Dots rolled to Plus, Gemini 4 Live voice at 0.39s. Their edge
is not just memory or alerts alone: it is CONTEXT — the right facts
and today's priorities inside every reply, without being asked.

Nova Day 1 = Pulse (what needs attention). Day 2 = Smart Memory
(what Nova learned). Day 3 joins them: every text answer and every
Live voice session now carries a compact, honest context block —
date/time, learned facts (query-relevant first, capped), today's
Top-3 focus, overdue count — with rules: use naturally, never recite
the list unasked, never invent beyond it. Plus a wake check-in:
"Nova check-in" greets by time of day and gives the day's focus.

Everything is local and deterministic. No facts = the block says so;
no tasks = the check-in says the day is clear. Nothing invented.
"""

from __future__ import annotations

from datetime import datetime

PLUGIN = {
    "name": "context_engine",
    "description": (
        "Nova's context brain: joins Smart Memory facts + Pulse "
        "Top-3 focus + date/time into every reply and voice session, "
        "and gives a wake check-in ('Nova check-in', 'din shuru "
        "karen', 'aaj ka plan'). Actions: checkin | context | status."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": "checkin | context | status",
                "enum": ["checkin", "context", "status"],
            },
            "query": {"type": "STRING",
                      "description": "Optional topic to rank facts by"},
        },
        "required": ["action"],
    },
    "tier": "core",
    "brief": "Context in every reply: memory + focus + time; wake check-in.",
}

_MAX_FACTS = 12


def _part_of_day(now: datetime) -> tuple[str, str]:
    """(key, Roman Urdu greeting) for the local hour."""
    h = now.hour
    if h < 5:
        return "night", "Raat kaafi ho gayi hai"
    if h < 12:
        return "morning", "Subah bakhair"
    if h < 17:
        return "afternoon", "Assalam-o-Alaikum"
    if h < 21:
        return "evening", "Shaam bakhair"
    return "night", "Assalam-o-Alaikum"


def _ranked_facts(session_memory, query: str = "") -> list[dict]:
    """Learned facts, query-relevant first, then most recent; capped.
    Secrets can never be here — Smart Memory refuses them at learn."""
    from . import memory_profile, smart_memory
    muted = memory_profile.muted_ids(session_memory)
    rows = [r for r in smart_memory._load(session_memory)
            if r.get("fact") and r.get("category") != "secret"
            and r.get("id") not in muted]  # muted = zikr mat karo
    words = [w for w in (query or "").lower().split() if len(w) > 2]

    def score(row):
        fact = row["fact"].lower()
        return sum(1 for w in words if w in fact)

    rows.sort(key=lambda r: (score(r), r.get("learned_at", "")),
              reverse=True)
    return rows[:_MAX_FACTS]


def build_context(session_memory=None, now: datetime | None = None,
                  query: str = "") -> dict:
    """The real context snapshot: time, facts, focus, counts."""
    from . import proactive_pulse
    now = now or datetime.now()
    facts = _ranked_facts(session_memory, query)
    try:
        scan = proactive_pulse.scan(session_memory, now)
    except Exception:
        scan = {"ranked": [], "focus": [], "overdue": [],
                "due_today": [], "snoozed": []}
    part, greeting = _part_of_day(now)
    return {
        "at": now.strftime("%Y-%m-%d %H:%M"),
        "weekday": now.strftime("%A"),
        "part_of_day": part,
        "greeting": greeting,
        "facts": [r["fact"] for r in facts],
        "focus": scan["focus"],
        "open": len(scan["ranked"]),
        "overdue": len(scan["overdue"]),
        "due_today": len(scan["due_today"]),
        "snoozed": len(scan["snoozed"]),
    }


def context_instruction(session_memory=None,
                        now: datetime | None = None,
                        query: str = "") -> str:
    """Compact system-prompt block for text model + Live voice."""
    ctx = build_context(session_memory, now, query)
    lines = [
        f"Current local date/time: {ctx['weekday']} {ctx['at']} "
        f"({ctx['part_of_day']}).",
    ]
    if ctx["facts"]:
        lines.append("Known facts about the user (learned locally, "
                     "use naturally, do not recite unasked): "
                     + "; ".join(ctx["facts"]) + ".")
    else:
        lines.append("No personal facts learned yet — do not pretend "
                     "to know the user.")
    if ctx["focus"]:
        focus = "; ".join(
            f"{i + 1}. {t['title']}"
            + (f" ({', '.join(t['reasons'])})" if t["reasons"] else "")
            for i, t in enumerate(ctx["focus"]))
        lines.append(f"Today's top focus from the user's real tasks: "
                     f"{focus}. Open tasks: {ctx['open']}, overdue: "
                     f"{ctx['overdue']}, due today: {ctx['due_today']}.")
    else:
        lines.append("No open tasks right now — the day is clear; "
                     "do not invent tasks or deadlines.")
    lines.append("Never invent facts, tasks or deadlines beyond this "
                 "context. If something is not here, say you do not "
                 "know yet.")
    return " ".join(lines)


def checkin_text(session_memory=None,
                 now: datetime | None = None) -> str:
    """Wake check-in: time-aware greeting + real focus, Roman Urdu."""
    now = now or datetime.now()
    ctx = build_context(session_memory, now)
    lines = [f"{ctx['greeting']}! Nova hazir hai — "
             f"{ctx['weekday']} {ctx['at']}."]
    if ctx["focus"]:
        lines.append("Aaj ka focus:")
        for i, task in enumerate(ctx["focus"], 1):
            why = f" — {', '.join(task['reasons'])}" if task["reasons"] else ""
            lines.append(f"{i}. {task['title']}{why}")
        if ctx["overdue"]:
            lines.append(f"⚠ {ctx['overdue']} kaam overdue hai — "
                         "pehle wahi nipta lein.")
    else:
        lines.append("Aaj koi open kaam nahi — din clear hai. "
                     "Naya kaam dein, main yaad rakh loon ga.")
    if ctx["facts"]:
        lines.append(f"(Mujhe aapke baare mein {len(ctx['facts'])} "
                     "baatein yaad hain — har jawab mein khud use "
                     "karta hoon.)")
    lines.append("Bas bolein ya likhein — kya karna hai?")
    return "\n".join(lines)


def status_text(session_memory=None,
                now: datetime | None = None) -> str:
    ctx = build_context(session_memory, now)
    return (f"Nova Context Engine: {len(ctx['facts'])} facts yaad, "
            f"{ctx['open']} open kaam ({ctx['overdue']} overdue, "
            f"{ctx['due_today']} aaj due), waqt {ctx['at']}. "
            "Ye context har text jawab aur voice session mein khud "
            "shamil hota hai.")


def run(parameters: dict, player=None, session_memory=None) -> str:
    action = (parameters or {}).get("action", "checkin")
    if action == "context":
        return context_instruction(
            session_memory, query=(parameters or {}).get("query", ""))
    if action == "status":
        return status_text(session_memory)
    return checkin_text(session_memory)
