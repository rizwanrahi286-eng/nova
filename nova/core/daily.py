"""Nova v2 — daily engine.

Scheduled jobs Nova runs on its own: a morning research brief, a daily
task runner, an evening summary. Jobs are registered with a kind and a
handler (a plain callable); the engine decides what is due, runs it, and
logs every run to a JSONL log — so a missed or failed run is visible,
never silent.

Kinds:
    "morning"  — due once a day, before noon, if not run today yet
    "evening"  — due once a day, after 18:00, if not run today yet
    "interval" — due when `hours` have passed since the last run

Handlers are injected by the caller. The production wiring passes handlers
that call the real research/tools; the slice ships with no network calls.
Stdlib only.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path

from .memory import MemoryStore


class DailyEngine:
    """Registers daily jobs, runs what is due, logs every run."""

    def __init__(self, state_path: str | Path, log_path: str | Path):
        self._store = MemoryStore(state_path)
        self.state_path = Path(state_path)
        self.log_path = Path(log_path)
        self._handlers: dict[str, object] = {}
        self._kinds: dict[str, str] = {}
        self._hours: dict[str, float] = {}

    # -- registration ------------------------------------------------------
    def register(self, name: str, kind: str, handler, hours: float = 24.0) -> None:
        if kind not in ("morning", "evening", "interval"):
            raise ValueError(f"unknown job kind: {kind}")
        if not callable(handler):
            raise ValueError("handler must be callable")
        self._handlers[name] = handler
        self._kinds[name] = kind
        self._hours[name] = hours

    # -- state ---------------------------------------------------------------
    def _load_state(self) -> dict:
        if not self.state_path.exists():
            return {}
        try:
            data = json.loads(self.state_path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def _save_state(self, state: dict) -> None:
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        self._store._rotate_backup()
        self._store._atomic_write(
            self.state_path, json.dumps(state, indent=2, ensure_ascii=False))

    def last_run(self, name: str) -> str | None:
        return self._load_state().get(name)

    # -- due checks ------------------------------------------------------------
    def due_jobs(self, now: datetime | None = None) -> list[str]:
        now = now or datetime.now()
        today = now.strftime("%Y-%m-%d")
        state = self._load_state()
        due = []
        for name, kind in self._kinds.items():
            last = state.get(name)
            if kind == "morning":
                if now.hour < 12 and (not last or not last.startswith(today)):
                    due.append(name)
            elif kind == "evening":
                if now.hour >= 18 and (not last or not last.startswith(today)):
                    due.append(name)
            else:  # interval
                if not last:
                    due.append(name)
                else:
                    try:
                        last_dt = datetime.fromisoformat(last)
                    except ValueError:
                        due.append(name)
                        continue
                    if now - last_dt >= timedelta(hours=self._hours[name]):
                        due.append(name)
        return due

    # -- running ---------------------------------------------------------------
    def run_due(self, now: datetime | None = None) -> list[dict]:
        now = now or datetime.now()
        results = []
        for name in self.due_jobs(now):
            results.append(self._run_one(name, now))
        return results

    def run_one(self, name: str, now: datetime | None = None) -> dict:
        if name not in self._handlers:
            raise KeyError(f"no job registered: {name}")
        return self._run_one(name, now or datetime.now())

    def _run_one(self, name: str, now: datetime) -> dict:
        handler = self._handlers[name]
        try:
            detail = handler(now)
            ok, detail = True, str(detail or "ok")
        except Exception as exc:
            ok, detail = False, f"handler error: {exc}"
        record = {
            "time": now.strftime("%Y-%m-%d %H:%M"),
            "job": name,
            "ok": ok,
            "detail": detail[:500],
        }
        self._log(record)
        state = self._load_state()
        state[name] = now.isoformat(timespec="minutes")
        self._save_state(state)
        return record

    def _log(self, record: dict) -> None:
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        with self.log_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")

    def recent_runs(self, limit: int = 20) -> list[dict]:
        if not self.log_path.exists():
            return []
        lines = self.log_path.read_text(encoding="utf-8").splitlines()
        out = []
        for line in lines[-limit:]:
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        return out
