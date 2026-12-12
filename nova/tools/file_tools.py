"""Nova — file tools: file_controller, file_organizer, bulk_rename,
system_cleanup, file_processor.

Re-implemented from behaviour (the v1 tool descriptions), our own code.
Safety: delete moves to the Recycle Bin where possible (send2trash is
NOT a dependency — on Windows we use a PowerShell Recycle call, on
Linux/macOS a ~/.local/share/Trash move; if neither works we refuse
rather than permanently deleting). Bulk rename and the organizer keep
an undo log (JSON) so the operation can be reversed.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from .base import WINDOWS, run_command

_TYPE_MAP = {
    "Images": {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".svg", ".ico"},
    "Videos": {".mp4", ".mkv", ".avi", ".mov", ".webm", ".wmv"},
    "Audio": {".mp3", ".wav", ".flac", ".ogg", ".m4a"},
    "Documents": {".pdf", ".doc", ".docx", ".txt", ".md", ".rtf", ".xls",
                  ".xlsx", ".ppt", ".pptx", ".csv"},
    "Archives": {".zip", ".rar", ".7z", ".tar", ".gz"},
    "Code": {".py", ".js", ".ts", ".html", ".css", ".json", ".java", ".c",
             ".cpp", ".go", ".rs"},
    "Installers": {".exe", ".msi", ".dmg", ".deb", ".apk"},
}


def _undo_path(ctx, name: str) -> Path:
    base = ctx.paths.memory_dir if ctx.paths else Path.home() / ".nova"
    base.mkdir(parents=True, exist_ok=True)
    return base / f"undo-{name}.json"


def _save_undo(ctx, name: str, moves: list[tuple[str, str]]) -> None:
    _undo_path(ctx, name).write_text(
        json.dumps({"at": datetime.now().isoformat(timespec="seconds"),
                    "moves": [[a, b] for a, b in moves]}),
        encoding="utf-8")


def _load_undo(ctx, name: str) -> list[tuple[str, str]]:
    try:
        data = json.loads(_undo_path(ctx, name).read_text(encoding="utf-8"))
        return [(a, b) for a, b in data.get("moves", [])]
    except Exception:
        return []


# ── file_controller ────────────────────────────────────────────────────────

def file_controller(ctx, p: dict) -> str:
    action = str(p.get("action") or "").strip().lower()
    if action == "list":
        folder = Path(str(p.get("path") or ctx.workdir))
        if not folder.is_dir():
            return f"'{folder}' is not a folder."
        items = sorted(folder.iterdir(), key=lambda x: x.name.lower())
        lines = [f"{folder} — {len(items)} item(s):"]
        for item in items[:60]:
            size = ""
            if item.is_file():
                try:
                    size = f" ({item.stat().st_size:,} bytes)"
                except Exception:
                    pass
            lines.append(f"  {'[dir]' if item.is_dir() else '[file]'} "
                         f"{item.name}{size}")
        if len(items) > 60:
            lines.append(f"  ... and {len(items) - 60} more")
        return "\n".join(lines)
    if action == "create":
        target = Path(str(p.get("path") or "")).expanduser()
        if not str(p.get("path") or "").strip():
            return "File ka path bataiye."
        content = str(p.get("content") or "")
        if ctx.dry_run:
            return f"[dry-run] Would create {target} ({len(content)} chars)."
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
            return f"Created {target}."
        except Exception as exc:
            return f"Could not create {target}: {exc}"
    if action == "read":
        target = Path(str(p.get("path") or "")).expanduser()
        if not target.is_file():
            return f"'{target}' is not a file."
        try:
            text = target.read_text(encoding="utf-8", errors="replace")
            if len(text) > 8000:
                text = text[:8000] + f"\n... ({len(text) - 8000} more chars)"
            return text
        except Exception as exc:
            return f"Could not read {target}: {exc}"
    if action == "write":
        target = Path(str(p.get("path") or "")).expanduser()
        content = str(p.get("content") or "")
        if ctx.dry_run:
            return f"[dry-run] Would write {len(content)} chars to {target}."
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
            return f"Wrote {len(content)} chars to {target}."
        except Exception as exc:
            return f"Could not write {target}: {exc}"
    if action in ("copy", "move", "rename"):
        src = Path(str(p.get("path") or "")).expanduser()
        dst = Path(str(p.get("destination") or "")).expanduser()
        if not src.exists():
            return f"'{src}' does not exist."
        if not str(p.get("destination") or "").strip():
            return "Destination bataiye."
        if action in ("move", "rename") and not ctx.confirm(
                f"{action} {src} -> {dst}?"):
            return f"{action.title()} cancelled — confirmation nahi mili."
        if ctx.dry_run:
            return f"[dry-run] Would {action} {src} -> {dst}."
        try:
            if action == "copy":
                if src.is_dir():
                    shutil.copytree(src, dst)
                else:
                    shutil.copy2(src, dst)
            else:
                shutil.move(str(src), str(dst))
            return f"{action.title()} done: {src} -> {dst}."
        except Exception as exc:
            return f"Could not {action}: {exc}"
    if action == "delete":
        target = Path(str(p.get("path") or "")).expanduser()
        if not target.exists():
            return f"'{target}' does not exist."
        if not ctx.confirm(f"Delete {target} (goes to Recycle Bin)?"):
            return "Delete cancelled — confirmation nahi mili."
        if ctx.dry_run:
            return f"[dry-run] Would delete {target} (to Recycle Bin)."
        return _recycle(target)
    if action == "find":
        folder = Path(str(p.get("path") or ctx.workdir))
        pattern = str(p.get("pattern") or "*")
        if not folder.is_dir():
            return f"'{folder}' is not a folder."
        hits = [str(f) for f in folder.rglob(pattern)][:40]
        if not hits:
            return f"'{pattern}' jaisa kuch nahi mila in {folder}."
        return f"Found {len(hits)}:\n" + "\n".join(f"  • {h}" for h in hits)
    if action == "disk":
        path = Path(str(p.get("path") or ctx.workdir))
        try:
            total, used, free = shutil.disk_usage(path)
            return (f"Disk {path}: {total // 2**30} GB total, "
                    f"{used // 2**30} GB used, {free // 2**30} GB free.")
        except Exception as exc:
            return f"Disk info nahi mil saka: {exc}"
    return ("file_controller actions: list, create, read, write, copy, "
            "move, rename, delete, find, disk.")


def _recycle(target: Path) -> str:
    """Move to the Recycle Bin / Trash. Never permanently deletes."""
    try:
        if WINDOWS:
            ps = (f"$s=New-Object -ComObject Shell.Application;"
                  f"$s.NameSpace(0).ParseName('{target}').InvokeVerb('delete')")
            code, _, err = run_command(
                ["powershell", "-NoProfile", "-Command", ps], timeout=30)
            if code == 0 and not target.exists():
                return f"Moved to Recycle Bin: {target}."
            return f"Recycle Bin move failed: {err[:200]}"
        trash = Path.home() / ".local" / "share" / "Trash" / "files"
        trash.mkdir(parents=True, exist_ok=True)
        dest = trash / target.name
        i = 1
        while dest.exists():
            dest = trash / f"{target.stem}-{i}{target.suffix}"
            i += 1
        shutil.move(str(target), str(dest))
        return f"Moved to Trash: {target}."
    except Exception as exc:
        return f"Could not recycle {target}: {exc} — file NOT deleted."


# ── file_organizer ─────────────────────────────────────────────────────────

def file_organizer(ctx, p: dict) -> str:
    folder = Path(str(p.get("path") or Path.home() / "Downloads")).expanduser()
    mode = str(p.get("mode") or "type").strip().lower()  # type | date
    undo = str(p.get("action") or "").strip().lower() == "undo"
    if undo:
        moves = _load_undo(ctx, "organizer")
        if not moves:
            return "Koi organizer undo nahi hai."
        if ctx.dry_run:
            return f"[dry-run] Would undo {len(moves)} organizer moves."
        done = 0
        for src, dst in reversed(moves):
            try:
                if Path(dst).exists():
                    Path(dst).parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(dst, src)
                    done += 1
            except Exception:
                pass
        return f"Organizer undo: {done}/{len(moves)} files wapas."
    if not folder.is_dir():
        return f"'{folder}' is not a folder."
    files = [f for f in folder.iterdir() if f.is_file()]
    if not files:
        return f"{folder} mein koi file nahi hai."
    moves: list[tuple[str, str]] = []
    for f in files:
        if mode == "date":
            try:
                sub = f.stat().st_mtime
                sub_name = datetime.fromtimestamp(sub).strftime("%Y-%m")
            except Exception:
                sub_name = "Unknown"
        else:
            sub_name = "Other"
            for label, exts in _TYPE_MAP.items():
                if f.suffix.lower() in exts:
                    sub_name = label
                    break
        dest = folder / sub_name / f.name
        if dest == f:
            continue
        moves.append((str(f), str(dest)))
    if not moves:
        return "Sab kuch pehle se organized hai."
    if ctx.dry_run:
        return (f"[dry-run] Would organize {len(moves)} file(s) in {folder} "
                f"by {mode}.")
    done = 0
    for src, dst in moves:
        try:
            Path(dst).parent.mkdir(parents=True, exist_ok=True)
            shutil.move(src, dst)
            done += 1
        except Exception:
            pass
    _save_undo(ctx, "organizer", moves)
    return (f"Organized {done}/{len(moves)} file(s) in {folder} by {mode}. "
            "Undo ke liye 'organizer undo' kahein.")


# ── bulk_rename ────────────────────────────────────────────────────────────

def bulk_rename(ctx, p: dict) -> str:
    folder = Path(str(p.get("path") or ctx.workdir)).expanduser()
    pattern = str(p.get("pattern") or "{name}_{n}{ext}")
    find = str(p.get("find") or "")
    replace = str(p.get("replace") or "")
    preview = str(p.get("action") or "").strip().lower() == "preview"
    undo = str(p.get("action") or "").strip().lower() == "undo"
    if undo:
        moves = _load_undo(ctx, "bulk_rename")
        if not moves:
            return "Koi bulk-rename undo nahi hai."
        done = 0
        for src, dst in reversed(moves):
            try:
                if Path(dst).exists():
                    shutil.move(dst, src)
                    done += 1
            except Exception:
                pass
        return f"Bulk-rename undo: {done}/{len(moves)} files wapas."
    if not folder.is_dir():
        return f"'{folder}' is not a folder."
    files = sorted(f for f in folder.iterdir() if f.is_file())
    if not files:
        return f"{folder} mein koi file nahi hai."
    date = datetime.now().strftime("%Y%m%d")
    planned: list[tuple[Path, Path]] = []
    for i, f in enumerate(files, 1):
        name = f.stem
        if find:
            name = name.replace(find, replace)
        new = (pattern.replace("{n}", str(i))
               .replace("{name}", name)
               .replace("{date}", date)
               .replace("{ext}", f.suffix))
        new = re.sub(r'[<>:"/\\|?*]', "_", new)
        if not new:
            continue
        dest = folder / new
        if dest != f:
            planned.append((f, dest))
    if not planned:
        return "Koi rename nahi banta — pattern check karein."
    if preview or ctx.dry_run:
        lines = [f"Preview — {len(planned)} rename(s) in {folder}:"]
        lines += [f"  • {a.name} -> {b.name}" for a, b in planned[:20]]
        if len(planned) > 20:
            lines.append(f"  ... and {len(planned) - 20} more")
        return "\n".join(lines)
    if not ctx.confirm(f"Rename {len(planned)} file(s) in {folder}?"):
        return "Bulk rename cancelled — confirmation nahi mili."
    done = 0
    moves: list[tuple[str, str]] = []
    for src, dst in planned:
        try:
            shutil.move(str(src), str(dst))
            moves.append((str(dst), str(src)))
            done += 1
        except Exception:
            pass
    _save_undo(ctx, "bulk_rename", moves)
    return (f"Renamed {done}/{len(planned)} file(s). "
            "Undo ke liye 'bulk rename undo' kahein.")


# ── system_cleanup ─────────────────────────────────────────────────────────

def system_cleanup(ctx, p: dict) -> str:
    action = str(p.get("action") or "sweep").strip().lower()
    if action == "empty_recycle_bin":
        if not ctx.confirm("Recycle Bin khaali kar doon? Ye wapas nahi aayega."):
            return "Recycle Bin khaali karna cancelled."
        if ctx.dry_run:
            return "[dry-run] Would empty the Recycle Bin."
        if WINDOWS:
            code, _, err = run_command(
                ["powershell", "-NoProfile", "-Command",
                 "Clear-RecycleBin -Force -ErrorAction SilentlyContinue"],
                timeout=60)
            return ("Recycle Bin khaali kar di." if code == 0
                    else f"Recycle Bin khaali nahi hua: {err[:200]}")
        trash = Path.home() / ".local" / "share" / "Trash" / "files"
        count = 0
        if trash.exists():
            for item in trash.iterdir():
                try:
                    if item.is_dir():
                        shutil.rmtree(item)
                    else:
                        item.unlink()
                    count += 1
                except Exception:
                    pass
        return f"Trash khaali kar di — {count} item(s) removed."
    # temp sweep
    temp_dirs = []
    if WINDOWS:
        for var in ("TEMP", "TMP"):
            if os.environ.get(var):
                temp_dirs.append(Path(os.environ[var]))
        temp_dirs.append(Path(os.environ.get("LOCALAPPDATA", "")) / "Temp")
    else:
        temp_dirs.append(Path("/tmp"))
        temp_dirs.append(Path.home() / ".cache")
    freed = 0
    removed = 0
    skipped = 0
    for d in temp_dirs:
        if not d.is_dir():
            continue
        for item in list(d.iterdir()):
            try:
                if item.is_dir():
                    size = sum(f.stat().st_size for f in item.rglob("*")
                               if f.is_file())
                    if ctx.dry_run:
                        freed += size
                        removed += 1
                        continue
                    shutil.rmtree(item)
                else:
                    size = item.stat().st_size
                    if ctx.dry_run:
                        freed += size
                        removed += 1
                        continue
                    item.unlink()
                freed += size
                removed += 1
            except Exception:
                skipped += 1
    if ctx.dry_run:
        return (f"[dry-run] Would free ~{freed // 1024 // 1024} MB "
                f"({removed} items, {skipped} in use — skipped).")
    return (f"Cleanup done: ~{freed // 1024 // 1024} MB freed, "
            f"{removed} item(s) removed, {skipped} in-use skipped.")


# ── file_processor ─────────────────────────────────────────────────────────

def file_processor(ctx, p: dict) -> str:
    target = Path(str(p.get("path") or "")).expanduser()
    if not target.is_file():
        return f"'{target}' is not a file."
    try:
        size = target.stat().st_size
    except Exception as exc:
        return f"File nahi parh saka: {exc}"
    suffix = target.suffix.lower()
    if suffix in (".txt", ".md", ".json", ".csv", ".py", ".js", ".html",
                  ".css", ".log"):
        try:
            text = target.read_text(encoding="utf-8", errors="replace")
        except Exception as exc:
            return f"File nahi parh saka: {exc}"
        lines = text.splitlines()
        return (f"{target.name}: {size:,} bytes, {len(lines)} lines. "
                f"First 2000 chars:\n{text[:2000]}")
    return (f"{target.name}: {size:,} bytes ({suffix or 'no extension'}). "
            "Is file type ka text preview nahi hai — sirf text/code files "
            "ka preview milta hai.")
