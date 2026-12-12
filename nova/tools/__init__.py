"""Nova — the 39 tools + plugins, registered.

29 tools + 10 plugins = 39 (the v1 catalogue was 29 + 4 = 33; the 5
ECC-port plugins — planner, security_reviewer, video_editing,
marketing_agent, seo_specialist — were added 2026-12-05). Every tool
is re-implemented here from its behaviour description — zero
Mark-LVII code.

Tools (29):
  Apps/system:   open_app (open/search/close, fuzzy), computer_control,
                 computer_settings (volume/brightness/WiFi/dark mode/
                 lock/restart/shutdown/battery/sleep/hibernate/media),
                 desktop_control, system_info, startup_manager, reminder,
                 routines
  Files:         file_controller, file_organizer, bulk_rename,
                 system_cleanup, file_processor
  Screen/clip:   screen_reader (screenshot + OCR in one call),
                 clipboard_history
  Web/media:     browser_control, web_search, weather_report (Open-Meteo),
                 youtube_video, video_player, flight_finder, game_updater
  Work:          code_helper, send_message, background_tasks, dev_agent
  Memory/notes:  notes, save_memory, recall_memory

Plugins (9, in nova.plugins): task_memory, agent_team, daily_engine,
first_run_greeting, planner, security_reviewer, video_editing,
marketing_agent, seo_specialist.
"""

from __future__ import annotations

from .base import Registry, ToolContext
from .file_tools import (bulk_rename, file_controller, file_organizer,
                         file_processor, system_cleanup)
from .system_tools import (clipboard_history, computer_control,
                           computer_settings, desktop_control, open_app,
                           reminder, routines, screen_reader,
                           startup_manager, system_info)
from .web_tools import (background_tasks, browser_control, code_helper,
                        dev_agent, flight_finder, game_updater, notes,
                        recall_memory, save_memory, send_message,
                        video_player, weather_report, web_search,
                        youtube_video)

__all__ = ["Registry", "ToolContext", "build_registry", "TOOL_COUNT"]

TOOL_COUNT = 29  # tools here; +10 plugins = 39 total


def _p(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "OBJECT", "properties": props,
            "required": required or []}


def build_registry() -> Registry:
    r = Registry()
    r.register(
        "open_app",
        "Open, search (fuzzy) or close an app. Search only lists matches; "
        "launch happens only on the user's pick (or an unambiguous match).",
        _p({"action": {"type": "STRING",
                       "description": "open | search | close"},
            "app_name": {"type": "STRING",
                         "description": "App name (fuzzy ok)"}},
           ["app_name"]),
        open_app)
    r.register(
        "computer_control",
        "Mouse/keyboard: click, double_click, right_click, move, scroll, "
        "type, hotkey, press, copy, paste. Needs pyautogui installed.",
        _p({"action": {"type": "STRING"},
            "x": {"type": "NUMBER"}, "y": {"type": "NUMBER"},
            "text": {"type": "STRING"}, "keys": {"type": "STRING"},
            "amount": {"type": "NUMBER"}}, ["action"]),
        computer_control)
    r.register(
        "computer_settings",
        "Controls the computer: volume, mute, brightness, WiFi, dark mode, "
        "lock screen, restart, shutdown, sleep, hibernate, battery status, "
        "media playback. Power actions are confirmation-gated.",
        _p({"action": {"type": "STRING",
                       "description": "battery | volume | volume_up | "
                       "volume_down | mute | brightness | wifi | dark_mode "
                       "| lock | restart | shutdown | sleep | hibernate "
                       "| media"},
            "level": {"type": "NUMBER", "description": "0-100"},
            "state": {"type": "STRING", "description": "on | off"},
            "media": {"type": "STRING",
                      "description": "play_pause | next | previous"}},
           ["action"]),
        computer_settings, dangerous=True)
    r.register(
        "desktop_control",
        "Desktop: wallpaper, list items, stats, organize, clean.",
        _p({"action": {"type": "STRING",
                       "description": "wallpaper | list | stats | organize "
                       "| clean"},
            "path": {"type": "STRING", "description": "Wallpaper image path"}},
           ["action"]),
        desktop_control)
    r.register(
        "system_info",
        "System info: OS, CPU, RAM, disk, uptime, hostname.",
        _p({}), system_info)
    r.register(
        "startup_manager",
        "Lists the apps that start automatically with Windows (or at login "
        "on Linux), and enables or disables them. Reversible.",
        _p({"action": {"type": "STRING",
                       "description": "list | enable | disable"},
            "app_name": {"type": "STRING"}}, ["action"]),
        startup_manager, dangerous=True)
    r.register(
        "reminder",
        "Sets a timed reminder (Task Scheduler on Windows, in-process "
        "fallback elsewhere). Lists reminders.",
        _p({"action": {"type": "STRING", "description": "add | list"},
            "text": {"type": "STRING"}, "minutes": {"type": "NUMBER"}},
           ["text"]),
        reminder)
    r.register(
        "routines",
        "Lists Nova's built-in routines (morning brief 08:00, evening "
        "summary 19:00, daily tasks runner).",
        _p({"action": {"type": "STRING", "description": "list"}}),
        routines)
    r.register(
        "file_controller",
        "Manages files and folders: list, create, delete (to Recycle Bin — "
        "recoverable), move, copy, rename, read, write, find, disk usage.",
        _p({"action": {"type": "STRING",
                       "description": "list | create | read | write | copy "
                       "| move | rename | delete | find | disk"},
            "path": {"type": "STRING"},
            "destination": {"type": "STRING"},
            "content": {"type": "STRING"},
            "pattern": {"type": "STRING"}}, ["action"]),
        file_controller, dangerous=True)
    r.register(
        "file_organizer",
        "Organises any folder (Downloads by default) by file type into "
        "subfolders, or by date. Undoable.",
        _p({"path": {"type": "STRING"},
            "mode": {"type": "STRING", "description": "type | date"},
            "action": {"type": "STRING", "description": "undo to reverse"}},
           []),
        file_organizer)
    r.register(
        "bulk_rename",
        "Renames many files in a folder at once by pattern ({n} numbering, "
        "{date}, {name}, {ext}) or find/replace. Preview first, undoable.",
        _p({"path": {"type": "STRING"},
            "pattern": {"type": "STRING"},
            "find": {"type": "STRING"}, "replace": {"type": "STRING"},
            "action": {"type": "STRING",
                       "description": "preview | undo (default: run)"}}, []),
        bulk_rename, dangerous=True)
    r.register(
        "system_cleanup",
        "Frees disk space: sweeps temp folders (skips files in use, reports "
        "bytes freed per location) and empties the Recycle Bin. "
        "Confirmation-gated.",
        _p({"action": {"type": "STRING",
                       "description": "sweep | empty_recycle_bin"}}),
        system_cleanup, dangerous=True)
    r.register(
        "file_processor",
        "Processes a file the user uploaded or dropped: text/code preview "
        "with size and line count.",
        _p({"path": {"type": "STRING"}}, ["path"]),
        file_processor)
    r.register(
        "screen_reader",
        "Reads the text on the screen right now and returns it as text — "
        "screenshot + OCR in one call. Needs tesseract for OCR; without it "
        "returns the screenshot path.",
        _p({"action": {"type": "STRING",
                       "description": "read | screenshot"}}),
        screen_reader)
    r.register(
        "clipboard_history",
        "Remembers what was copied this session (last 50 text entries): get "
        "the current clipboard, list the history, clear it. Secrets are "
        "never stored.",
        _p({"action": {"type": "STRING",
                       "description": "get | list | clear"}}),
        clipboard_history)
    r.register(
        "browser_control",
        "Browser: go to a site, search, click/type/scroll/tabs/screenshot. "
        "Without Playwright, go_to/search open the default browser.",
        _p({"action": {"type": "STRING",
                       "description": "go_to | search | click | type | "
                       "scroll | fill_form | get_text | get_url"},
            "url": {"type": "STRING"}, "query": {"type": "STRING"}},
           ["action"]),
        browser_control)
    r.register(
        "web_search",
        "Searches the web. Use for ANY question about current facts, "
        "events, prices, or topics.",
        _p({"query": {"type": "STRING"}}, ["query"]),
        web_search)
    r.register(
        "weather_report",
        "Gives the real live weather report for a city: current "
        "temperature, feels-like, condition, humidity, wind. "
        "Open-Meteo, free, no key.",
        _p({"city": {"type": "STRING"}}, ["city"]),
        weather_report)
    r.register(
        "youtube_video",
        "YouTube: play a video (opens it), or get video info.",
        _p({"action": {"type": "STRING", "description": "play | info"},
            "query": {"type": "STRING", "description": "Name or URL"}},
           ["query"]),
        youtube_video)
    r.register(
        "video_player",
        "Plays a video file in the default player; forward/back need a "
        "player remote interface (not yet wired).",
        _p({"action": {"type": "STRING",
                       "description": "play | pause | forward | back"},
            "path": {"type": "STRING"}}, ["action"]),
        video_player)
    r.register(
        "flight_finder",
        "Searches Google Flights and opens the results (fares are not "
        "scraped — Google blocks scraping).",
        _p({"from": {"type": "STRING"}, "to": {"type": "STRING"},
            "date": {"type": "STRING", "description": "YYYY-MM-DD"}},
           ["from", "to"]),
        flight_finder)
    r.register(
        "game_updater",
        "Steam/Epic Games: lists installed Steam games. Updates run "
        "through the launcher itself.",
        _p({"action": {"type": "STRING", "description": "list"}}),
        game_updater)
    r.register(
        "code_helper",
        "Writes, edits, explains, or runs code files. Writes and runs are "
        "confirmation-gated.",
        _p({"action": {"type": "STRING",
                       "description": "write | edit | explain | run"},
            "path": {"type": "STRING"}, "content": {"type": "STRING"}},
           ["action"]),
        code_helper, dangerous=True)
    r.register(
        "send_message",
        "Sends a message via a configured provider. No provider ships "
        "configured — it refuses plainly until one is connected.",
        _p({"to": {"type": "STRING"}, "text": {"type": "STRING"}},
           ["to", "text"]),
        send_message, dangerous=True)
    r.register(
        "background_tasks",
        "Starts, lists, and checks background tasks.",
        _p({"action": {"type": "STRING",
                       "description": "start | list | status"},
            "name": {"type": "STRING"}, "task_id": {"type": "STRING"}},
           ["action"]),
        background_tasks)
    r.register(
        "dev_agent",
        "Coding-agent task: plans a code job. File writes/runs go through "
        "code_helper with confirmation gates; full team runs go through "
        "agent_team.",
        _p({"task": {"type": "STRING"}}, ["task"]),
        dev_agent)
    r.register(
        "notes",
        "Writes and reads Nova's notes.",
        _p({"action": {"type": "STRING", "description": "add | list"},
            "text": {"type": "STRING"}}),
        notes)
    r.register(
        "save_memory",
        "Saves a fact to long-term memory (never secrets — keys/tokens/"
        "passwords are refused).",
        _p({"key": {"type": "STRING"}, "value": {"type": "STRING"},
            "category": {"type": "STRING",
                         "description": "identity | preferences | projects "
                         "| relationships | wishes | notes"}}, ["value"]),
        save_memory)
    r.register(
        "recall_memory",
        "Searches long-term memory by keyword.",
        _p({"query": {"type": "STRING"}}),
        recall_memory)
    return r
