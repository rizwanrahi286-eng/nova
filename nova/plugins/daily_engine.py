"""Daily engine plugin — morning brief, daily tasks runner, evening summary.

A plugin front for the v2 DailyEngine (nova.core.daily, stdlib only).
Jobs are registered with a kind and a handler; the engine decides what
is due, runs it, and logs every run to memory/daily_runs.jsonl — so a
missed or failed run is visible, never silent.

Jobs (state in memory/daily_state.json):

    morning_brief    once a day before noon — open + overdue tasks, last
                     session's summary, today's due jobs.
    evening_summary  once a day after 18:00 — what got done today, what is
                     still open, today's job runs.
    daily_tasks      every 24h — the daily tasks runner: overdue check and
                     an open-tasks round-up.

Scheduler seam: this plugin does NOT invent a Windows Task Scheduler
dependency. The app's own scheduler is the agent's daily loop
(nova.agent.Agent.run_due_jobs, called on a timer by the GUI and by
`python -m nova.agent daily`), which seeds "Daily morning brief"
(08:00) and "Daily evening summary" (19:00). The plugin actions below
are the same entry points, callable by voice any time ("morning brief",
"evening summary", "run due jobs").

Re-pointed for the clean rebuild: the last-session line reads the v2
core MemoryStore (nova.core.memory) instead of the old Mark-LVII
memory_manager; the spoken brief uses the injected model
(session_memory["model"]) instead of core.gemini.
"""

from __future__ import annotations

from datetime import datetime

from ..core.daily import DailyEngine
from ..core.memory import MemoryStore
from . import task_memory

PLUGIN = {
    "name": "daily_engine",
    "description": (
        "Nova's daily jobs: the morning brief (open and overdue tasks, what "
        "happened last session, today's due jobs), the evening summary (what "
        "got done today and what is still open), and the daily tasks runner. "
        "Use it when the user asks for the morning brief, the evening "
        "summary, what is due today, or to run whatever daily jobs are due. "
        "Actions: morning_brief | evening_summary | run_due | status."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": "morning_brief | evening_summary | run_due | status",
                "enum": ["morning_brief", "evening_summary", "run_due", "status"],
            },
        },
        "required": ["action"],
    },
    "tier": "extra",
    "brief": "Morning brief, evening summary and the daily tasks runner.",
}


def _paths(session_memory):
    paths = (session_memory or {}).get("paths")
    if paths is None:
        from ..paths import NovaPaths
        paths = NovaPaths()
    return paths


# ── facts the briefs are built from (no model needed for these) ──────────────

def _task_lines(session_memory) -> tuple[list[str], list[str]]:
    """(open task lines, overdue task lines) from the task memory."""
    try:
        store = task_memory.get_store(session_memory)
        open_tasks = store.open_tasks()
        overdue = store.overdue()
    except Exception:
        return [], []
    open_lines = [f"  • [{t['id']}] {t['title']} ({t['status']})"
                  + (f", due {t['due']}" if t.get("due") else "")
                  for t in open_tasks]
    overdue_lines = [f"  • [{t['id']}] {t['title']}"
                     + (f", due {t['due']}" if t.get("due") else "")
                     for t in overdue]
    return open_lines, overdue_lines


def _last_session_line(session_memory) -> str:
    """Peek at the last session summary WITHOUT consuming it."""
    try:
        paths = _paths(session_memory)
        memory = MemoryStore(paths.long_term_file).load()
        sessions = memory.get("sessions") or []
        if not sessions:
            return ""
        last = sessions[-1]
        return f"Last session ({last.get('date', '')}): {last.get('summary', '')}"
    except Exception:
        return ""


def _today_done_lines(session_memory) -> list[str]:
    """Tasks whose history records a done/failed event today."""
    today = datetime.now().strftime("%Y-%m-%d")
    try:
        store = task_memory.get_store(session_memory)
    except Exception:
        return []
    lines = []
    for task in store.list_tasks():
        for event in task.get("history", []):
            if (event.get("kind") in ("done", "failed")
                    and str(event.get("at", "")).startswith(today)):
                lines.append(f"  • [{task['id']}] {task['title']} — {event['kind']}")
                break
    return lines


def _speakable(facts: str, session_memory) -> str:
    """Turn the facts into a short spoken brief via the injected model;
    the plain facts are the fallback when no model answers — never
    silence, never a claimed brief that was not written."""
    model = (session_memory or {}).get("model")
    if model is not None:
        try:
            spoken = model(
                "Turn these facts into a short spoken daily brief, 3-5 sentences, "
                "warm and direct, in the user's language (Roman Urdu if they speak "
                "it). Do not add facts that are not listed. Do not call any tools.\n\n"
                f"{facts}")
            if (spoken or "").strip():
                return str(spoken).strip()
        except Exception:
            pass
    return facts


def morning_brief_text(now: datetime | None = None,
                       session_memory=None) -> str:
    """The morning brief as text — used by the plugin action AND by the
    agent's daily scheduler."""
    now = now or datetime.now()
    open_lines, overdue_lines = _task_lines(session_memory)
    engine = _engine(session_memory)
    due = engine.due_jobs(now)
    facts = [f"Morning brief — {now.strftime('%A, %d %B %Y, %H:%M')}."]
    last = _last_session_line(session_memory)
    if last:
        facts.append(last)
    if overdue_lines:
        facts.append(f"Overdue ({len(overdue_lines)}):")
        facts.extend(overdue_lines)
    if open_lines:
        facts.append(f"Open tasks ({len(open_lines)}):")
        facts.extend(open_lines)
    else:
        facts.append("No open tasks — everything is done.")
    if due:
        facts.append("Daily jobs due now: " + ", ".join(due) + ".")
    return _speakable("\n".join(facts), session_memory)


def evening_summary_text(now: datetime | None = None,
                         session_memory=None) -> str:
    """The evening summary as text — used by the plugin action AND by the
    agent's daily scheduler."""
    now = now or datetime.now()
    done_lines = _today_done_lines(session_memory)
    open_lines, overdue_lines = _task_lines(session_memory)
    engine = _engine(session_memory)
    runs = engine.recent_runs(limit=10)
    today_runs = [r for r in runs if str(r.get("time", "")).startswith(now.strftime("%Y-%m-%d"))]
    facts = [f"Evening summary — {now.strftime('%A, %d %B %Y, %H:%M')}."]
    if done_lines:
        facts.append(f"Done today ({len(done_lines)}):")
        facts.extend(done_lines)
    else:
        facts.append("Nothing marked done today.")
    if open_lines:
        facts.append(f"Still open ({len(open_lines)}):")
        facts.extend(open_lines)
    if overdue_lines:
        facts.append(f"Still overdue ({len(overdue_lines)}):")
        facts.extend(overdue_lines)
    if today_runs:
        ok = sum(1 for r in today_runs if r.get("ok"))
        facts.append(f"Daily jobs today: {ok}/{len(today_runs)} ran fine.")
    return _speakable("\n".join(facts), session_memory)


def _daily_tasks_handler(now: datetime, session_memory=None) -> str:
    """The daily tasks runner: overdue check + open-tasks round-up, logged
    by the engine like every other job."""
    _open, overdue = _task_lines(session_memory)
    if overdue:
        return (f"daily tasks runner: {len(overdue)} overdue — "
                + "; ".join(t.split("] ", 1)[-1] for t in overdue) + ".")
    if _open:
        return f"daily tasks runner: {len(_open)} open task(s), none overdue."
    return "daily tasks runner: no open tasks."


def _engine(session_memory=None) -> DailyEngine:
    paths = _paths(session_memory)
    engine = DailyEngine(paths.daily_state_file, paths.daily_log_file)
    engine.register("morning_brief", "morning",
                    lambda now: morning_brief_text(now, session_memory))
    engine.register("evening_summary", "evening",
                    lambda now: evening_summary_text(now, session_memory))
    engine.register("daily_tasks", "interval",
                    lambda now: _daily_tasks_handler(now, session_memory),
                    hours=24.0)
    return engine


def run(parameters: dict, player=None, session_memory=None) -> str:
    action = str((parameters or {}).get("action") or "").strip().lower()
    try:
        engine = _engine(session_memory)
        if action == "morning_brief":
            result = morning_brief_text(session_memory=session_memory)
        elif action == "evening_summary":
            result = evening_summary_text(session_memory=session_memory)
        elif action == "run_due":
            results = engine.run_due()
            if not results:
                result = "Koi daily job due nahi hai abhi."
            else:
                lines = ["Daily jobs run:"]
                for r in results:
                    mark = "OK" if r.get("ok") else "FAILED"
                    lines.append(f"  • [{mark}] {r['job']}: {r.get('detail', '')[:200]}")
                result = "\n".join(lines)
        elif action == "status":
            due = engine.due_jobs()
            runs = engine.recent_runs(limit=5)
            lines = [f"Daily jobs due now: {', '.join(due) if due else 'none'}."]
            if runs:
                lines.append("Recent runs:")
                for r in runs:
                    mark = "OK" if r.get("ok") else "FAILED"
                    lines.append(f"  • {r.get('time', '')} [{mark}] {r['job']}")
            else:
                lines.append("No daily jobs have run yet.")
            result = "\n".join(lines)
        else:
            return ("Daily engine ke liye action bataiye: morning_brief, "
                    "evening_summary, run_due ya status.")
    except Exception as e:
        return f"Sir, daily engine failed: {e}"
    if player and action in ("morning_brief", "evening_summary"):
        try:
            title = "MORNING BRIEF" if action == "morning_brief" else "EVENING SUMMARY"
            player.show_content(title, result[:4000])
        except Exception:
            pass
    if player:
        try:
            player.write_log(f"JARVIS: {result[:500]}")
        except Exception:
            pass
    return result
