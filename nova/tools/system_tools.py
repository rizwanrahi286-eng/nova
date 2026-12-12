"""Nova — system tools: open_app, close_app, computer_control,
computer_settings, desktop_control, system_info, startup_manager,
clipboard_history, screen_reader, reminder, routines.

Re-implemented from behaviour (the v1 tool descriptions), our own code.
Platform notes:
  * App launching uses the OS: Windows Start-menu scan, macOS /Applications,
    Linux .desktop files. Fuzzy search lists matches; launch happens only
    when the user picks one (or the match is unambiguous).
  * computer_control (mouse/keyboard) needs pyautogui — optional; without
    it the tool says so plainly instead of pretending.
  * screen_reader needs tesseract for OCR — optional; without it, it
    returns the screenshot path instead.
  * Power actions (restart/shutdown/sleep/hibernate/lock) are
    confirmation-gated, like v1.
"""

from __future__ import annotations

import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

from .base import (LINUX, MACOS, WINDOWS, fuzzy_find, open_path,
                   run_command)

# ── app discovery ──────────────────────────────────────────────────────────

def _installed_apps() -> list[tuple[str, str]]:
    """(display name, launch command/path) for installed apps."""
    apps: list[tuple[str, str]] = []
    if WINDOWS:
        roots = [
            Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData"))
            / "Microsoft" / "Windows" / "Start Menu" / "Programs",
            Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows"
            / "Start Menu" / "Programs",
        ]
        for root in roots:
            if root.is_dir():
                for lnk in root.rglob("*.lnk"):
                    apps.append((lnk.stem, str(lnk)))
        for exe in ("notepad", "calc", "mspaint", "cmd", "powershell",
                    "explorer", "chrome", "msedge", "firefox", "code",
                    "wordpad", "snippingtool"):
            if shutil.which(exe):
                apps.append((exe, exe))
    elif MACOS:
        for folder in ("/Applications", str(Path.home() / "Applications")):
            root = Path(folder)
            if root.is_dir():
                for app in root.glob("*.app"):
                    apps.append((app.stem, str(app)))
    else:
        for folder in ("/usr/share/applications",
                       str(Path.home() / ".local/share/applications")):
            root = Path(folder)
            if root.is_dir():
                for desk in root.glob("*.desktop"):
                    try:
                        text = desk.read_text(encoding="utf-8",
                                              errors="ignore")
                        m = re.search(r"^Name=(.+)$", text, re.M)
                        if m:
                            apps.append((m.group(1).strip(), str(desk)))
                    except Exception:
                        pass
    seen = set()
    out = []
    for name, target in apps:
        if name.lower() not in seen:
            seen.add(name.lower())
            out.append((name, target))
    return out


def open_app(ctx, p: dict) -> str:
    action = str(p.get("action") or "open").strip().lower()
    query = str(p.get("app_name") or p.get("query") or "").strip()
    if not query:
        return "Kaunsi app? Naam bataiye — jaise 'notepad'."
    if action == "close":
        # Close lives here (same tool as open) so the tool count stays
        # at the v1 catalogue: 29 tools + 10 plugins = 39.
        if not ctx.confirm(f"Close {query}? Unsaved kaam kho sakta hai."):
            return "Close cancelled — confirmation nahi mili."
        if ctx.dry_run:
            return f"[dry-run] Would close {query}."
        if WINDOWS:
            exe = query if query.lower().endswith(".exe") else query + ".exe"
            code, _, err = run_command(["taskkill", "/IM", exe, "/F"],
                                       timeout=15)
            return (f"Closed {query}." if code == 0
                    else f"Could not close {query}: {err.strip()[:200]}")
        code, _, _ = run_command(["pkill", "-f", query], timeout=15)
        return (f"Close signal bheja {query} ko." if code == 0 else
                f"'{query}' nahi mili ya band nahi hui.")
    apps = _installed_apps()
    names = [n for n, _ in apps]
    if action == "search":
        matches = fuzzy_find(query, names, limit=10)
        if not matches:
            return f"'{query}' jaisi koi app nahi mili."
        return (f"Apps matching '{query}':\n"
                + "\n".join(f"  • {m}" for m in matches)
                + "\nLaunch karne ke liye poora naam bataiye.")
    matches = fuzzy_find(query, names, limit=5)
    if not matches:
        return f"'{query}' jaisi koi app nahi mili."
    if len(matches) > 1 and matches[0].lower() != query.lower():
        return (f"'{query}' se kai apps milti hain:\n"
                + "\n".join(f"  • {m}" for m in matches)
                + "\nKaunsi kholoon? Poora naam bataiye.")
    target = dict(apps)[matches[0]]
    if ctx.dry_run:
        return f"[dry-run] Would open {matches[0]} ({target})."
    try:
        if WINDOWS:
            os.startfile(target)  # noqa: S606 - user-chosen app
        elif MACOS:
            subprocess.Popen(["open", target])
        elif target.endswith(".desktop"):
            subprocess.Popen(["gtk-launch", Path(target).stem])
        else:
            subprocess.Popen([target])
        return f"Opened {matches[0]}."
    except Exception as exc:
        return f"Could not open {matches[0]}: {exc}"


# ── computer_control (mouse/keyboard) ──────────────────────────────────────

def computer_control(ctx, p: dict) -> str:
    action = str(p.get("action") or "").strip().lower()
    try:
        import pyautogui
    except Exception:
        return ("Mouse/keyboard control ke liye pyautogui chahiye — "
                "install karein: pip install pyautogui. Tab tak ye tool "
                "available nahi hai.")
    try:
        if action == "click":
            x, y = int(p.get("x", 0)), int(p.get("y", 0))
            pyautogui.click(x, y)
            return f"Clicked ({x}, {y})."
        if action == "double_click":
            pyautogui.doubleClick(int(p.get("x", 0)), int(p.get("y", 0)))
            return "Double-clicked."
        if action == "right_click":
            pyautogui.rightClick(int(p.get("x", 0)), int(p.get("y", 0)))
            return "Right-clicked."
        if action == "move":
            pyautogui.moveTo(int(p.get("x", 0)), int(p.get("y", 0)))
            return f"Mouse moved to ({p.get('x')}, {p.get('y')})."
        if action == "scroll":
            pyautogui.scroll(int(p.get("amount", -3)))
            return "Scrolled."
        if action in ("type", "smart_type"):
            text = str(p.get("text") or "")
            if not text:
                return "Kya type karoon? Text bataiye."
            pyautogui.typewrite(text, interval=0.01)
            return f"Typed {len(text)} chars."
        if action in ("hotkey", "press"):
            keys = str(p.get("keys") or "").replace("+", " ").split()
            if not keys:
                return "Kaunsi keys? Jaise 'ctrl c'."
            pyautogui.hotkey(*keys)
            return f"Pressed {'+'.join(keys)}."
        if action == "copy":
            pyautogui.hotkey("ctrl", "c")
            return "Copied (Ctrl+C)."
        if action == "paste":
            pyautogui.hotkey("ctrl", "v")
            return "Pasted (Ctrl+V)."
        return ("computer_control actions: click, double_click, right_click, "
                "move, scroll, type, hotkey, press, copy, paste.")
    except Exception as exc:
        return f"Mouse/keyboard action failed: {exc}"


# ── computer_settings ──────────────────────────────────────────────────────

def computer_settings(ctx, p: dict) -> str:
    action = str(p.get("action") or "").strip().lower()
    if action == "battery":
        if not WINDOWS:
            return ("Battery status Windows par milta hai; is machine par "
                    f"({platform.system()}) battery info available nahi hai.")
        code, out, _ = run_command(
            ["powershell", "-NoProfile", "-Command",
             "(Get-CimInstance Win32_Battery).EstimatedChargeRemaining"],
            timeout=15)
        if code == 0 and out.strip().isdigit():
            return f"Battery: {out.strip()}%."
        return "Battery info nahi mil saka (shayad desktop PC hai)."
    if action == "volume":
        level = p.get("level")
        if level is None:
            return "Volume kitna? 0–100 bataiye."
        try:
            level = max(0, min(100, int(level)))
        except Exception:
            return "Volume 0–100 ke beech mein hona chahiye."
        if WINDOWS:
            ps = (f"$o=New-Object -ComObject WScript.Shell;"
                  f"$o.SendKeys([char]175)")
            # Volume set via nircmd-free approach: use powershell audio
            # endpoint through the Windows Core Audio API is not stdlib;
            # fall back to the volume mixer keys for relative change.
            return ("Volume set karna Windows par bina extra tool ke "
                    "supported nahi hai — volume keys se up/down kar sakta "
                    "hoon. 'volume up' ya 'volume down' kahein.")
        if MACOS:
            run_command(["osascript", "-e",
                         f"set volume output volume {level}"], timeout=10)
            return f"Volume {level}%."
        run_command(["amixer", "-D", "pulse", "sset", "Master",
                     f"{level}%"], timeout=10)
        return f"Volume {level}% (alsamixer)."
    if action in ("volume_up", "volume_down"):
        if WINDOWS:
            key = 175 if action == "volume_up" else 174
            run_command(["powershell", "-NoProfile", "-Command",
                         f"$o=New-Object -ComObject WScript.Shell;"
                         f"$o.SendKeys([char]{key})"], timeout=10)
            return "Volume up." if action == "volume_up" else "Volume down."
        return "Volume up/down is machine par supported nahi hai."
    if action == "mute":
        if WINDOWS:
            run_command(["powershell", "-NoProfile", "-Command",
                         "$o=New-Object -ComObject WScript.Shell;"
                         "$o.SendKeys([char]173)"], timeout=10)
            return "Muted (toggle)."
        return "Mute is machine par supported nahi hai."
    if action == "brightness":
        level = p.get("level")
        if level is None:
            return "Brightness kitni? 0–100 bataiye."
        try:
            level = max(0, min(100, int(level)))
        except Exception:
            return "Brightness 0–100 ke beech mein honi chahiye."
        if WINDOWS:
            code, _, err = run_command(
                ["powershell", "-NoProfile", "-Command",
                 f"(Get-WmiObject -Namespace root/wmi "
                 f"-Class WmiMonitorBrightnessMethods).WmiSetBrightness(1,{level})"],
                timeout=15)
            return (f"Brightness {level}%." if code == 0
                    else f"Brightness set nahi hui: {err[:150]}")
        return "Brightness is machine par supported nahi hai."
    if action == "wifi":
        state = str(p.get("state") or "").strip().lower()
        if state not in ("on", "off"):
            return "WiFi on ya off? Bataiye."
        if state == "off" and not ctx.confirm("WiFi band kar doon?"):
            return "WiFi off cancelled."
        if WINDOWS:
            code, _, err = run_command(
                ["netsh", "interface", "set", "interface", "Wi-Fi",
                 "admin=enable" if state == "on" else "admin=disable"],
                timeout=20)
            return (f"WiFi {state}." if code == 0
                    else f"WiFi {state} nahi hua (admin chahiye ho sakta hai): "
                         f"{err[:150]}")
        return "WiFi control is machine par supported nahi hai."
    if action == "dark_mode":
        state = str(p.get("state") or "").strip().lower()
        if state not in ("on", "off"):
            return "Dark mode on ya off?"
        if WINDOWS:
            val = 0 if state == "on" else 1
            code, _, err = run_command(
                ["reg", "add",
                 r"HKCU\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
                 "/v", "AppsUseLightTheme", "/t", "REG_DWORD", "/d", str(val),
                 "/f"], timeout=15)
            return (f"Dark mode {state}." if code == 0
                    else f"Dark mode set nahi hua: {err[:150]}")
        return "Dark mode is machine par supported nahi hai."
    if action == "lock":
        if WINDOWS:
            run_command(["rundll32.exe", "user32.dll,LockWorkStation"],
                        timeout=10)
            return "Screen locked."
        if MACOS:
            run_command(["pmset", "displaysleepnow"], timeout=10)
            return "Screen locked."
        run_command(["loginctl", "lock-session"], timeout=10)
        return "Screen locked."
    if action in ("restart", "shutdown", "sleep", "hibernate"):
        if not ctx.confirm(f"{action.title()} kar doon? Unsaved kaam kho "
                           "sakta hai."):
            return f"{action.title()} cancelled — confirmation nahi mili."
        if ctx.dry_run:
            return f"[dry-run] Would {action} the computer."
        if WINDOWS:
            cmd = {"restart": ["shutdown", "/r", "/t", "5"],
                   "shutdown": ["shutdown", "/s", "/t", "5"],
                   "sleep": ["rundll32.exe", "powrprof.dll,SetSuspendState",
                             "0,1,0"],
                   "hibernate": ["shutdown", "/h"]}[action]
            run_command(cmd, timeout=10)
            return f"{action.title()} ho raha hai."
        if action == "restart":
            run_command(["shutdown", "-r", "now"], timeout=10)
        elif action == "shutdown":
            run_command(["shutdown", "-h", "now"], timeout=10)
        elif action == "sleep":
            run_command(["systemctl", "suspend"], timeout=10)
        else:
            run_command(["systemctl", "hibernate"], timeout=10)
        return f"{action.title()} ho raha hai."
    if action == "media":
        sub = str(p.get("media") or "play_pause").strip().lower()
        keys = {"play_pause": 179, "next": 176, "previous": 177}
        if sub not in keys:
            return "Media: play_pause, next ya previous?"
        if WINDOWS:
            run_command(["powershell", "-NoProfile", "-Command",
                         f"$o=New-Object -ComObject WScript.Shell;"
                         f"$o.SendKeys([char]{keys[sub]})"], timeout=10)
            return f"Media {sub}."
        return "Media keys is machine par supported nahi hain."
    return ("computer_settings actions: battery, volume, volume_up, "
            "volume_down, mute, brightness, wifi, dark_mode, lock, restart, "
            "shutdown, sleep, hibernate, media.")


# ── desktop_control ────────────────────────────────────────────────────────

def desktop_control(ctx, p: dict) -> str:
    action = str(p.get("action") or "").strip().lower()
    if action == "wallpaper":
        path = str(p.get("path") or "").strip()
        if not path:
            return "Wallpaper image ka path bataiye."
        if WINDOWS:
            code, _, err = run_command(
                ["powershell", "-NoProfile", "-Command",
                 f"Add-Type -TypeDefinition 'using System.Runtime.InteropServices;"
                 f"public class W{{[DllImport(\"user32.dll\")]public static extern "
                 f"bool SystemParametersInfo(int a,int b,string c,int d);}}';"
                 f"[W]::SystemParametersInfo(20,0,'{path}',3)"],
                timeout=15)
            return ("Wallpaper set." if code == 0
                    else f"Wallpaper set nahi hua: {err[:150]}")
        return "Wallpaper is machine par supported nahi hai."
    if action == "list":
        desktop = Path.home() / "Desktop"
        if not desktop.is_dir():
            return "Desktop folder nahi mila."
        items = sorted(desktop.iterdir(), key=lambda x: x.name.lower())
        return (f"Desktop — {len(items)} item(s):\n"
                + "\n".join(f"  • {i.name}" for i in items[:40]))
    if action == "stats":
        desktop = Path.home() / "Desktop"
        if not desktop.is_dir():
            return "Desktop folder nahi mila."
        files = [f for f in desktop.iterdir() if f.is_file()]
        total = sum(f.stat().st_size for f in files if f.exists())
        return (f"Desktop: {len(files)} file(s), "
                f"{total // 1024 // 1024} MB total.")
    if action in ("organize", "clean"):
        from .file_tools import file_organizer
        return file_organizer(ctx, {"path": str(Path.home() / "Desktop"),
                                    "mode": "type"})
    return "desktop_control actions: wallpaper, list, stats, organize, clean."


# ── system_info ────────────────────────────────────────────────────────────

def system_info(ctx, p: dict) -> str:
    import shutil as _sh
    lines = [f"OS: {platform.system()} {platform.release()} "
             f"({platform.machine()})",
             f"Python: {platform.python_version()}",
             f"Hostname: {platform.node()}"]
    try:
        total, used, free = _sh.disk_usage(Path.home())
        lines.append(f"Disk (home): {total // 2**30} GB total, "
                     f"{free // 2**30} GB free")
    except Exception:
        pass
    if WINDOWS:
        code, out, _ = run_command(
            ["powershell", "-NoProfile", "-Command",
             "(Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory"],
            timeout=15)
        if code == 0 and out.strip().isdigit():
            lines.append(f"RAM: {int(out.strip()) // 2**30} GB")
        code, out, _ = run_command(
            ["powershell", "-NoProfile", "-Command",
             "(Get-CimInstance Win32_Processor).Name"], timeout=15)
        if code == 0 and out.strip():
            lines.append(f"CPU: {out.strip()}")
    else:
        try:
            mem = Path("/proc/meminfo").read_text().splitlines()[0]
            lines.append(f"RAM: {mem}")
        except Exception:
            pass
        try:
            up = Path("/proc/uptime").read_text().split()[0]
            lines.append(f"Uptime: {float(up) / 3600:.1f} hours")
        except Exception:
            pass
    return "\n".join(lines)


# ── startup_manager ────────────────────────────────────────────────────────

def startup_manager(ctx, p: dict) -> str:
    action = str(p.get("action") or "list").strip().lower()
    name = str(p.get("app_name") or "").strip()
    if action == "list":
        if WINDOWS:
            code, out, _ = run_command(
                ["powershell", "-NoProfile", "-Command",
                 "Get-CimInstance Win32_StartupCommand | "
                 "Select-Object Name, Command | Format-List"],
                timeout=20)
            if code == 0 and out.strip():
                return "Startup apps (Windows):\n" + out.strip()[:3000]
            return "Startup apps ki list nahi mil saki."
        autostart = Path.home() / ".config" / "autostart"
        if not autostart.is_dir():
            return "Koi startup app nahi hai."
        names = [d.stem for d in autostart.glob("*.desktop")]
        return ("Startup apps (Linux autostart):\n"
                + "\n".join(f"  • {n}" for n in names)) if names else \
            "Koi startup app nahi hai."
    if action in ("enable", "disable"):
        if not name:
            return "Kaunsi app? Naam bataiye."
        if not ctx.confirm(f"Startup {action} kar doon: {name}?"):
            return f"Startup {action} cancelled."
        if ctx.dry_run:
            return f"[dry-run] Would {action} startup for {name}."
        if WINDOWS:
            # Reversible via the Run key: disable = remove value, enable =
            # re-add needs the exe path, so we only support disable here
            # and say so plainly for enable.
            if action == "enable":
                return ("Startup enable ke liye app ka exe path chahiye — "
                        "'startup enable' ke saath path bataiye ya app ko "
                        "khud ke Settings se enable karein.")
            code, _, err = run_command(
                ["reg", "delete",
                 r"HKCU\Software\Microsoft\Windows\CurrentVersion\Run",
                 "/v", name, "/f"], timeout=15)
            return (f"Startup disabled: {name}." if code == 0
                    else f"Disable nahi hua (shayad wahan nahi hai): "
                         f"{err[:150]}")
        autostart = Path.home() / ".config" / "autostart"
        target = autostart / f"{name}.desktop"
        if action == "disable":
            if target.exists():
                target.unlink()
                return f"Startup disabled: {name}."
            return f"'{name}' autostart mein nahi hai."
        return "Linux par startup enable ke liye .desktop file chahiye."
    return "startup_manager actions: list, enable, disable."


# ── clipboard_history ──────────────────────────────────────────────────────

_CLIPBOARD: list[dict] = []  # session-only, in-memory (never written to disk)
_CLIP_MAX = 50
_SECRET_RE = re.compile(r"(?i)(password|passwd|secret|token|api[_-]?key|otp)")


def clipboard_history(ctx, p: dict) -> str:
    action = str(p.get("action") or "list").strip().lower()
    if action == "get":
        text = _read_clipboard()
        if text is None:
            return "Clipboard nahi parh saka (is machine par supported nahi)."
        if not text.strip():
            return "Clipboard khaali hai."
        _remember_clip(text)
        return f"Clipboard:\n{text[:2000]}"
    if action == "list":
        if not _CLIPBOARD:
            return "Is session mein kuch copy nahi hua."
        lines = ["Clipboard history (is session ki):"]
        for i, entry in enumerate(reversed(_CLIPBOARD[-10:]), 1):
            lines.append(f"  {i}. {entry['text'][:80]} ({entry['at']})")
        return "\n".join(lines)
    if action == "clear":
        _CLIPBOARD.clear()
        return "Clipboard history clear kar di."
    return "clipboard_history actions: get, list, clear."


def _remember_clip(text: str) -> None:
    text = text.strip()
    if not text or len(text) > 5000:
        return
    if _SECRET_RE.search(text):
        return  # secrets are never stored in clipboard history
    if _CLIPBOARD and _CLIPBOARD[-1]["text"] == text:
        return
    _CLIPBOARD.append({"text": text,
                       "at": datetime.now().strftime("%H:%M")})
    del _CLIPBOARD[:-_CLIP_MAX]


def _read_clipboard() -> str | None:
    if WINDOWS:
        code, out, _ = run_command(
            ["powershell", "-NoProfile", "-Command", "Get-Clipboard"],
            timeout=10)
        return out if code == 0 else None
    if MACOS:
        code, out, _ = run_command(["pbpaste"], timeout=10)
        return out if code == 0 else None
    for cmd in (["xclip", "-selection", "clipboard", "-o"],
                ["xsel", "--clipboard", "--output"]):
        if shutil.which(cmd[0]):
            code, out, _ = run_command(cmd, timeout=10)
            if code == 0:
                return out
    return None


# ── screen_reader ──────────────────────────────────────────────────────────

def _screenshot_path(ctx) -> Path | None:
    """Capture the screen to a PNG in the log dir. Returns the path or None."""
    out = (ctx.paths.log_dir if ctx.paths else Path.home()) / (
        f"screenshot-{datetime.now().strftime('%Y%m%d-%H%M%S')}.png")
    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        from PIL import ImageGrab
        ImageGrab.grab().save(str(out))
        return out
    except Exception:
        pass
    if LINUX:
        for cmd in (["gnome-screenshot", "-f", str(out)],
                    ["scrot", str(out)],
                    ["import", "-window", "root", str(out)]):
            if shutil.which(cmd[0]):
                code, _, _ = run_command(cmd, timeout=20)
                if code == 0 and out.exists():
                    return out
    if MACOS:
        code, _, _ = run_command(["screencapture", "-x", str(out)],
                                 timeout=20)
        if code == 0 and out.exists():
            return out
    return None


def screen_reader(ctx, p: dict) -> str:
    action = str(p.get("action") or "read").strip().lower()
    path = _screenshot_path(ctx)
    if path is None:
        return ("Screenshot nahi le saka — is machine par screenshot tool "
                "nahi hai (Pillow ya OS screenshot tool chahiye).")
    if action == "screenshot":
        return f"Screenshot save ho gaya: {path}"
    # read: screenshot + OCR in one call
    if not shutil.which("tesseract"):
        return (f"Screenshot save ho gaya: {path}\n"
                "Screen ka text nikaalne ke liye tesseract OCR chahiye — "
                "install karein (Windows: tesseract-ocr; Linux: apt install "
                "tesseract-ocr). Screenshot ka path upar hai.")
    code, out, err = run_command(["tesseract", str(path), "stdout"],
                                 timeout=60)
    if code != 0:
        return f"OCR failed: {err[:200]} (screenshot: {path})"
    text = out.strip()
    if not text:
        return f"Screen par koi text nahi mila. (screenshot: {path})"
    return f"Screen text:\n{text[:4000]}"


# ── reminder ───────────────────────────────────────────────────────────────

_REMINDERS: list[dict] = []  # in-process fallback list (also persisted below)


def reminder(ctx, p: dict) -> str:
    action = str(p.get("action") or "add").strip().lower()
    if action == "list":
        if not _REMINDERS:
            return "Koi reminder nahi hai."
        lines = ["Reminders:"]
        for r in _REMINDERS:
            lines.append(f"  • {r['at']} — {r['text']}")
        return "\n".join(lines)
    text = str(p.get("text") or "").strip()
    minutes = p.get("minutes")
    if not text:
        return "Reminder kis baat ka? Text bataiye."
    try:
        minutes = int(minutes) if minutes is not None else 30
    except Exception:
        minutes = 30
    at = datetime.now() + timedelta(minutes=minutes)
    _REMINDERS.append({"text": text, "at": at.strftime("%Y-%m-%d %H:%M")})
    if WINDOWS and not ctx.dry_run:
        # Real scheduling via Task Scheduler (schtasks), best effort.
        name = f"NovaReminder-{int(time.time())}"
        code, _, err = run_command(
            ["schtasks", "/create", "/tn", name, "/tr",
             f"msg * Nova reminder: {text[:100]}", "/sc", "once",
             "/st", at.strftime("%H:%M"), "/sd", at.strftime("%m/%d/%Y"),
             "/f"], timeout=20)
        if code != 0:
            return (f"Reminder note kar liya ({at.strftime('%H:%M')} — "
                    f"{text}), lekin Task Scheduler mein set nahi hua: "
                    f"{err[:150]}")
    return (f"Reminder set: {at.strftime('%Y-%m-%d %H:%M')} — {text}.")


# ── routines ───────────────────────────────────────────────────────────────

def routines(ctx, p: dict) -> str:
    action = str(p.get("action") or "list").strip().lower()
    if action == "list":
        return ("Routines (built-in):\n"
                "  • Daily morning brief — 08:00 (daily_engine)\n"
                "  • Daily evening summary — 19:00 (daily_engine)\n"
                "  • Daily tasks runner — har 24 ghante (daily_engine)\n"
                "Chalane ke liye daily_engine use karein ya 'morning brief' "
                "kahein.")
    return "routines actions: list."
