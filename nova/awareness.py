"""Awareness engine — real context watch (2026-12-21, Muhammad's order).

Before this, the top-bar Awareness pill only saved a setting.
Now it drives this engine:

ON  — Nova watches *context signals* locally and suggests help:
      the user's own Nova messages, the active window TITLE only
      (Windows, best-effort; never screen content, never camera,
      never keystrokes), time of day, and demo-desktop state.
      Suggestions are rule-based, throttled (cooldown per kind),
      deduplicated, and kept in memory only on this PC.
OFF — privacy mode: watching stops immediately, all observed
      context + pending suggestions are cleared from memory, and
      observe() records nothing until turned back ON.

Honest scope: this is context awareness, not screen reading.
Nova does not capture screenshots, camera, mic audio or typed
text outside Nova. Active-window title is read only while ON.
"""
from __future__ import annotations

import re
import sys
import time
from collections import deque
from dataclasses import dataclass, field

COOLDOWN_SECONDS = 600          # same suggestion kind: max 1 / 10 min
MAX_EVENTS = 50                 # in-memory only, never written to disk
STRONG_KINDS = {"stuck", "deadline", "error"}

_RULES = [
    ("stuck", ("stuck", "atak gaya", "samajh nahi", "nahi ho raha",
               "kaam nahi kar", "help karo", "madad karo"),
     "Lagta hai aap atak gaye hain — error ya screenshot bhej dein, "
     "main step-by-step hal nikaalti hoon."),
    ("error", ("error", "traceback", "exception", "crash", "failed",
               "bug", "not working"),
     "Error nazar aa raha hai — poora error message bhej dein, main "
     "wajah aur fix dono bataungi."),
    ("deadline", ("deadline", "kal submit", "aaj submit", "urgent",
                  "jaldi hai", "last date"),
     "Deadline qareeb lagti hai — chahein to main kaam ko chhote "
     "steps mein tod kar plan bana dun?"),
    ("coding", ("python", "javascript", "code", "github", "vs code",
                "visual studio", "function", "api", "bug fix"),
     "Coding chal rahi hai — code review, test ya error fix chahiye "
     "to bas bol dein."),
    ("writing", ("word", "docs", "likhna", "essay", "assignment",
                 "report likh", "draft"),
     "Likhne ka kaam lagta hai — outline, draft ya proofread mein "
     "madad kar sakti hoon."),
    ("research", ("chrome", "browser", "search", "research",
                  "google", "website dekh"),
     "Research chal rahi hai — kisi topic ka short summary chahiye "
     "to bol dein, main notes bana dungi."),
    ("communication", ("whatsapp", "gmail", "mail", "email",
                       "message bhejna", "client ko"),
     "Message/mail ka kaam lagta hai — draft main likh dun, bhejna "
     "aapki approval ke baad hi hoga."),
    ("study", ("parhna", "exam", "test ki tayyari", "lecture",
               "course", "seekhna"),
     "Parhai ka waqt lagta hai — quiz ya short notes bana dun "
     "revision ke liye?"),
    ("finance", ("invoice", "payment", "hisaab", "budget",
                 "calculator", "excel", "sheet"),
     "Hisaab ka kaam lagta hai — numbers bhej dein, main calculate "
     "aur check kar dungi."),
    ("design", ("figma", "canva", "design", "poster", "logo",
                "photoshop"),
     "Design chal raha hai — colour, layout ya text par doosri "
     "raaye chahiye to dikha dein."),
]


@dataclass
class Suggestion:
    kind: str
    text: str
    at: float
    strong: bool = False


@dataclass
class AwarenessEngine:
    enabled: bool = True
    cooldown: float = COOLDOWN_SECONDS
    _events: deque = field(default_factory=lambda: deque(maxlen=MAX_EVENTS))
    _suggestions: list = field(default_factory=list)
    _last_kind_at: dict = field(default_factory=dict)
    _last_context: str = ""
    checks: int = 0

    # -- on/off ------------------------------------------------------
    def set_enabled(self, on: bool) -> str:
        self.enabled = bool(on)
        if not self.enabled:
            self.clear()
            return ("Awareness OFF — privacy mode. Nova ab context "
                    "nahi dekh rahi, purana observed context memory "
                    "se clear kar diya hai. Camera/screen waise bhi "
                    "kabhi nahi dekhti.")
        return ("Awareness ON — Nova ab aapke kaam ka context "
                "(Nova messages + active window ka title sirf) "
                "locally dekh kar khud madad suggest karegi. "
                "Screen content/camera kabhi nahi.")

    def clear(self) -> None:
        self._events.clear()
        self._suggestions.clear()
        self._last_kind_at.clear()
        self._last_context = ""

    # -- watching ------------------------------------------------------
    def observe(self, source: str, text: str,
                now: float | None = None) -> Suggestion | None:
        """Record one context signal; return a suggestion or None.
        OFF = records nothing, ever."""
        if not self.enabled:
            return None
        text = (text or "").strip()
        if not text:
            return None
        now = time.time() if now is None else now
        low = text.lower()
        # Never keep secrets in context memory.
        if re.search(r"(password|api[_ ]?key|otp|secret|token)\s*[:=]",
                     low):
            text = "[redacted]"
            low = ""
        self._events.append({"source": source, "text": text[:160],
                             "at": now})
        for kind, needles, suggestion in _RULES:
            if any(n in low for n in needles):
                self._last_context = kind
                last = self._last_kind_at.get(kind, 0)
                if now - last < self.cooldown:
                    return None
                self._last_kind_at[kind] = now
                sug = Suggestion(kind, suggestion, now,
                                 strong=kind in STRONG_KINDS)
                self._suggestions.append(sug)
                return sug
        return None

    def check_now(self, title_provider=None,
                  now: float | None = None) -> Suggestion | None:
        """One watch tick: active window title (if available)."""
        if not self.enabled:
            return None
        self.checks += 1
        provider = title_provider or active_window_title
        try:
            title = provider()
        except Exception:
            title = None
        if title:
            return self.observe("window", title, now=now)
        return None

    # -- reporting -----------------------------------------------------
    def snapshot(self) -> dict:
        return {
            "enabled": self.enabled,
            "events": len(self._events),
            "checks": self.checks,
            "last_context": self._last_context,
            "suggestions": [s.text for s in self._suggestions[-3:]],
        }

    def status_text(self) -> str:
        if not self.enabled:
            return ("⚡ Awareness OFF (privacy mode) — Nova context "
                    "nahi dekh rahi, memory clear hai. ON karne ke "
                    "liye top-bar toggle ya 'awareness on' bolein.")
        snap = self.snapshot()
        lines = ["⚡ Awareness ON — context watch chal rahi hai "
                 "(local, sirf is PC par; screen content/camera "
                 "kabhi nahi).",
                 f"Signals dekhe: {snap['events']} · watch checks: "
                 f"{snap['checks']} · aakhri context: "
                 f"{snap['last_context'] or 'abhi koi nahi'}"]
        if snap["suggestions"]:
            lines.append("Aakhri suggestion: " + snap["suggestions"][-1])
        lines.append("OFF karne se sab observed context foran clear "
                     "ho jata hai.")
        return "\n".join(lines)


def active_window_title() -> str | None:
    """Best-effort active window TITLE only. Windows via ctypes;
    elsewhere returns None (Nova messages still watched)."""
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return None
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return None
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        return buf.value or None
    except Exception:
        return None
