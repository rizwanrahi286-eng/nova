"""Nova — tool framework.

One tool = one dict in the registry:
    {
      "name": "open_app",
      "description": "...",           # what the model sees
      "parameters": {...},            # JSON-schema-ish, for the model
      "run": callable(ctx, params) -> str,
      "dangerous": False,             # True -> needs ctx.confirm() first
    }

Safety rules (from the v1 audit, re-implemented here):
  * A tool NEVER raises — it returns a sentence saying what went wrong.
  * Dangerous actions (delete, shutdown, send, publish, registry writes)
    call ctx.confirm(description) first. With no confirmer attached
    (headless / CLI / tests) confirmation FAILS CLOSED — the action is
    refused, not run.
  * A tool never touches Qt. Results are plain text; the GUI shows them
    through the agent, never directly.
  * Tools are cross-platform where possible; Windows-only behaviour
    returns a plain sentence saying so on other OSes, never a crash.
"""

from __future__ import annotations

import difflib
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

WINDOWS = sys.platform.startswith("win")
MACOS = sys.platform == "darwin"
LINUX = sys.platform.startswith("linux")


class ToolContext:
    """What every tool gets: paths, config, the agent hooks, and the
    confirmation gate. `dry_run` makes destructive tools report what
    they WOULD do instead of doing it (used by tests)."""

    def __init__(self, paths=None, config=None, confirm=None,
                 say=None, log=None, dry_run: bool = False,
                 workdir: str | Path | None = None):
        self.paths = paths
        self.config = config
        self._confirm = confirm
        self._say = say
        self._log = log
        self.dry_run = dry_run
        self.workdir = Path(workdir) if workdir else Path.home()

    def confirm(self, description: str) -> bool:
        """Ask the user. No confirmer attached -> refuse (fail closed)."""
        if self.dry_run:
            return True  # dry-run callers see the "would do" path instead
        if self._confirm is None:
            return False
        try:
            return bool(self._confirm(description))
        except Exception:
            return False

    def say(self, text: str) -> None:
        if self._say:
            try:
                self._say(text)
            except Exception:
                pass

    def log(self, text: str) -> None:
        if self._log:
            try:
                self._log(text)
            except Exception:
                pass


def _safe_run(ctx: ToolContext, func, params: dict) -> str:
    try:
        return func(ctx, params or {})
    except Exception as exc:
        return f"Tool failed: {exc}"


class Registry:
    def __init__(self):
        self._tools: dict[str, dict] = {}

    def register(self, name: str, description: str, parameters: dict,
                 func, dangerous: bool = False) -> None:
        self._tools[name] = {
            "name": name, "description": description,
            "parameters": parameters, "run": func, "dangerous": dangerous,
        }

    def get(self, name: str) -> dict | None:
        return self._tools.get(name)

    def names(self) -> list[str]:
        return sorted(self._tools)

    def declarations(self) -> list[dict]:
        """What the model sees: name + description + parameters."""
        return [{"name": t["name"], "description": t["description"],
                 "parameters": t["parameters"]}
                for t in self._tools.values()]

    def run(self, name: str, ctx: ToolContext, params: dict | None = None) -> str:
        tool = self._tools.get(name)
        if tool is None:
            return f"No tool named '{name}'."
        return _safe_run(ctx, tool["run"], params or {})


def fuzzy_find(query: str, candidates: list[str], limit: int = 8) -> list[str]:
    """Fuzzy match, best first (difflib — stdlib)."""
    query = (query or "").strip().lower()
    if not query:
        return candidates[:limit]
    scored = []
    for cand in candidates:
        low = cand.lower()
        if low == query:
            score = 1.0
        elif query in low:
            score = 0.9
        else:
            score = difflib.SequenceMatcher(None, query, low).ratio()
        if score > 0.45:
            scored.append((score, cand))
    scored.sort(key=lambda t: (-t[0], t[1]))
    return [c for _, c in scored[:limit]]


def run_command(cmd: list[str], timeout: int = 30) -> tuple[int, str, str]:
    """Run a command, return (returncode, stdout, stderr) — never raises."""
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True,
                              timeout=timeout)
        return proc.returncode, proc.stdout, proc.stderr
    except Exception as exc:
        return -1, "", str(exc)


def open_path(path: str | Path) -> str:
    """Open a file/URL with the OS default handler."""
    target = str(path)
    try:
        if WINDOWS:
            os.startfile(target)  # noqa: S606 - user-chosen target only
        elif MACOS:
            subprocess.run(["open", target], check=False)
        else:
            subprocess.run(["xdg-open", target], check=False)
        return f"Opened {target}."
    except Exception as exc:
        return f"Could not open {target}: {exc}"
