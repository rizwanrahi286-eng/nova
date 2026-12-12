"""Nova v2 — persistent memory.

Two things live here:
  * facts  — identity, preferences, projects, relationships, wishes, notes
  * sessions — short summaries of past sessions (last few only)

Storage rules (the v1 memory pattern, re-implemented as new code):
  * atomic writes (temp file + os.replace) so a reader never sees half a file
  * backup rotation (last 5, at most one per hour)
  * a corrupt file is quarantined, never deleted
  * sensitive values are NEVER stored by this module — the production
    keystore owns secrets; callers must not pass keys/tokens here.

Stdlib only. No network, no model calls.
"""

from __future__ import annotations

import json
import re
import shutil
import time
from datetime import datetime
from pathlib import Path
from threading import Lock

MAX_VALUE_LENGTH = 380
MEMORY_MAX_CHARS = 200_000
PROMPT_CORE_CHARS = 900
PROMPT_INDEX_CHARS = 420
PROMPT_MAX_PER_CATEGORY = 6
SESSION_MAX = 3
_BACKUP_KEEP = 5
_BACKUP_MIN_INTERVAL = 3600  # seconds

_CATEGORIES = ("identity", "preferences", "projects",
               "relationships", "wishes", "notes")

_CATEGORY_LABELS = {
    "preferences": "Preferences",
    "projects": "Active projects / goals",
    "relationships": "People in their life",
    "wishes": "Wishes / plans",
    "notes": "Notes",
}

_IDENTITY_FIELDS = ("name", "age", "birthday", "city", "job",
                    "language", "school", "nationality")

_SECRET_NAMES = {"key", "token", "secret", "password"}
_SECRET_SUFFIXES = ("_key", "_token", "_secret", "_password")


def _is_secret_key(name: str) -> bool:
    n = str(name).lower()
    return n in _SECRET_NAMES or n.endswith(_SECRET_SUFFIXES)


def _empty_memory() -> dict:
    return {cat: {} for cat in _CATEGORIES}


class MemoryStore:
    """A JSON memory file with atomic writes, backups and recall."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.backup_dir = self.path.parent / "backups"
        self._lock = Lock()

    # -- load / save -----------------------------------------------------
    def load(self) -> dict:
        if not self.path.exists():
            return _empty_memory()
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("memory file is not a JSON object")
            base = _empty_memory()
            for key in base:
                data.setdefault(key, {})
            return data
        except Exception as exc:  # corrupt file: quarantine, never delete
            print(f"[Memory] Load error: {exc}")
            self._quarantine()
            return _empty_memory()

    def _quarantine(self) -> None:
        try:
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            backup = self.path.with_name(f"{self.path.name}.broken-{stamp}")
            self.path.replace(backup)
            print(f"[Memory] Corrupt memory kept as {backup.name} — starting fresh.")
        except Exception:
            pass

    def save(self, memory: dict) -> None:
        memory = self._trim_to_limit(memory)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._lock:
            self._rotate_backup()
            self._atomic_write(self.path, json.dumps(
                memory, indent=2, ensure_ascii=False))

    @staticmethod
    def _atomic_write(path: Path, text: str) -> None:
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(text, encoding="utf-8")
        for attempt in range(20):
            try:
                tmp.replace(path)
                return
            except PermissionError:
                if attempt == 19:
                    raise
                time.sleep(0.05)

    def _rotate_backup(self) -> None:
        try:
            if not self.path.exists():
                return
            self.backup_dir.mkdir(parents=True, exist_ok=True)
            existing = sorted(self.backup_dir.glob("long_term-*.json"))
            if existing and (time.time() - existing[-1].stat().st_mtime
                             < _BACKUP_MIN_INTERVAL):
                return
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            shutil.copy2(self.path, self.backup_dir / f"long_term-{stamp}.json")
            for old in sorted(self.backup_dir.glob("long_term-*.json"))[:-_BACKUP_KEEP]:
                old.unlink(missing_ok=True)
        except Exception as exc:
            print(f"[Memory] Backup failed: {exc}")

    # -- trim ------------------------------------------------------------
    def _trim_to_limit(self, memory: dict) -> dict:
        if len(json.dumps(memory, ensure_ascii=False)) <= MEMORY_MAX_CHARS:
            return memory
        entries = []
        for cat, items in memory.items():
            if not isinstance(items, dict):
                continue
            for key, entry in items.items():
                if isinstance(entry, dict) and "value" in entry:
                    entries.append((cat, key, entry))
        entries.sort(key=lambda t: t[2].get("updated", "0000-00-00"))
        dropped = []
        for cat, key, _ in entries:
            if len(json.dumps(memory, ensure_ascii=False)) <= MEMORY_MAX_CHARS:
                break
            del memory[cat][key]
            dropped.append(f"{cat}/{key}")
        if dropped:
            print(f"[Memory] Trimmed oldest entries: {', '.join(dropped)}")
        return memory

    # -- facts -----------------------------------------------------------
    def remember(self, key: str, value: str, category: str = "notes") -> str:
        if _is_secret_key(key):
            raise ValueError("refusing to store a secret as a memory fact")
        if category not in _CATEGORIES:
            category = "notes"
        value = str(value).strip()
        if not value:
            raise ValueError("empty value")
        if len(value) > MAX_VALUE_LENGTH:
            value = value[:MAX_VALUE_LENGTH].rstrip() + "…"
        memory = self.load()
        memory[category][key] = {
            "value": value,
            "updated": datetime.now().strftime("%Y-%m-%d"),
        }
        self.save(memory)
        return f"Remembered: {category}/{key} = {value}"

    def forget(self, key: str, category: str = "notes") -> str:
        memory = self.load()
        if key in memory.get(category, {}):
            del memory[category][key]
            self.save(memory)
            return f"Forgotten: {category}/{key}"
        return f"Not found: {category}/{key}"

    def search(self, query: str, limit: int = 8) -> str:
        memory = self.load()
        words = [w for w in re.split(r"[^\w]+", (query or "").lower()) if len(w) > 1]
        rows = []
        for cat, items in memory.items():
            if not isinstance(items, dict):
                continue
            for key, entry in items.items():
                val = (entry.get("value", "") if isinstance(entry, dict)
                       else str(entry or "")).strip()
                if not val:
                    continue
                if not words:
                    score = 1
                else:
                    score = 0
                    for w in words:
                        if w == key.lower():
                            score += 10
                        elif w in key.lower():
                            score += 6
                        if w in val.lower():
                            score += 3
                        if w in cat:
                            score += 1
                if score > 0:
                    rows.append((score, cat, key, val))
        if not rows:
            return (f"Nothing stored about '{query}'." if query
                    else "I have not stored anything about this person yet.")
        rows.sort(key=lambda r: (-r[0], r[2]))
        lines = [f"{cat}/{key.replace('_', ' ')}: {val}"
                 for _s, cat, key, val in rows[:max(1, limit)]]
        head = (f"Stored facts matching '{query}':" if query
                else "Everything currently stored:")
        more = (f"\n(+{len(rows) - len(lines)} more — search with a narrower keyword)"
                if len(rows) > len(lines) else "")
        return head + "\n" + "\n".join(lines) + more

    def format_for_prompt(self, memory: dict | None = None) -> str:
        """Identity + recent entries + an index of the rest (prompt budget)."""
        memory = self.load() if memory is None else memory
        if not memory:
            return ""
        core_lines: list[str] = []
        identity = memory.get("identity", {}) or {}
        for field in _IDENTITY_FIELDS:
            entry = identity.get(field)
            val = (entry.get("value", "") if isinstance(entry, dict)
                   else str(entry or "")).strip()
            if val:
                core_lines.append(f"{field.title()}: {val}")
        rest = []
        for cat in _CATEGORY_LABELS:
            for key, entry in (memory.get(cat, {}) or {}).items():
                val = (entry.get("value", "") if isinstance(entry, dict)
                       else str(entry or "")).strip()
                if not val:
                    continue
                updated = (entry.get("updated", "") if isinstance(entry, dict)
                           else "") or "0000-00-00"
                rest.append((updated, cat, key, val))
        rest.sort(key=lambda t: t[0], reverse=True)
        used = sum(len(line) + 1 for line in core_lines)
        shown: dict[str, list[str]] = {}
        overflow: dict[str, list[str]] = {}
        per_cat: dict[str, int] = {}
        for _updated, cat, key, val in rest:
            line = f"  - {key.replace('_', ' ').title()}: {val}"
            if (per_cat.get(cat, 0) < PROMPT_MAX_PER_CATEGORY
                    and used + len(line) + 1 <= PROMPT_CORE_CHARS):
                shown.setdefault(cat, []).append(line)
                per_cat[cat] = per_cat.get(cat, 0) + 1
                used += len(line) + 1
            else:
                overflow.setdefault(cat, []).append(key.replace("_", " "))
        indexed: list[str] = []
        if overflow:
            cats = [c for c in _CATEGORY_LABELS if overflow.get(c)]
            cursor = {c: 0 for c in cats}
            while cats:
                for cat in list(cats):
                    i = cursor[cat]
                    if i >= len(overflow[cat]):
                        cats.remove(cat)
                        continue
                    indexed.append(overflow[cat][i])
                    cursor[cat] = i + 1
        for cat, label in _CATEGORY_LABELS.items():
            if shown.get(cat):
                core_lines.append("")
                core_lines.append(f"{label}:")
                core_lines.extend(shown[cat])
        if not core_lines and not indexed:
            return ""
        out = ["[WHAT YOU KNOW ABOUT THIS PERSON — use naturally, never recite like a list]",
               *core_lines]
        if indexed:
            budget, names = PROMPT_INDEX_CHARS, []
            for n in indexed:
                if budget - len(n) - 2 < 0:
                    break
                names.append(n)
                budget -= len(n) - 2
            if names:
                out.append("")
                out.append("[ALSO REMEMBERED — values not shown here. "
                           "Call recall with a keyword to read any of these.]")
                out.append(", ".join(names)
                           + (f" (+{len(indexed) - len(names)} more)"
                              if len(indexed) > len(names) else ""))
        return "\n".join(out) + "\n"

    # -- sessions ----------------------------------------------------------
    def save_session_summary(self, summary: str, language: str = "") -> None:
        summary = (summary or "").strip()
        if not summary:
            return
        memory = self.load()
        sessions = memory.get("sessions", [])
        if not isinstance(sessions, list):
            sessions = []
        entry: dict = {
            "date": datetime.now().strftime("%Y-%m-%d"),
            "summary": summary[:280],
        }
        if language:
            entry["language"] = language
        sessions.append(entry)
        memory["sessions"] = sessions[-SESSION_MAX:]
        self.save(memory)
