"""Proactive Pulse — Nova speaks first (Day 1 daily upgrade, 2026-12-12).

Research basis (Dec 2026): the big assistants went proactive —
Gemini Tasks / Gemini 4 Live, ChatGPT Dots (always-on, Activity view),
Claude Duet (daily morning brief, checks connected apps). Nova's
version is local-first and honest: it scans Nova's OWN real data
(tasks, due dates, daily jobs, memories) and surfaces what needs
attention BEFORE the user asks — no invented alerts, ever.

What it does:
  pulse     Scan open tasks and rank them: overdue first, then due
            today, then stale "doing", then the rest. Returns a
            short Roman Urdu / English check-in + Top-3 focus list.
  focus     Just the Top-3 focus list with the reason each ranked.
  activity  The Activity feed: every pulse Nova ran, logged locally
            (memory/activity.jsonl) — what Nova noticed and when.
  snooze    Snooze a task's pulse alert for N hours (the task stays
            open; only the alert pauses). Stored locally.

Scoring (transparent, deterministic):
  overdue            +100 + 5 per day overdue (cap +50)
  due today          +80
  due tomorrow       +40
  status "doing"     +25
  stale doing (>2d)  +20
  age                +1 per day open (cap +15)
Snoozed tasks are excluded from alerts but counted, never hidden.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path

PLUGIN = {
    "name": "proactive_pulse",
    "description": (
        "Nova's proactive check-in: scans open/overdue/due tasks, ranks "
        "them, and gives a Top-3 focus list plus an activity feed of what "
        "Nova noticed. Use when the user asks 'pulse', 'kya haal hai', "
        "'aaj focus kya hai', 'what needs my attention', or to snooze an "
        "alert. Actions: pulse | focus | activity | snooze."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": "pulse | focus | activity | snooze",
                "enum": ["pulse", "focus", "activity", "snooze"],
            },
            "task_id": {"type": "STRING",
                        "description": "Task id to snooze (snooze only)"},
            "hours": {"type": "NUMBER",
                      "description": "Snooze hours (default 4)"},
        },
        "required": ["action"],
    },
    "tier": "core",
    "brief": "Proactive check-in: overdue/due alerts, Top-3 focus, activity feed.",
}

_OPEN = ("given", "planned", "doing")


def _paths(session_memory):
    paths = (session_memory or {}).get("paths")
    if paths is None:
        from ..paths import NovaPaths
        paths = NovaPaths()
    return paths


def _activity_file(session_memory) -> Path:
    return _paths(session_memory).memory_dir / "activity.jsonl"


def _snooze_file(session_memory) -> Path:
    return _paths(session_memory).memory_dir / "pulse_snooze.json"


def _load_snoozes(session_memory, now: datetime) -> dict:
    try:
        data = json.loads(_snooze_file(session_memory)
                          .read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return {}
    except Exception:
        return {}
    live = {}
    for task_id, until in data.items():
        try:
            if datetime.fromisoformat(str(until)) > now:
                live[str(task_id)] = str(until)
        except Exception:
            continue
    return live


def snooze_task(session_memory, task_id: str, hours: float = 4,
                now: datetime | None = None) -> str:
    now = now or datetime.now()
    task_id = (task_id or "").strip()
    if not task_id:
        return "Snooze ke liye task id bataiye."
    hours = max(0.25, min(float(hours or 4), 24 * 7))
    snoozes = _load_snoozes(session_memory, now)
    until = now + timedelta(hours=hours)
    snoozes[task_id] = until.isoformat(timespec="minutes")
    path = _snooze_file(session_memory)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(snoozes, indent=2), encoding="utf-8")
    return (f"Task [{task_id}] ka pulse alert {hours:g} ghante ke liye "
            f"snooze kar diya — {until.strftime('%d %b %H:%M')} tak. "
            "Task open rahega, sirf alert rukega.")


def _parse_date(value: str):
    try:
        return datetime.strptime(str(value)[:10], "%Y-%m-%d").date()
    except Exception:
        return None


def score_task(task: dict, now: datetime) -> tuple[int, list[str]]:
    """Transparent priority score + human reasons. Deterministic."""
    score = 0
    reasons: list[str] = []
    today = now.date()
    due = _parse_date(task.get("due") or "")
    if due is not None:
        delta = (due - today).days
        if delta < 0:
            score += 100 + min(50, -delta * 5)
            reasons.append(f"{-delta} din overdue")
        elif delta == 0:
            score += 80
            reasons.append("aaj due hai")
        elif delta == 1:
            score += 40
            reasons.append("kal due hai")
    if task.get("status") == "doing":
        score += 25
        reasons.append("chal raha hai (doing)")
        last = ""
        for event in task.get("history", []):
            last = str(event.get("at", "")) or last
        last_date = _parse_date(last)
        if last_date and (today - last_date).days > 2:
            score += 20
            reasons.append("2 din se zyada se ruka hua")
    created = _parse_date(task.get("created") or "")
    if created:
        age = max(0, (today - created).days)
        if age:
            score += min(15, age)
            reasons.append(f"{age} din purana")
    return score, reasons


def scan(session_memory=None, now: datetime | None = None) -> dict:
    """The real scan: open tasks ranked, snoozed counted separately."""
    now = now or datetime.now()
    from . import task_memory
    store = task_memory.get_store(session_memory)
    snoozes = _load_snoozes(session_memory, now)
    ranked, snoozed = [], []
    for task in store.list_tasks():
        if task.get("status") not in _OPEN:
            continue
        score, reasons = score_task(task, now)
        row = {"id": task["id"], "title": task["title"],
               "status": task["status"], "due": task.get("due") or "",
               "score": score, "reasons": reasons}
        (snoozed if task["id"] in snoozes else ranked).append(row)
    ranked.sort(key=lambda r: (-r["score"], r["due"] or "9999", r["title"]))
    overdue = [r for r in ranked
               if r["due"] and r["due"] < now.strftime("%Y-%m-%d")]
    due_today = [r for r in ranked
                 if r["due"] == now.strftime("%Y-%m-%d")]
    return {"at": now.strftime("%Y-%m-%d %H:%M"), "ranked": ranked,
            "snoozed": snoozed, "overdue": overdue,
            "due_today": due_today, "focus": ranked[:3]}


def _log_activity(session_memory, entry: dict) -> None:
    try:
        path = _activity_file(session_memory)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except Exception:
        pass


def activity_feed(session_memory=None, limit: int = 10) -> list[dict]:
    try:
        lines = _activity_file(session_memory).read_text(
            encoding="utf-8").splitlines()
    except Exception:
        return []
    rows = []
    for line in lines[-limit:]:
        try:
            rows.append(json.loads(line))
        except Exception:
            continue
    return rows


def pulse_text(session_memory=None, now: datetime | None = None,
               log: bool = True) -> str:
    now = now or datetime.now()
    result = scan(session_memory, now)
    ranked, focus = result["ranked"], result["focus"]
    if log:
        _log_activity(session_memory, {
            "at": result["at"], "kind": "pulse",
            "open": len(ranked), "overdue": len(result["overdue"]),
            "due_today": len(result["due_today"]),
            "snoozed": len(result["snoozed"]),
            "focus": [f["title"] for f in focus]})
    if not ranked:
        text = ("Nova Pulse: sab saaf hai — koi open task nahi, "
                "koi overdue nahi.")
        if result["snoozed"]:
            text += f" ({len(result['snoozed'])} alert snooze par hai.)"
        return text
    lines = [f"Nova Pulse — {now.strftime('%A, %d %B %H:%M')}"]
    if result["overdue"]:
        lines.append(f"⚠ Overdue: {len(result['overdue'])} task")
    if result["due_today"]:
        lines.append(f"📌 Aaj due: {len(result['due_today'])} task")
    lines.append(f"Open tasks: {len(ranked)}"
                 + (f" (+{len(result['snoozed'])} snooze par)"
                    if result["snoozed"] else ""))
    lines.append("Aaj ka focus (Top 3):")
    for i, row in enumerate(focus, 1):
        why = ", ".join(row["reasons"]) or "open task"
        lines.append(f"  {i}. [{row['id']}] {row['title']} — {why}")
    return "\n".join(lines)


def focus_text(session_memory=None, now: datetime | None = None) -> str:
    result = scan(session_memory, now)
    if not result["focus"]:
        return "Focus list khaali hai — koi open task nahi."
    lines = ["Aaj ka focus (Top 3):"]
    for i, row in enumerate(result["focus"], 1):
        why = ", ".join(row["reasons"]) or "open task"
        lines.append(f"  {i}. [{row['id']}] {row['title']} — {why} "
                     f"(score {row['score']})")
    return "\n".join(lines)


def activity_text(session_memory=None) -> str:
    rows = activity_feed(session_memory)
    if not rows:
        return ("Activity feed khaali hai — pehla pulse chalao, "
                "Nova jo notice karega yahan log hoga.")
    lines = ["Nova Activity (recent pulses):"]
    for row in reversed(rows):
        lines.append(
            f"  • {row.get('at', '')} — open {row.get('open', 0)}, "
            f"overdue {row.get('overdue', 0)}, "
            f"aaj due {row.get('due_today', 0)}")
    return "\n".join(lines)


def run(parameters: dict, player=None, session_memory=None) -> str:
    params = parameters or {}
    action = str(params.get("action") or "pulse").strip().lower()
    try:
        if action == "pulse":
            result = pulse_text(session_memory)
        elif action == "focus":
            result = focus_text(session_memory)
        elif action == "activity":
            result = activity_text(session_memory)
        elif action == "snooze":
            result = snooze_task(session_memory,
                                 str(params.get("task_id") or ""),
                                 float(params.get("hours") or 4))
        else:
            return "Pulse ke liye action bataiye: pulse, focus, activity ya snooze."
    except Exception as exc:
        return f"Nova Pulse fail ho gaya: {exc}"
    if player:
        try:
            player.show_content("NOVA PULSE", result[:4000])
        except Exception:
            pass
        try:
            player.write_log(f"PULSE: {result[:300]}")
        except Exception:
            pass
    return result
