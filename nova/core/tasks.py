"""Nova v2 — task memory.

Every task the user gives is stored, so Nova remembers what it was asked to
do across restarts. State machine:

    given -> planned -> doing -> done
                         doing -> failed
    given -> done / failed   (short tasks may skip planning)

Each task carries its history (what happened, when), so "what did you do
about X?" and "what are my open tasks?" are answerable from the store.
Same storage rules as memory.py: atomic writes, backup rotation, quarantine
on corrupt files. Stdlib only.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime
from pathlib import Path

from .memory import MemoryStore

STATUSES = ("given", "planned", "doing", "done", "failed")

_ALLOWED = {
    "given": {"planned", "doing", "done", "failed"},
    "planned": {"doing", "done", "failed"},
    "doing": {"done", "failed"},
    "done": set(),
    "failed": {"given"},  # retry: a failed task goes back to given
}

_OPEN = ("given", "planned", "doing")


class TaskStore:
    """A JSON task list with a state machine and history."""

    def __init__(self, path: str | Path):
        self._store = MemoryStore(path)
        self.path = Path(path)

    # -- persistence -------------------------------------------------------
    def load(self) -> list[dict]:
        if not self.path.exists():
            return []
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(data, dict) or not isinstance(data.get("tasks"), list):
                raise ValueError("task file is not the expected shape")
            return data["tasks"]
        except Exception as exc:
            print(f"[Tasks] Load error: {exc}")
            self._store._quarantine()
            return []

    def _save(self, tasks: list[dict]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._store._rotate_backup()
        self._store._atomic_write(
            self.path, json.dumps({"tasks": tasks}, indent=2, ensure_ascii=False))

    # -- tasks ---------------------------------------------------------------
    def add(self, title: str, due: str | None = None, notes: str = "") -> dict:
        title = (title or "").strip()
        if not title:
            raise ValueError("empty task title")
        task = {
            "id": uuid.uuid4().hex[:8],
            "title": title,
            "status": "given",
            "created": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "due": due or "",
            "notes": notes.strip(),
            "history": [self._event("created", "task given")],
        }
        tasks = self.load()
        tasks.append(task)
        self._save(tasks)
        return task

    def get(self, task_id: str) -> dict | None:
        for task in self.load():
            if task["id"] == task_id:
                return task
        return None

    def list_tasks(self, status: str | None = None) -> list[dict]:
        tasks = self.load()
        if status is not None:
            if status not in STATUSES:
                raise ValueError(f"unknown status: {status}")
            tasks = [t for t in tasks if t["status"] == status]
        return tasks

    def open_tasks(self) -> list[dict]:
        return [t for t in self.load() if t["status"] in _OPEN]

    def overdue(self, now: str | None = None) -> list[dict]:
        """Tasks past their due date (YYYY-MM-DD) and still open."""
        today = now or datetime.now().strftime("%Y-%m-%d")
        out = []
        for task in self.open_tasks():
            if task.get("due") and task["due"] < today:
                out.append(task)
        return out

    def set_status(self, task_id: str, status: str, note: str = "") -> dict:
        if status not in STATUSES:
            raise ValueError(f"unknown status: {status}")
        tasks = self.load()
        for task in tasks:
            if task["id"] == task_id:
                if status not in _ALLOWED[task["status"]]:
                    raise ValueError(
                        f"cannot move task {task_id} "
                        f"from {task['status']} to {status}")
                task["status"] = status
                task["history"].append(self._event(status, note or status))
                self._save(tasks)
                return task
        raise KeyError(f"no task with id {task_id}")

    def add_note(self, task_id: str, note: str) -> dict:
        tasks = self.load()
        for task in tasks:
            if task["id"] == task_id:
                task["history"].append(self._event("note", note))
                self._save(tasks)
                return task
        raise KeyError(f"no task with id {task_id}")

    def summary(self) -> dict:
        counts = {s: 0 for s in STATUSES}
        for task in self.load():
            counts[task["status"]] = counts.get(task["status"], 0) + 1
        counts["open"] = sum(counts[s] for s in _OPEN)
        counts["total"] = sum(counts[s] for s in STATUSES)
        return counts

    @staticmethod
    def _event(kind: str, detail: str) -> dict:
        return {
            "at": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "kind": kind,
            "detail": detail,
        }