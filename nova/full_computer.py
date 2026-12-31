"""Full computer functionality for Nova (2026-12-21).

Muhammad's order: Nova must actually DO computer work like an
agent/Jarvis — open the browser/app, detect if it is already open
and bring it to front instead of launching a duplicate, open a new
tab and search, open files, type and click — from one voice/text
command. No "mujhe limit di hui hai, main browser nahi khol sakta"
refusals: commands are parsed deterministically in code and routed
here BEFORE the model, so the model can never refuse them.

Safety shape stays: send / delete / pay pause for Safety Guard
approval (handled by the computer_control plugin wrapper); every
other action runs at once and is audit-logged.

Backend is injectable (`backend=` / session_memory["full_backend"])
so tests run headless with a fake desktop and never touch the real
machine. The real backend uses only the OS: process/window
detection (tasklist + Win32 EnumWindows on Windows, pgrep/wmctrl/
xdotool on Linux, pgrep/osascript on macOS), launching via the
installed-app scan, browser --new-tab, pyautogui when present with
Win32 SendKeys/mouse_event and xdotool fallbacks for type/click.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import urllib.parse
import webbrowser
from pathlib import Path

WINDOWS = sys.platform.startswith("win")
MACOS = sys.platform == "darwin"
LINUX = sys.platform.startswith("linux")

BROWSERS = {
    "brave": ("brave", "brave.exe"),
    "chrome": ("chrome", "chrome.exe"),
    "google chrome": ("chrome", "chrome.exe"),
    "edge": ("msedge", "msedge.exe"),
    "microsoft edge": ("msedge", "msedge.exe"),
    "firefox": ("firefox", "firefox.exe"),
    "opera": ("opera", "opera.exe"),
}
_BROWSER_WORDS = ("browser", "brave", "chrome", "edge", "firefox",
                  "opera")
_OPEN_WORDS = ("kholo", "open", "chalao", "start", "launch",
               "samne lao", "front par lao", "dikhao")
_SEARCH_WORDS = ("search karo", "search kar", "search", "talash",
                 "dhoondo", "google karo", "google par")

# Well-known sites: "youtube kholo" must open YouTube in the
# browser, not try to launch a "youtube" executable and fail
# (2026-12-23 practical fix).
KNOWN_SITES = {
    "youtube": "https://www.youtube.com",
    "google": "https://www.google.com",
    "gmail": "https://mail.google.com",
    "whatsapp": "https://web.whatsapp.com",
    "facebook": "https://www.facebook.com",
    "instagram": "https://www.instagram.com",
    "twitter": "https://x.com",
    "x": "https://x.com",
    "github": "https://github.com",
    "chatgpt": "https://chatgpt.com",
    "weblitex": "https://weblitex.com",
    "linkedin": "https://www.linkedin.com",
    "telegram": "https://web.telegram.org",
    "tiktok": "https://www.tiktok.com",
    "netflix": "https://www.netflix.com",
    "amazon": "https://www.amazon.com",
    "wikipedia": "https://www.wikipedia.org",
    "maps": "https://maps.google.com",
    "google maps": "https://maps.google.com",
}

# Well-known apps -> real executable / URI per platform. "calculator
# kholo" launching "calculator" never worked on Windows (calc.exe);
# "vs code" -> code; "settings" -> ms-settings: URI.
KNOWN_APPS = {
    "notepad": "notepad",
    "calculator": "calc",
    "calc": "calc",
    "paint": "mspaint",
    "explorer": "explorer",
    "file explorer": "explorer",
    "files": "explorer",
    "task manager": "taskmgr",
    "cmd": "cmd",
    "command prompt": "cmd",
    "powershell": "powershell",
    "terminal": "wt",
    "word": "winword",
    "ms word": "winword",
    "microsoft word": "winword",
    "excel": "excel",
    "powerpoint": "powerpnt",
    "vs code": "code",
    "vscode": "code",
    "visual studio code": "code",
    "settings": "ms-settings:",
    "camera": "microsoft.windows.camera:",
    "photos": "ms-photos:",
    "store": "ms-windows-store:",
    "microsoft store": "ms-windows-store:",
    "snipping tool": "snippingtool",
    "wordpad": "wordpad",
    "control panel": "control",
    "registry editor": "regedit",
    "device manager": "devmgmt.msc",
}


# -- command parsing (deterministic, EN + Roman Urdu) -------------------------

def parse_command(text: str) -> dict | None:
    """Plain words -> full-computer action, or None (not a computer
    command; caller continues normal routing). Never guesses a
    sensitive action into a safe one."""
    raw = (text or "").strip()
    low = raw.lower().strip(" .!")
    if not low or "demo" in low:
        return None
    # Agent-team / chain / routine commands are not computer
    # commands ("team plan: research ..." used to parse as a web
    # search because "research" contains "search").
    if low.startswith(("team plan", "team run", "task chain",
                       "routine", "template ")):
        return None

    # Click at coordinates: "click 500 300" / "500,300 par click karo"
    m = re.search(r"click\D{0,12}(\d{2,4})\D+(\d{2,4})", low) or \
        re.search(r"(\d{2,4})\s*[,x]\s*(\d{2,4})\D{0,12}click", low)
    if m:
        return {"kind": "click", "x": int(m.group(1)),
                "y": int(m.group(2))}

    # Type text: likho/type "..." or likho <words>
    m = re.search(r"(?:likho|type karo|type|write)\s*[:\-]?\s*"
                  r"[\"'“](.+?)[\"'”]", raw, re.I)
    if m and any(w in low for w in ("likho", "type", "write")):
        return {"kind": "type", "text": m.group(1).strip()}

    browser = next((b for b in _BROWSER_WORDS
                    if re.search(rf"\b{re.escape(b)}\b", low)), None)

    # Search: "browser mein X search karo", "google par X search",
    # "X search karo browser mein", "new tab mein X"
    if re.search(r"\b(search|talash|dhoondo)\b", low) \
            or "google karo" in low or "google par" in low \
            or "new tab" in low:
        query = _extract_query(raw, low)
        if query:
            return {"kind": "search", "query": query,
                    "browser": browser}
        if browser or "tab" in low:
            return {"kind": "new_tab", "browser": browser}

    # Open a website: "youtube.com kholo" / "weblitex.com open karo"
    m = re.search(r"([\w.-]+\.(?:com|pk|org|net|io|ai|co)(?:/\S*)?)",
                  low)
    if m and any(w in low for w in _OPEN_WORDS + ("par jao", "khul")):
        return {"kind": "open_url", "url": m.group(1),
                "browser": browser}

    # Open browser / app / file
    if any(w in low for w in _OPEN_WORDS):
        if browser:
            return {"kind": "open_browser", "browser": browser}
        m = re.search(r"(?:file|document)\s+(.+?)(?:\s+kholo|\s+open|$)",
                      low)
        if m:
            return {"kind": "open_file", "name": m.group(1).strip()}
        app = _extract_app(low)
        if app:
            site = KNOWN_SITES.get(app)
            if site:
                return {"kind": "open_url", "url": site,
                        "browser": browser, "site": app}
            return {"kind": "open_app", "app": app}

    # Bare "browser kholo" variants without open word list hit
    if browser and len(low.split()) <= 4:
        return {"kind": "open_browser", "browser": browser}
    return None


def _extract_query(raw: str, low: str) -> str:
    m = re.search(r"[\"'“](.+?)[\"'”]", raw)
    if m:
        return m.group(1).strip()
    q = low
    for junk in ("browser mein", "browser me", "new tab mein",
                 "new tab me", "new tab", "google par", "google pe",
                 "search karo", "search kar do", "search kar",
                 "search", "talash karo", "dhoondo", "nova",
                 "brave mein", "chrome mein", "edge mein",
                 "firefox mein", "please", "zara"):
        q = q.replace(junk, " ")
    q = re.sub(r"\s+", " ", q).strip(" .,!?")
    # "X ko search" leftovers
    q = re.sub(r"\s+ko$", "", q)
    return q


def _extract_app(low: str) -> str:
    m = re.search(r"^(.+?)\s+(?:kholo|open karo|open|chalao|start karo|"
                  r"launch karo)\b", low)
    if not m:
        m = re.search(r"(?:kholo|open karo|open|chalao)\s+(.+)$", low)
    if not m:
        return ""
    app = m.group(1).strip()
    app = re.sub(r"^(nova|please|zara|mera|meri)\s+", "", app)
    app = re.sub(r"\s+(app|application)$", "", app)
    return app if 1 < len(app) <= 40 else ""


# -- real OS backend ------------------------------------------------------------

class RealBackend:
    """Actual desktop. Every method returns (ok, detail) and never
    raises — failure is reported plainly, never faked."""

    def running_processes(self) -> list[str]:
        try:
            if WINDOWS:
                out = subprocess.run(
                    ["tasklist", "/fo", "csv", "/nh"],
                    capture_output=True, text=True, timeout=15).stdout
                return [line.split('","')[0].strip('"').lower()
                        for line in out.splitlines() if line.strip()]
            out = subprocess.run(["ps", "-eo", "comm="],
                                 capture_output=True, text=True,
                                 timeout=15).stdout
            return [Path(p.strip()).name.lower()
                    for p in out.splitlines() if p.strip()]
        except Exception:
            return []

    def is_running(self, exe_names) -> bool:
        procs = self.running_processes()
        return any(any(exe.lower() in p for p in procs)
                   for exe in exe_names)

    def focus(self, title_hint: str) -> bool:
        """Bring an already-open window to front. True if focused."""
        try:
            if WINDOWS:
                return _win_focus(title_hint)
            if MACOS:
                r = subprocess.run(
                    ["osascript", "-e",
                     f'tell application "{title_hint}" to activate'],
                    capture_output=True, timeout=10)
                return r.returncode == 0
            for cmd in (["wmctrl", "-a", title_hint],
                        ["xdotool", "search", "--name", title_hint,
                         "windowactivate"]):
                if shutil.which(cmd[0]):
                    r = subprocess.run(cmd, capture_output=True,
                                       timeout=10)
                    if r.returncode == 0:
                        return True
        except Exception:
            pass
        return False

    def launch(self, argv: list[str]) -> tuple[bool, str]:
        # URI targets (ms-settings: etc.) go through the OS shell.
        if len(argv) == 1 and re.match(r"^[a-z][a-z0-9.+-]*:$",
                                       argv[0]) or (
                len(argv) == 1 and "://" not in argv[0]
                and argv[0].endswith(":")):
            return self.open_default(argv[0])
        try:
            proc = subprocess.Popen(argv, stdout=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL)
        except Exception as exc:
            return False, str(exc)
        # Honest verification (2026-12-23): a process that dies
        # instantly with an error did NOT open — Nova must not
        # claim success. Browsers/apps that fork and exit 0, or
        # keep running, count as opened.
        try:
            code = proc.wait(timeout=0.45)
            if code not in (0, None):
                return False, f"{argv[0]} band ho gaya (exit {code})"
        except subprocess.TimeoutExpired:
            pass  # still running = opened
        return True, " ".join(argv)

    def open_default(self, target: str) -> tuple[bool, str]:
        try:
            if WINDOWS:
                os.startfile(target)  # noqa: S606 user-requested
            elif MACOS:
                subprocess.Popen(["open", target])
            else:
                proc = subprocess.Popen(["xdg-open", target],
                                        stdout=subprocess.DEVNULL,
                                        stderr=subprocess.DEVNULL)
                try:
                    code = proc.wait(timeout=0.6)
                    if code not in (0, None):
                        return False, f"xdg-open exit {code}"
                except subprocess.TimeoutExpired:
                    pass
            return True, target
        except Exception as exc:
            return False, str(exc)

    def browser_exe(self, browser: str | None) -> str | None:
        names = BROWSERS.get(browser or "", ())
        for name in names:
            found = shutil.which(name)
            if found:
                return found
        if WINDOWS:  # common install paths when not on PATH
            roots = [os.environ.get("PROGRAMFILES", ""),
                     os.environ.get("PROGRAMFILES(X86)", ""),
                     os.environ.get("LOCALAPPDATA", "")]
            rel = {"brave": r"BraveSoftware\Brave-Browser\Application\brave.exe",
                   "chrome": r"Google\Chrome\Application\chrome.exe",
                   "msedge": r"Microsoft\Edge\Application\msedge.exe",
                   "firefox": r"Mozilla Firefox\firefox.exe",
                   "opera": r"Programs\Opera\opera.exe"}
            key = (browser or "").replace("google ", "") \
                .replace("microsoft ", "")
            if key in rel:
                for root in roots:
                    cand = Path(root) / rel[key]
                    if root and cand.is_file():
                        return str(cand)
        return None

    def default_browser_running(self) -> str | None:
        for name, exes in BROWSERS.items():
            if " " not in name and self.is_running(exes):
                return name
        return None

    def type_text(self, text: str) -> tuple[bool, str]:
        try:
            import pyautogui
            pyautogui.typewrite(text, interval=0.01)
            return True, f"{len(text)} chars type kiye"
        except Exception:
            pass
        if WINDOWS:
            return _win_sendkeys(text)
        if shutil.which("xdotool"):
            r = subprocess.run(["xdotool", "type", "--", text],
                               capture_output=True, timeout=20)
            return r.returncode == 0, "xdotool type"
        return False, "typing tool nahi mila (pyautogui install karein)"

    def click(self, x: int, y: int) -> tuple[bool, str]:
        try:
            import pyautogui
            pyautogui.click(x, y)
            return True, f"({x}, {y}) click"
        except Exception:
            pass
        if WINDOWS:
            return _win_click(x, y)
        if shutil.which("xdotool"):
            r = subprocess.run(["xdotool", "mousemove", str(x),
                                str(y), "click", "1"],
                               capture_output=True, timeout=10)
            return r.returncode == 0, f"({x}, {y}) click"
        return False, "click tool nahi mila (pyautogui install karein)"

    def find_file(self, name: str) -> Path | None:
        cand = Path(name).expanduser()
        if cand.is_file():
            return cand
        roots = [Path.home() / d for d in
                 ("Desktop", "Documents", "Downloads", "")]
        needle = name.lower()
        for root in roots:
            if not root.is_dir():
                continue
            for path in root.iterdir():
                if path.is_file() and needle in path.name.lower():
                    return path
        return None


def _win_focus(title_hint: str) -> bool:
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def _cb(hwnd, _lparam):
        if user32.IsWindowVisible(hwnd):
            buf = ctypes.create_unicode_buffer(512)
            user32.GetWindowTextW(hwnd, buf, 512)
            if title_hint.lower() in buf.value.lower() and buf.value:
                found.append(hwnd)
        return True

    user32.EnumWindows(_cb, 0)
    if not found:
        return False
    hwnd = found[0]
    user32.ShowWindow(hwnd, 9)  # SW_RESTORE
    return bool(user32.SetForegroundWindow(hwnd))


def _win_sendkeys(text: str) -> tuple[bool, str]:
    esc = text.replace("'", "''")
    for ch in "+^%~(){}[]":
        esc = esc.replace(ch, "{" + ch + "}")
    ps = ("$o=New-Object -ComObject WScript.Shell; "
          f"$o.SendKeys('{esc}')")
    r = subprocess.run(["powershell", "-NoProfile", "-Command", ps],
                       capture_output=True, text=True, timeout=20)
    return r.returncode == 0, "SendKeys type"


def _win_click(x: int, y: int) -> tuple[bool, str]:
    import ctypes
    user32 = ctypes.windll.user32
    user32.SetCursorPos(x, y)
    user32.mouse_event(0x0002, 0, 0, 0, 0)  # LEFTDOWN
    user32.mouse_event(0x0004, 0, 0, 0, 0)  # LEFTUP
    return True, f"({x}, {y}) click"


# -- executor -------------------------------------------------------------------

def execute(action: dict, backend=None, state: dict | None = None,
            app_launcher=None) -> str:
    """Run one parsed action on the real (or fake) desktop.
    `state` remembers last search/url so an already-open result is
    focused, not duplicated. Returns Roman Urdu report."""
    backend = backend or RealBackend()
    state = state if state is not None else {}
    kind = action.get("kind")

    if kind in ("open_browser", "new_tab", "search", "open_url"):
        return _browser_action(action, backend, state)

    if kind == "open_app":
        app = action["app"]
        exe = KNOWN_APPS.get(app, app.replace(" ", ""))
        exe_hint = exe.rstrip(":")
        if backend.is_running([exe_hint, exe_hint + ".exe"]):
            if backend.focus(app):
                return (f"✅ {app} pehle se khula tha — samne le "
                        "aaya, dobara nahi khola.")
            return (f"⚠️ {app} pehle se chal raha hai lekin samne "
                    "nahi la saka — taskbar se us par click karein.")
        if app_launcher is not None:
            return app_launcher(app)
        ok, detail = backend.launch([exe])
        if ok:
            return f"✅ {app} khol diya."
        return (f"⚠️ {app} nahi khula ({detail}). Ye app is PC par "
                "installed hai? Poora naam bata dein, main phir "
                "koshish karta hoon.")

    if kind == "open_file":
        path = backend.find_file(action["name"])
        if path is None:
            return (f"⚠️ '{action['name']}' file Desktop/Documents/"
                    "Downloads mein nahi mili. Poora naam ya jagah "
                    "bata dein.")
        ok, detail = backend.open_default(str(path))
        return (f"✅ File khol di: {path.name}" if ok
                else f"⚠️ File nahi khuli: {detail}")

    if kind == "type":
        ok, detail = backend.type_text(action["text"])
        return (f"✅ Type kar diya: “{action['text']}”" if ok
                else f"⚠️ Type nahi hua: {detail}")

    if kind == "click":
        ok, detail = backend.click(action["x"], action["y"])
        return (f"✅ Click kar diya {detail}." if ok
                else f"⚠️ Click nahi hua: {detail}")

    return "Ye computer command samajh nahi aaya — dobara bolein."


def _browser_action(action, backend, state) -> str:
    browser = action.get("browser")
    if browser in (None, "browser"):
        browser = backend.default_browser_running() or "chrome"
    exes = BROWSERS.get(browser, (browser, browser + ".exe"))
    running = backend.is_running(exes)
    label = browser.title()

    if action["kind"] == "open_browser":
        if running and backend.focus(browser):
            return (f"✅ {label} pehle se khula tha — samne le aaya, "
                    "naya window nahi khola.")
        if running:
            return (f"⚠️ {label} pehle se chal raha hai lekin samne "
                    "nahi la saka — taskbar se browser par click "
                    "karein, naya window nahi khola.")
        exe = backend.browser_exe(browser)
        if exe:
            ok, detail = backend.launch([exe])
            return (f"✅ {label} khol diya." if ok
                    else f"⚠️ {label} nahi khula: {detail}")
        ok, _ = backend.open_default("about:blank")
        return ("✅ Default browser khol diya." if ok
                else "⚠️ Browser nahi khula — naam check karein.")

    if action["kind"] == "search":
        query = action["query"]
        url = ("https://www.google.com/search?q="
               + urllib.parse.quote_plus(query))
        if state.get("last_search") == query.lower() and running \
                and backend.focus(browser):
            return (f"✅ '{query}' pehle se search hua khula hai — "
                    f"{label} samne le aaya, dobara tab nahi khola.")
        state["last_search"] = query.lower()
        return _open_tab(url, browser, exes, running, backend,
                         f"'{query}' search kar diya naye tab mein")

    if action["kind"] == "open_url":
        url = action["url"]
        if not url.startswith("http"):
            url = "https://" + url
        if state.get("last_url") == url and running \
                and backend.focus(browser):
            return (f"✅ {action['url']} pehle se khula hai — "
                    "samne le aaya.")
        state["last_url"] = url
        return _open_tab(url, browser, exes, running, backend,
                         f"{action['url']} khol diya naye tab mein")

    # new_tab
    return _open_tab("about:blank", browser, exes, running, backend,
                     "naya tab khol diya")


def _open_tab(url, browser, exes, running, backend, done_msg) -> str:
    exe = backend.browser_exe(browser)
    if exe:
        # --new-tab reuses the running browser when there is one,
        # launches it otherwise. Firefox accepts the same flag.
        ok, detail = backend.launch([exe, "--new-tab", url])
        if ok:
            where = "chal rahe browser mein" if running else \
                "browser khol kar"
            return f"✅ {done_msg} ({where})."
    if webbrowser.open_new_tab(url):
        return f"✅ {done_msg} (default browser mein)."
    ok, detail = backend.open_default(url)
    return (f"✅ {done_msg}." if ok
            else f"⚠️ Tab nahi khula: {detail}")
