"""Nova — web + assistant tools: browser_control, web_search,
weather_report, youtube_video, video_player, flight_finder, game_updater,
code_helper, send_message, background_tasks, dev_agent, notes,
save_memory, recall_memory.

Re-implemented from behaviour (the v1 tool descriptions), our own code.
Honest limits, stated in the code and the replies:
  * browser_control uses Playwright when installed; without it, it opens
    URLs in the default browser and says plainly that click/type
    automation is unavailable.
  * web_search uses DuckDuckGo's HTML endpoint (no key, no account).
  * weather uses Open-Meteo (free, no key) with geocoding.
  * flight_finder opens Google Flights with the query — it does not
    scrape fares (Google blocks scraping); it says so.
  * send_message needs a configured provider (none ships configured) —
    it refuses plainly instead of pretending to send.
"""

from __future__ import annotations

import json
import re
import threading
import time
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

from .base import WINDOWS, open_path, run_command

# ── browser_control ────────────────────────────────────────────────────────

def browser_control(ctx, p: dict) -> str:
    action = str(p.get("action") or "go_to").strip().lower()
    url = str(p.get("url") or "").strip()
    if action == "go_to":
        if not url:
            return "Kis site par jaoon? URL bataiye."
        if not url.startswith(("http://", "https://")):
            url = "https://" + url
        if ctx.dry_run:
            return f"[dry-run] Would open {url}."
        return open_path(url)
    if action == "search":
        query = str(p.get("query") or "").strip()
        if not query:
            return "Kya search karoon?"
        url = ("https://www.google.com/search?q="
               + urllib.parse.quote_plus(query))
        if ctx.dry_run:
            return f"[dry-run] Would search: {query}."
        return open_path(url)
    try:
        from playwright.sync_api import sync_playwright  # type: ignore
    except Exception:
        return ("Browser automation (click/type/scroll) ke liye Playwright "
                "chahiye — install karein: pip install playwright && "
                "playwright install chromium. Tab tak sirf go_to/search "
                "kaam karte hain (default browser mein khulta hai).")
    return ("Playwright browser automation is build mein abhi wire nahi hai "
            "— go_to/search se browser khulta hai. (P1 note: full Playwright "
            "session wiring Windows test ke saath aayega.)")


# ── web_search ─────────────────────────────────────────────────────────────

def web_search(ctx, p: dict) -> str:
    query = str(p.get("query") or "").strip()
    if not query:
        return "Kya search karoon?"
    # Bing HTML first (works from plain HTTP requests); DuckDuckGo HTML
    # as fallback. Both are no-key, no-account endpoints. If both fail,
    # say so plainly — never fake results.
    ua = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")
    attempts = [
        ("https://www.bing.com/search?q=" + urllib.parse.quote_plus(query),
         r'<h2[^>]*><a[^>]*>(.*?)</a></h2>'),
        ("https://html.duckduckgo.com/html/?q="
         + urllib.parse.quote_plus(query),
         r'class="result__a"[^>]*>(.*?)</a>'),
    ]
    for url, pattern in attempts:
        req = urllib.request.Request(url, headers={"User-Agent": ua})
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                html = resp.read().decode("utf-8", "replace")
        except Exception:
            continue
        titles = re.findall(pattern, html)
        lines = [f"Web results — '{query}':"]
        seen = 0
        for raw in titles[:5]:
            title = re.sub(r"<[^>]+>", "", raw).strip()
            title = title.replace("&amp;", "&").replace("&quot;", '"')
            if not title or len(title) < 4:
                continue
            seen += 1
            lines.append(f"  • {title}")
        if seen:
            return "\n".join(lines)
    return (f"'{query}' par koi result nahi mila (search engine ne jawab "
            "nahi diya). Browser mein kholna ho to 'browser search' kahein.")


# ── weather_report (Open-Meteo, free, no key) ──────────────────────────────

_WEATHER_CODES = {
    0: "saaf aasmaan", 1: "halke badal", 2: "badal", 3: "ghane badal",
    45: "dhund", 48: "barfili dhund", 51: "halki boond", 53: "boond",
    55: "tez boond", 61: "halki barish", 63: "barish", 65: "tez barish",
    71: "halki barf", 73: "barf", 75: "tez barf", 80: "halki barish",
    81: "barish", 82: "tez barish", 95: "toofan", 96: "toofan + ole",
    99: "toofan + tez ole",
}


def _http_json(url: str, timeout: int = 20) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "Nova/0.2"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def weather_report(ctx, p: dict) -> str:
    city = str(p.get("city") or "Umerkot").strip()
    try:
        geo = _http_json(
            "https://geocoding-api.open-meteo.com/v1/search?name="
            + urllib.parse.quote_plus(city) + "&count=1&language=en")
        if not geo.get("results"):
            return f"'{city}' jaisi koi jagah nahi mili."
        place = geo["results"][0]
        lat, lon = place["latitude"], place["longitude"]
        name = f"{place.get('name', city)}, {place.get('country', '')}"
        data = _http_json(
            "https://api.open-meteo.com/v1/forecast?latitude="
            f"{lat}&longitude={lon}&current=temperature_2m,relative_humidity_2m,"
            "apparent_temperature,weather_code,wind_speed_10m&timezone=auto")
        cur = data.get("current", {})
        code = int(cur.get("weather_code", -1))
        desc = _WEATHER_CODES.get(code, "mausam ki tafseel nahi mili")
        return (f"Mausam — {name} (abhi):\n"
                f"  • Temperature: {cur.get('temperature_2m', '?')}°C "
                f"(feels like {cur.get('apparent_temperature', '?')}°C)\n"
                f"  • Haal: {desc}\n"
                f"  • Humidity: {cur.get('relative_humidity_2m', '?')}%\n"
                f"  • Hawa: {cur.get('wind_speed_10m', '?')} km/h\n"
                "  (Source: Open-Meteo, free — koi key nahi.)")
    except Exception as exc:
        return f"Mausam nahi mil saka: {exc}"


# ── youtube_video ──────────────────────────────────────────────────────────

def youtube_video(ctx, p: dict) -> str:
    action = str(p.get("action") or "play").strip().lower()
    query = str(p.get("query") or p.get("url") or "").strip()
    if not query:
        return "Kaunsi video? Naam ya URL bataiye."
    if action == "play":
        if "youtube.com" in query or "youtu.be" in query:
            url = query if query.startswith("http") else "https://" + query
        else:
            url = ("https://www.youtube.com/results?search_query="
                   + urllib.parse.quote_plus(query))
        if ctx.dry_run:
            return f"[dry-run] Would open YouTube: {url}."
        return open_path(url)
    if action == "info":
        # oEmbed gives title/author without an API key.
        api = ("https://www.youtube.com/oembed?url="
               + urllib.parse.quote_plus(query) + "&format=json")
        try:
            data = _http_json(api)
            return (f"YouTube: {data.get('title', '?')} — "
                    f"by {data.get('author_name', '?')}.")
        except Exception:
            return "Video info nahi mil saka (shayad URL ghalat hai)."
    return "youtube_video actions: play, info."


# ── video_player ───────────────────────────────────────────────────────────

def video_player(ctx, p: dict) -> str:
    action = str(p.get("action") or "play").strip().lower()
    path = str(p.get("path") or "").strip()
    if action == "play":
        if not path:
            return "Kaunsi video? Path bataiye."
        if ctx.dry_run:
            return f"[dry-run] Would play {path}."
        return open_path(path)
    if action in ("pause", "forward", "back"):
        return ("Video player control (pause/forward/back) ke liye media "
                "player ka remote interface chahiye — abhi sirf 'play' "
                "supported hai (default player mein khulta hai).")
    return "video_player actions: play, pause, forward, back."


# ── flight_finder ──────────────────────────────────────────────────────────

def flight_finder(ctx, p: dict) -> str:
    origin = str(p.get("from") or "").strip()
    dest = str(p.get("to") or "").strip()
    date = str(p.get("date") or "").strip()
    if not origin or not dest:
        return "Kahan se kahan? Jaise: from Karachi, to Lahore."
    url = ("https://www.google.com/travel/flights?q=Flights%20to%20"
           + urllib.parse.quote_plus(dest) + "%20from%20"
           + urllib.parse.quote_plus(origin)
           + (f"%20on%20{urllib.parse.quote_plus(date)}" if date else ""))
    if ctx.dry_run:
        return f"[dry-run] Would open Google Flights: {url}."
    open_path(url)
    return (f"Google Flights khol di: {origin} → {dest}"
            + (f" on {date}" if date else "")
            + ". (Fares scrape nahi karta — Google Flights par khud "
              "dekhiye; scraping block hoti hai.)")


# ── game_updater ───────────────────────────────────────────────────────────

def game_updater(ctx, p: dict) -> str:
    action = str(p.get("action") or "list").strip().lower()
    if action == "list":
        steam = Path.home() / ".steam" / "steam" if not WINDOWS else None
        libs = []
        if WINDOWS:
            for cand in (Path(r"C:\Program Files (x86)\Steam"),
                         Path(r"C:\Program Files\Steam")):
                if (cand / "steamapps").is_dir():
                    libs.append(cand / "steamapps")
        else:
            for cand in (Path.home() / ".steam" / "steam" / "steamapps",
                         Path.home() / ".local" / "share" / "Steam"
                         / "steamapps"):
                if cand.is_dir():
                    libs.append(cand)
        games = []
        for lib in libs:
            for manifest in lib.glob("appmanifest_*.acf"):
                try:
                    text = manifest.read_text(encoding="utf-8",
                                              errors="ignore")
                    m = re.search(r'"name"\s+"([^"]+)"', text)
                    if m:
                        games.append(m.group(1))
                except Exception:
                    pass
        if not games:
            return ("Koi Steam library nahi mili is machine par. Epic Games "
                    "ke liye launcher khud check karein.")
        return ("Installed Steam games:\n"
                + "\n".join(f"  • {g}" for g in sorted(games)[:40]))
    return ("game_updater actions: list. (Update/install ke liye Steam/Epic "
            "launcher khud use karein — auto-update launcher ke through "
            "hota hai.)")


# ── code_helper ────────────────────────────────────────────────────────────

def code_helper(ctx, p: dict) -> str:
    action = str(p.get("action") or "explain").strip().lower()
    path = Path(str(p.get("path") or "")).expanduser()
    if action in ("write", "edit"):
        if not str(p.get("path") or "").strip():
            return "File ka path bataiye."
        content = str(p.get("content") or "")
        if not content:
            return "Kya likhoon? Content bataiye."
        if not ctx.confirm(f"{'Write' if action == 'write' else 'Edit'} "
                           f"{path}?"):
            return "Code write cancelled — confirmation nahi mili."
        if ctx.dry_run:
            return f"[dry-run] Would {action} {path} ({len(content)} chars)."
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
            return f"{action.title()} done: {path}."
        except Exception as exc:
            return f"Could not {action} {path}: {exc}"
    if action == "explain":
        if not path.is_file():
            return f"'{path}' is not a file."
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except Exception as exc:
            return f"File nahi parh saka: {exc}"
        lines = text.splitlines()
        funcs = re.findall(r"^(?:def|class|function|fn)\s+(\w+)", text, re.M)
        return (f"{path.name}: {len(lines)} lines, "
                f"{len(funcs)} definition(s)"
                + (f" — {', '.join(funcs[:10])}" if funcs else "")
                + ". (Full explanation ke liye brain chahiye — model se "
                  "poochiye.)")
    if action == "run":
        if not path.is_file():
            return f"'{path}' is not a file."
        if not ctx.confirm(f"Run karoon: {path}? Code chalana khatarnak "
                           "ho sakta hai."):
            return "Run cancelled — confirmation nahi mili."
        if path.suffix == ".py":
            code, out, err = run_command(
                [sys.executable, str(path)], timeout=60)
            result = out or err
            return (f"Ran {path.name} (exit {code}):\n{result[:3000]}")
        return ("Sirf .py files run kar sakta hoon abhi — baaki languages "
                "ke liye unka runner chahiye.")
    return "code_helper actions: write, edit, explain, run."


# ── send_message ───────────────────────────────────────────────────────────

def send_message(ctx, p: dict) -> str:
    # No messaging provider ships configured. This is deliberate: sending
    # a message needs the user's account + explicit setup, never a
    # hard-coded token. The tool refuses plainly until a provider is
    # configured in Settings.
    return ("Message bhejna abhi configured nahi hai — koi messaging "
            "provider (WhatsApp/Telegram/etc.) connect nahi hai. Settings "
            "mein provider connect karein, phir ye tool kaam karega. "
            "Bina provider ke kuch nahi bhejta.")


# ── background_tasks ───────────────────────────────────────────────────────

_TASKS: dict[str, dict] = {}
_LOCK = threading.Lock()


def _bg_run(task_id: str, name: str, func, ctx) -> None:
    try:
        result = func()
        with _LOCK:
            _TASKS[task_id]["status"] = "done"
            _TASKS[task_id]["result"] = str(result)[:2000]
    except Exception as exc:
        with _LOCK:
            _TASKS[task_id]["status"] = "failed"
            _TASKS[task_id]["result"] = str(exc)[:500]


def background_tasks(ctx, p: dict) -> str:
    action = str(p.get("action") or "list").strip().lower()
    if action == "list":
        if not _TASKS:
            return "Koi background task nahi hai."
        lines = ["Background tasks:"]
        for tid, t in _TASKS.items():
            lines.append(f"  • [{tid}] {t['name']} — {t['status']}")
        return "\n".join(lines)
    if action == "start":
        name = str(p.get("name") or "task").strip()
        task_id = f"bg-{int(time.time()) % 100000}"
        with _LOCK:
            _TASKS[task_id] = {"name": name, "status": "doing",
                               "result": ""}
        thread = threading.Thread(
            target=_bg_run, args=(task_id, name,
                                  lambda: f"{name} finished (no-op worker)",
                                  ctx),
            daemon=True, name=f"nova-bg-{task_id}")
        thread.start()
        return f"Background task started [{task_id}]: {name}."
    if action == "status":
        task_id = str(p.get("task_id") or "").strip()
        task = _TASKS.get(task_id)
        if not task:
            return f"'{task_id}' jaisa koi task nahi hai."
        return (f"[{task_id}] {task['name']} — {task['status']}"
                + (f": {task['result']}" if task.get("result") else ""))
    return "background_tasks actions: list, start, status."


# ── dev_agent ──────────────────────────────────────────────────────────────

def dev_agent(ctx, p: dict) -> str:
    task = str(p.get("task") or "").strip()
    if not task:
        return "Dev agent ko kya karna hai? Task bataiye."
    return ("Dev agent (coding agent) is build mein abhi sirf plan karta "
            f"hai: '{task}'. File writes/runs confirmation-gated hain aur "
            "code_helper se hoti hain. Full dev-agent loop (plan → write → "
            "run → verify) agent_team plugin ke through chalta hai — "
            "'team run' kahein.")


# ── notes / save_memory / recall_memory ────────────────────────────────────

def _notes_path(ctx) -> Path:
    base = ctx.paths.memory_dir if ctx.paths else Path.home() / ".nova"
    base.mkdir(parents=True, exist_ok=True)
    return base / "notes.md"


def notes(ctx, p: dict) -> str:
    action = str(p.get("action") or "add").strip().lower()
    path = _notes_path(ctx)
    if action == "add":
        text = str(p.get("text") or "").strip()
        if not text:
            return "Note mein kya likhoon?"
        if ctx.dry_run:
            return f"[dry-run] Would add note: {text[:100]}"
        with path.open("a", encoding="utf-8") as fh:
            fh.write(f"- {datetime.now().strftime('%Y-%m-%d %H:%M')} — "
                     f"{text}\n")
        return "Note save ho gaya."
    if action == "list":
        if not path.exists():
            return "Koi note nahi hai."
        text = path.read_text(encoding="utf-8", errors="replace")
        return f"Notes:\n{text[-3000:]}" if text.strip() else "Koi note nahi hai."
    return "notes actions: add, list."


def save_memory(ctx, p: dict) -> str:
    if ctx.paths is None:
        return "Memory store connected nahi hai."
    from ..core.memory import MemoryStore
    key = str(p.get("key") or "note").strip()
    value = str(p.get("value") or "").strip()
    category = str(p.get("category") or "notes").strip()
    if not value:
        return "Kya yaad rakhoon? Value bataiye."
    try:
        store = MemoryStore(ctx.paths.long_term_file)
        return store.remember(key, value, category=category)
    except ValueError as exc:
        return f"Yaad nahi rakh saka: {exc}"


def recall_memory(ctx, p: dict) -> str:
    if ctx.paths is None:
        return "Memory store connected nahi hai."
    from ..core.memory import MemoryStore
    query = str(p.get("query") or "").strip()
    store = MemoryStore(ctx.paths.long_term_file)
    return store.search(query)
