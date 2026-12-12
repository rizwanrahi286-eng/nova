"""Task memory plugin — Nova remembers the tasks the user gives it.

A plugin front for the v2 TaskStore (nova.core.tasks, stdlib only):
every task is stored with the state machine

    given -> planned -> doing -> done
                         doing -> failed
    failed -> given   (retry)

so "what did you do about X?" and "what are my open tasks?" are
answerable across restarts. The agent-team plugin moves tasks through
the same store, so a task Nova is working on and a task the user asks
about are one list, not two.

Re-pointed for the clean rebuild: the store path comes from
session_memory["paths"] (NovaPaths) instead of the old Mark-LVII
paths module. No model calls, no network, no Qt.
"""

from __future__ import annotations

from ..core.tasks import STATUSES, TaskStore

PLUGIN = {
    "name": "task_memory",
    "description": (
        "Remember and track the tasks the user gives Nova: add a task, list "
        "open tasks, recall a task by keyword, move a task through "
        "given/planned/doing/done/failed, or add a note to one. Use this "
        "instead of the general save_memory tool when the thing to remember "
        "is a job to do rather than a fact. Do NOT use it for reminders — "
        "the reminder tool owns those."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": "add | list | open | recall | status | note | summary",
                "enum": ["add", "list", "open", "recall", "status", "note", "summary"],
            },
            "title": {"type": "STRING", "description": "Task title, for action=add"},
            "task_id": {"type": "STRING", "description": "Task id (short hex), for status/note"},
            "status": {"type": "STRING", "description": "New status, for action=status",
                       "enum": list(STATUSES)},
            "note": {"type": "STRING", "description": "Note text, for action=status/note; also stored on add"},
            "due": {"type": "STRING", "description": "Due date YYYY-MM-DD, for action=add"},
            "query": {"type": "STRING", "description": "Keyword to search tasks by, for action=recall"},
        },
        "required": ["action"],
    },
    "tier": "core",
    "brief": "Track tasks the user gives: add, list, recall, move through given/planned/doing/done/failed.",
}


def get_store(session_memory=None) -> TaskStore:
    """One TaskStore for every plugin — same file, same list."""
    paths = (session_memory or {}).get("paths")
    if paths is None:
        from ..paths import NovaPaths
        paths = NovaPaths()
    return TaskStore(paths.tasks_file)


def _fmt(task: dict) -> str:
    due = f", due {task['due']}" if task.get("due") else ""
    return f"[{task['id']}] {task['title']} ({task['status']}{due})"


def _recall(store: TaskStore, query: str) -> str:
    query = (query or "").strip().lower()
    if not query:
        return "Kis task ko dhoondhoon? Keyword bataiye — jaise 'report'."
    words = query.split()
    hits = []
    for task in store.list_tasks():
        hay = f"{task['title']} {task.get('notes', '')}".lower()
        hay += " " + " ".join(h.get("detail", "") for h in task.get("history", [])).lower()
        if all(w in hay for w in words):
            hits.append(task)
    if not hits:
        return f"'{query}' jaisa koi task nahi mila."
    lines = [f"Tasks matching '{query}':"]
    lines += [f"  • {_fmt(t)}" for t in hits]
    return "\n".join(lines)


def run(parameters: dict, player=None, session_memory=None) -> str:
    action = str((parameters or {}).get("action") or "").strip().lower()
    try:
        store = get_store(session_memory)
        if action == "add":
            title = str(parameters.get("title") or "").strip()
            if not title:
                return "Task ka naam bataiye — jaise: 'add task: report likhni hai'."
            task = store.add(title, due=str(parameters.get("due") or "") or None,
                             notes=str(parameters.get("note") or ""))
            result = f"Task add ho gaya [{task['id']}]: {task['title']} (status: given)."
        elif action in ("list", "open"):
            status = str(parameters.get("status") or "").strip().lower() or None
            tasks = (store.open_tasks() if action == "open"
                     else store.list_tasks(status or None))
            if not tasks:
                result = ("Koi open task nahi hai — sab done hai." if action == "open"
                          else "Koi task nahi hai.")
            else:
                lines = ["Open tasks:" if action == "open" else "Tasks:"]
                lines += [f"  • {_fmt(t)}" for t in tasks]
                result = "\n".join(lines)
        elif action == "recall":
            result = _recall(store, str(parameters.get("query") or ""))
        elif action == "status":
            task_id = str(parameters.get("task_id") or "").strip()
            status = str(parameters.get("status") or "").strip().lower()
            if not task_id or status not in STATUSES:
                return "Task id aur sahi status (given/planned/doing/done/failed) bataiye."
            task = store.set_status(task_id, status, str(parameters.get("note") or ""))
            result = f"Task [{task['id']}] {task['title']} — ab status: {task['status']}."
        elif action == "note":
            task_id = str(parameters.get("task_id") or "").strip()
            note = str(parameters.get("note") or "").strip()
            if not task_id or not note:
                return "Task id aur note dono bataiye."
            task = store.add_note(task_id, note)
            result = f"Note add ho gaya task [{task['id']}] par."
        elif action == "summary":
            counts = store.summary()
            overdue = store.overdue()
            result = (f"Tasks: {counts['total']} total, {counts['open']} open "
                      f"({counts['given']} given, {counts['planned']} planned, "
                      f"{counts['doing']} doing), {counts['done']} done, "
                      f"{counts['failed']} failed.")
            if overdue:
                result += f" {len(overdue)} overdue: " + ", ".join(t["title"] for t in overdue) + "."
        else:
            return ("Task memory ke liye action bataiye: add, list, open, recall, "
                    "status, note ya summary.")
    except (KeyError, ValueError) as e:
        return f"Task memory: {e}"
    except Exception as e:
        return f"Sir, task memory failed: {e}"
    if player:
        try:
            player.write_log(f"JARVIS: {result}")
        except Exception:
            pass
    return result
