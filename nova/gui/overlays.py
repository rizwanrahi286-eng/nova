"""Nova — overlays: the rail dialogs (MEMORY / SKILLS / CHARACTER /
SETTING — Stonic front, 2026-12-06) plus REPORT, which lives in
NOTES instead of the rail (v5: no longer in the Visual Hub header
either — the mockup's hub header is just Visual Hub / Gesture).

MEMORY shows REAL counts from the local per-user store — never sample
data. If the user is not signed in to a Nova account yet, the overlay
says so plainly (the per-user fix is the account system, P2).

SETTING is real toggles wired to nova.config.Config, not decoration.

The first-run login is LOCAL-FIRST: the account is created on this
machine (password hashed with scrypt, never stored in plaintext) and
works without any cloud. Cloud sync appears only when a Supabase
project is configured (P2) — until then the login screen says so
plainly instead of faking a cloud sync.

NOTE (front reset, 2026-12-05): the live auth flow is now
nova.gui.auth_window.AuthWindow — sign-up -> log-in -> API key, with
the dashboard hidden until auth finishes. LoginOverlay below is kept
only for backwards compatibility; run_gui no longer uses it.
"""

from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path

from PyQt6.QtCore import Qt, QPropertyAnimation, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QPainter, QPainterPath
from PyQt6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFrame, QLabel,
                             QSizePolicy,
                             QLineEdit, QPushButton, QScrollArea,
                             QStackedWidget, QTextEdit,
                             QVBoxLayout, QHBoxLayout, QWidget)
from PyQt6.sip import delete as _sip_delete

from ..auth import AccountStore
from ..keystore import Keystore
from ..voice import (DEFAULT_LIVE_VOICE, LIVE_VOICES, describe_voice)
from .icons import icon
from .theme import (BG, GREY_DIM, GREY_TEXT, PANEL, PANEL_2, PANEL_BORDER,
                    STONIC_CYAN, WHITE, display_font, mono_font)

# Stonic palette (same as the dashboard — one style everywhere).
# The old agency names are kept as aliases so the overlay bodies
# (written against them) flip to dark without a rewrite.
CYAN = STONIC_CYAN
CYAN_DEEP = "#0E7490"
INK = "#E5E7EB"
LINE = PANEL_BORDER
MUTED = GREY_TEXT
NAVY = PANEL
NAVY_2 = PANEL_2
PAPER = WHITE
PAPER_WARM = PANEL_2

_CARD_STYLE = f"""
    QDialog {{ background: transparent; border: none; }}
    QLabel {{ color: {PAPER}; background: transparent; }}
    QLineEdit, QComboBox {{ background: {NAVY_2}; color: {PAPER};
        border: 1px solid {LINE}; border-radius: 10px; padding: 8px; }}
    QCheckBox {{ color: {PAPER}; background: transparent;
        font-family: Inter; }}
    QComboBox::drop-down {{ border: none; width: 24px; }}
    QLineEdit:focus, QComboBox:focus {{ border: 1px solid {CYAN}; }}
    QPushButton {{ background: {NAVY_2}; color: {CYAN};
        border: 1px solid {CYAN}; border-radius: 999px;
        padding: 8px 16px; }}
    QPushButton:hover {{ background: #12303A; }}
"""

def _title_label(text: str) -> QLabel:
    lab = QLabel(text)
    lab.setFont(display_font(16, 700))
    return lab


def _close_button(dialog: QDialog) -> QPushButton:
    btn = QPushButton()
    btn.setIcon(icon("close", PAPER, 15))
    btn.setToolTip("Close")
    btn.setFixedSize(28, 28)
    btn.setStyleSheet(f"background: transparent; color: {PAPER}; "
                      f"border: 1px solid {MUTED}; border-radius: 14px;")
    btn.clicked.connect(dialog.close)
    return btn


class OverlayDialog(QDialog):
    """Frameless overlay card, 660px box (round-2 spec).

    Stonic style: dark chamfered card (painted polygon, translucent
    background so the cut corners are really cut), thin border.
    The dialog's own stylesheet is transparent — children get their
    colours from _CARD_STYLE's scoped rules, never from a cascading
    unqualified background/border rule."""

    def __init__(self, parent, title: str, scroll: bool = True):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint
                            | Qt.WindowType.Dialog)
        self.setModal(True)
        self.setFixedSize(660, 580)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setStyleSheet(_CARD_STYLE)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        head = QHBoxLayout()
        head.addWidget(_title_label(title))
        head.addStretch()
        head.addWidget(_close_button(self))
        layout.addLayout(head)
        # Body in a scroll area (reset fix 2026-12-06): Settings grew
        # past 580px of content, so the fixed dialog squeezed the rows
        # and their text painted over each other (screenshot showed
        # headings overlapping checkboxes and the bottom key row cut).
        # The scroll area absorbs the overflow instead.
        if not scroll:
            # Page manages its own scrolling (Settings/Profile):
            # no double scrollbar around the whole dialog.
            self.body = QVBoxLayout()
            layout.addLayout(self.body, 1)
            return
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet(
            "QScrollArea { background: transparent; border: none; }"
            "QScrollBar:vertical { background: transparent; width: 8px; }"
            "QScrollBar::handle:vertical { background: #3A4A5A;"
            " border-radius: 4px; min-height: 24px; }"
            "QScrollBar::handle:vertical:hover { background: #00C8F0; }")
        content = QWidget()
        content.setStyleSheet("background: transparent;")
        self.body = QVBoxLayout(content)
        scroll.setWidget(content)
        layout.addWidget(scroll)

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt naming
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        c = 14
        poly = QPainterPath()
        poly.moveTo(c, 0)
        poly.lineTo(w - c, 0)
        poly.lineTo(w, c)
        poly.lineTo(w, h - c)
        poly.lineTo(w - c, h)
        poly.lineTo(c, h)
        poly.lineTo(0, h - c)
        poly.lineTo(0, c)
        poly.closeSubpath()
        p.fillPath(poly, QColor(NAVY))
        p.setPen(QColor(LINE))
        p.drawPath(poly)


class MemoryOverlay(OverlayDialog):
    def __init__(self, parent, agent):
        super().__init__(parent, "MEMORY")
        counts = agent.memory_counts()
        tasks = counts["tasks"]
        note = QLabel(
            "Your own memory appears here after you sign in with your Nova "
            "account. Memory is stored on this device only — nothing is "
            "uploaded.")
        note.setWordWrap(True)
        note.setStyleSheet(f"color: {CYAN}; font-size: 12px;")
        self.body.addWidget(note)
        stats = QLabel(
            f"Facts stored: {counts['json_facts']}  ·  "
            f"Tasks: {tasks['total']} total ({tasks['open']} open, "
            f"{tasks['done']} done)  ·  "
            f"Profile rows: {counts['sqlite_total']}")
        stats.setFont(mono_font(12))
        self.body.addWidget(stats)
        # Real saved memories (never sample data).
        mem_head = QLabel("SAVED MEMORIES")
        mem_head.setFont(display_font(12, 700))
        mem_head.setStyleSheet(f"color: {CYAN};")
        self.body.addWidget(mem_head)
        memories = agent.list_memories(limit=20)
        if not memories:
            self.body.addWidget(QLabel(
                "Koi saved memory nahi hai — chat mein 'yaad rakho: ...' "
                "likh kar save karein (jaise: 'yaad rakho: meri bike ka "
                "number XYZ hai')."))
        for mem in memories:
            text = (mem['value'] if mem['key'] == "note"
                    else f"{mem['key']}: {mem['value']}")
            lab = QLabel(f"[{mem['category']}] {text}")
            lab.setWordWrap(True)
            lab.setStyleSheet(f"color: {GREY_TEXT}; font-size: 12px;")
            self.body.addWidget(lab)
        profile = agent.config.get("profile") or {}
        rows = [
            ("Name", (profile.get("first_name") or "") + " "
             + (profile.get("last_name") or "") or "[not set]"),
            ("Language", profile.get("language") or "auto"),
            ("Timezone", profile.get("timezone") or "[auto-detected]"),
            ("Projects", "stored facts appear here"),
            ("Tasks", f"{tasks['open']} open"),
            ("Preferences", "stored facts appear here"),
        ]
        for key, value in rows:
            row = QLabel(f"{key}:  {value}")
            row.setStyleSheet(f"color: {GREY_TEXT};")
            self.body.addWidget(row)
        self.body.addStretch()


class SkillsOverlay(OverlayDialog):
    def __init__(self, parent, agent):
        super().__init__(parent, "SKILLS")
        groups = {
            "Apps & System": ["open_app", "computer_control",
                              "computer_settings", "desktop_control",
                              "system_info", "startup_manager", "reminder",
                              "routines", "chain_templates"],
            "Files": ["file_controller", "file_organizer", "bulk_rename",
                      "system_cleanup", "file_processor"],
            "Screen & Clipboard": ["screen_reader", "clipboard_history"],
            "Web & Media": ["browser_control", "web_search",
                            "weather_report", "youtube_video",
                            "video_player", "flight_finder", "game_updater"],
            "Work": ["code_helper", "send_message", "background_tasks",
                     "dev_agent"],
            "Memory & Notes": ["notes", "save_memory", "recall_memory"],
        }
        total = len(agent.tools.names())
        plugins = agent.plugins.names()
        head = QLabel(f"{total} tools + {len(plugins)} plugins = "
                      f"{total + len(plugins)}  ·  Agent Team "
                      "(Director / Researcher / Builder / QA)")
        head.setFont(mono_font(12))
        head.setStyleSheet(f"color: {CYAN};")
        self.body.addWidget(head)
        plug = QLabel("Plugins:  " + ", ".join(plugins))
        plug.setWordWrap(True)
        plug.setStyleSheet(f"color: {GREY_TEXT}; font-size: 12px;")
        self.body.addWidget(plug)
        critical = QLabel(
            "Hands that ask first: critical actions (delete, shutdown, "
            "payments) NEVER run silently — Nova asks first, or the "
            "tool refuses without confirmation. Files stay on this PC "
            "unless you ask Nova to send or share them.")
        critical.setWordWrap(True)
        critical.setStyleSheet(f"color: {MUTED}; font-size: 11px;")
        self.body.addWidget(critical)
        for group, names in groups.items():
            lab = QLabel(f"{group}:  " + ", ".join(names))
            lab.setWordWrap(True)
            lab.setStyleSheet(f"color: {GREY_TEXT}; font-size: 12px;")
            self.body.addWidget(lab)
        self.body.addStretch()


class CharacterOverlay(OverlayDialog):
    """CHARACTER — Nova's persona: who Nova is, how it speaks, what
    it can do. (Stonic front: CHARACTER is a rail item again.)

    The personality picker is REAL: it writes
    profile.personality (+ custom text) to config, and the agent's
    personality_instruction() feeds that tone into the model system
    prompt and the Live voice session — pick "mentor" and Nova
    explains step by step; pick "best friend" and it talks warm.
    """

    def __init__(self, parent, agent):
        super().__init__(parent, "CHARACTER")
        self.agent = agent
        profile = agent.config.get("profile") or {}
        name = ((profile.get("first_name") or "") + " "
                + (profile.get("last_name") or "")).strip()
        rows = [
            ("Name", "Nova — Weblitex ka personal AI assistant"),
            ("Account holder", name or "[not set — sign up first]"),
            ("Voice", describe_voice(
                str(agent.config.get("voice", "gender",
                                     default="female") or "female"))),
            ("Languages", "English · Roman Urdu · Sindhi (auto-detect)"),
        ]
        for key, value in rows:
            lab = QLabel(f"{key}:  {value}")
            lab.setWordWrap(True)
            # GREY_TEXT, not the old warm-paper colour (that alias
            # is PANEL_2 now — near-black, unreadable on the card).
            lab.setStyleSheet(f"color: {GREY_TEXT}; font-size: 12px;")
            self.body.addWidget(lab)
        head = QLabel("PERSONALITY — Nova kis lehje mein baat kare?")
        head.setFont(display_font(12, 700))
        head.setStyleSheet(f"color: {CYAN};")
        self.body.addWidget(head)
        note = QLabel(
            "Assistant — seedha, practical jawab. Mentor — step by step, "
            "example ke saath. Best friend — warm aur encouraging. "
            "Custom — apni marzi ka character likhein. Ye pick asal "
            "mein Nova ke tone ko badalti hai (model + Live voice).")
        note.setWordWrap(True)
        note.setStyleSheet(f"color: {MUTED}; font-size: 11px;")
        self.body.addWidget(note)
        row = QHBoxLayout()
        row.addWidget(QLabel("Personality:"))
        self.personality_pick = QComboBox()
        self.personality_pick.addItems(
            ["assistant", "mentor", "best_friend", "custom"])
        current = agent.personality()
        self.personality_pick.setCurrentText(current)
        self.personality_pick.currentTextChanged.connect(
            self._on_personality_changed)
        row.addWidget(self.personality_pick, 1)
        self.body.addLayout(row)
        self.custom_edit = QLineEdit(
            str(agent.config.get("profile", "custom_personality",
                                 default="") or ""))
        self.custom_edit.setPlaceholderText(
            "Custom character — jaise: 'a funny pirate captain who "
            "explains tech simply'")
        self.custom_edit.setStyleSheet(
            f"background: {NAVY}; border: 1px solid {LINE}; "
            f"border-radius: 10px; padding: 10px; color: {PAPER};")
        self.custom_edit.setVisible(current == "custom")
        self.body.addWidget(self.custom_edit)
        self.personality_status = QLabel(
            "Current: " + agent.personality_instruction()[:160] + "…")
        self.personality_status.setWordWrap(True)
        self.personality_status.setFont(mono_font(11))
        self.personality_status.setStyleSheet(f"color: {MUTED};")
        self.body.addWidget(self.personality_status)
        save = QPushButton("Save personality")
        save.clicked.connect(self._save_personality)
        self.body.addWidget(save)
        self.body.addStretch()

    def _on_personality_changed(self, value: str) -> None:
        self.custom_edit.setVisible(value == "custom")

    def _save_personality(self) -> None:
        picked = self.personality_pick.currentText()
        self.agent.config.set("profile", "personality", value=picked)
        self.agent.config.set(
            "profile", "custom_personality",
            value=self.custom_edit.text().strip())
        self.personality_status.setText(
            "Saved: " + self.agent.personality_instruction()[:160] + "…")



class ReportOverlay(OverlayDialog):
    def __init__(self, parent, agent):
        super().__init__(parent, "DAILY REPORT")
        data = agent.report_data()
        stats = QLabel(f"{data['today']} today  ·  {data['done']} done  ·  "
                       f"{data['doing']} doing  ·  {data['queued']} queued")
        stats.setFont(mono_font(13))
        stats.setStyleSheet(f"color: {CYAN};")
        self.body.addWidget(stats)
        tabs = QLabel("TODAY  ·  DONE  ·  DOING  ·  TASKS")
        tabs.setFont(mono_font(11))
        tabs.setStyleSheet(f"color: {MUTED};")
        self.body.addWidget(tabs)
        if not data["tasks"]:
            self.body.addWidget(QLabel("Koi task nahi hai — abhi sab done hai."))
        for task in data["tasks"][:8]:
            card = QFrame()
            card.setStyleSheet(f"background: {NAVY_2}; border-radius: 10px;")
            lay = QVBoxLayout(card)
            title = QLabel(f"[{task['id']}] {task['title']}")
            title.setFont(display_font(13, 600))
            lay.addWidget(title)
            detail = QLabel(f"Status: {task['status']}"
                            + (f"  ·  Due: {task['due']}" if task.get("due") else "")
                            + f"  ·  Created: {task.get('created', '')}")
            detail.setFont(mono_font(11))
            detail.setStyleSheet(f"color: {MUTED};")
            lay.addWidget(detail)
            history = task.get("history", [])
            if history:
                last = history[-1]
                lay.addWidget(QLabel(
                    f"Last: {last.get('at', '')} — {last.get('detail', '')}"))
            self.body.addWidget(card)
        self.body.addStretch()


def _profile_data(agent) -> dict:
    """Merged profile: account.json first, config profile fallback."""
    data: dict = {}
    try:
        data = AccountStore(agent.paths.base / "account.json").profile()
    except Exception:
        data = {}
    cfg_profile = agent.config.get("profile") or {}
    for key in ("first_name", "last_name", "country", "about",
                "language", "timezone"):
        if not str(data.get(key) or "").strip():
            data[key] = cfg_profile.get(key, "")
    data.setdefault("email", "")
    return data


def _full_name(data: dict) -> str:
    return " ".join(p for p in (
        str(data.get("first_name") or "").strip(),
        str(data.get("last_name") or "").strip()) if p)


def _avatar_label(data: dict, size: int = 72) -> QLabel:
    name = _full_name(data)
    initial = (name[:1] or str(data.get("email") or "N")[:1]).upper()
    lab = QLabel(initial)
    lab.setFixedSize(size, size)
    lab.setAlignment(Qt.AlignmentFlag.AlignCenter)
    lab.setFont(display_font(max(14, size // 3), 700))
    lab.setStyleSheet(
        f"color: {WHITE}; background: qlineargradient(x1:0, y1:0, "
        f"x2:1, y2:1, stop:0 #2563EB, stop:0.55 #0891B2, "
        f"stop:1 #F59E0B); border: 2px solid #2A3A4A; "
        f"border-radius: {size // 2}px;")
    return lab


class ProfileOverlay(OverlayDialog):
    """Profile detail — opened by clicking the avatar (the 'M').

    Shows the real account profile (name, email, country, about,
    language, timezone, member-since, account type) and jumps to
    Settings -> Profile for editing. Nothing is invented: empty
    fields say so plainly."""

    edit_requested = pyqtSignal()

    def __init__(self, parent, agent):
        super().__init__(parent, "PROFILE", scroll=False)
        self.agent = agent
        self.setFixedSize(580, 690)
        data = _profile_data(agent)
        self.profile_data = data
        self.body.setSpacing(10)
        head = QHBoxLayout()
        head.setSpacing(16)
        head.addWidget(_avatar_label(data, 76))
        who = QVBoxLayout()
        who.setSpacing(2)
        name = QLabel(_full_name(data) or "Nova user")
        name.setFont(display_font(20, 700))
        name.setStyleSheet(f"color: {WHITE};")
        name.setWordWrap(True)
        who.addWidget(name)
        email = QLabel(str(data.get("email") or
                           "Email not set — sign up first"))
        email.setFont(display_font(12, 400))
        email.setStyleSheet(f"color: {GREY_TEXT};")
        email.setWordWrap(True)
        who.addWidget(email)
        badge = QLabel("●  Local account — data stays on this PC"
                       if "supabase" not in str(data.get("cloud", ""))
                       else "●  Cloud account (Supabase) + local mirror")
        badge.setFont(display_font(11, 600))
        badge.setStyleSheet(f"color: {CYAN};")
        who.addWidget(badge)
        head.addLayout(who, 1)
        self.body.addLayout(head)
        created = str(data.get("created") or "")[:10]
        rows = [
            ("profile", "Full name", _full_name(data) or "Not set"),
            ("email", "Email (login ID)",
             str(data.get("email") or "Not set")),
            ("globe", "Country", str(data.get("country") or "Not set")),
            ("language", "Language",
             str(data.get("language") or "auto")),
            ("history", "Timezone",
             str(data.get("timezone") or "Auto-detected")),
            ("check", "Member since", created or "Not recorded"),
            ("feedback", "About", str(data.get("about") or "Not set")),
        ]
        for icon_name, label, value in rows:
            card = QFrame()
            card.setObjectName("profile_row")
            card.setStyleSheet(
                f"QFrame#profile_row {{ background: {PANEL_2}; "
                f"border: 1px solid {LINE}; border-radius: 12px; }}")
            row = QHBoxLayout(card)
            row.setContentsMargins(14, 8, 14, 8)
            row.setSpacing(12)
            ic = QLabel()
            ic.setPixmap(icon(icon_name, CYAN, 20).pixmap(20, 20))
            row.addWidget(ic)
            texts = QVBoxLayout()
            texts.setSpacing(1)
            lab = QLabel(label.upper())
            lab.setFont(display_font(10, 700))
            lab.setStyleSheet(f"color: {GREY_DIM}; letter-spacing: 1px;")
            texts.addWidget(lab)
            val = QLabel(value)
            val.setFont(display_font(13, 500))
            val.setStyleSheet(f"color: {WHITE};")
            val.setWordWrap(True)
            val.setTextInteractionFlags(
                Qt.TextInteractionFlag.TextSelectableByMouse)
            texts.addWidget(val)
            row.addLayout(texts, 1)
            self.body.addWidget(card)
        edit = QPushButton("Edit profile")
        edit.setIcon(icon("edit", "#050508", 16))
        edit.setFont(display_font(13, 700))
        edit.setCursor(Qt.CursorShape.PointingHandCursor)
        edit.setStyleSheet(
            f"background: {CYAN}; color: #050508; border: none; "
            f"border-radius: 999px; padding: 11px 18px;")
        edit.clicked.connect(self._on_edit)
        self.edit_btn = edit
        self.body.addWidget(edit)
        note = QLabel(
            "Email aapki login ID hai — profile edit mein email change "
            "nahi hota, taake log-in aur password reset kabhi na "
            "tootein. Baaki sab Settings → Profile se badal sakte hain.")
        note.setWordWrap(True)
        note.setFont(display_font(11, 400))
        note.setStyleSheet(f"color: {MUTED};")
        self.body.addWidget(note)
        self.body.addStretch()

    def _on_edit(self) -> None:
        self.edit_requested.emit()
        self.accept()


class SettingsOverlay(OverlayDialog):
    """High-level Settings (2026-12-23 redesign).

    Two-pane professional layout: left category nav with line icons
    + settings search, right scrollable page of cards (title +
    plain description + control). Profile editing lives here
    (Settings -> Profile) and writes through AccountStore +
    config; every toggle is wired to Config exactly as before —
    changing one saves it immediately."""

    changed = pyqtSignal()

    _PAGES = (
        ("profile", "Profile", "profile"),
        ("voice", "Voice", "voice"),
        ("language", "Language & Wake", "language"),
        ("awareness", "Awareness & Camera", "awareness"),
        ("appearance", "Appearance", "appearance"),
        ("privacy", "Privacy", "privacy"),
        ("notifications", "Notifications", "notifications"),
        ("engine", "Engine & Keys", "engine"),
        ("email", "Email Server", "email"),
        ("startup", "Startup", "startup"),
    )

    def __init__(self, parent, agent, page: str = "profile"):
        super().__init__(parent, "SETTINGS", scroll=False)
        self.agent = agent
        cfg = agent.config
        self._toggles: list[tuple[QCheckBox, tuple, bool]] = []
        self._search_rows: list[tuple[str, str]] = []  # (text, page)
        # Responsive dialog size: roomy on desktop, never wider
        # than the parent window.
        pw = parent.width() if parent is not None else 1280
        ph = parent.height() if parent is not None else 800
        self.setFixedSize(max(720, min(960, pw - 48)),
                          max(540, min(680, ph - 48)))
        self.body.setContentsMargins(0, 4, 0, 0)
        self.body.setSpacing(0)
        shell = QHBoxLayout()
        shell.setContentsMargins(0, 0, 0, 0)
        shell.setSpacing(16)
        # ── left nav ──────────────────────────────────────────────
        nav = QFrame()
        nav.setObjectName("settings_nav")
        nav.setFixedWidth(228)
        nav.setStyleSheet(
            f"QFrame#settings_nav {{ background: {PANEL_2}; "
            f"border: 1px solid {LINE}; border-radius: 16px; }}")
        nav_lay = QVBoxLayout(nav)
        nav_lay.setContentsMargins(12, 14, 12, 14)
        nav_lay.setSpacing(4)
        data = _profile_data(agent)
        mini = QHBoxLayout()
        mini.setSpacing(10)
        self._nav_avatar = _avatar_label(data, 40)
        mini.addWidget(self._nav_avatar)
        who = QVBoxLayout()
        who.setSpacing(0)
        self._nav_name = QLabel(_full_name(data) or "Nova user")
        self._nav_name.setFont(display_font(12, 700))
        self._nav_name.setWordWrap(False)
        self._nav_name.setStyleSheet(f"color: {WHITE};")
        who.addWidget(self._nav_name)
        _em = str(data.get("email") or "Local account")
        if len(_em) > 26:
            _em = _em[:14] + "…" + _em[-11:]
        self._nav_email = QLabel(_em)
        self._nav_email.setFont(display_font(10, 400))
        self._nav_email.setStyleSheet(f"color: {GREY_TEXT};")
        self._nav_email.setWordWrap(True)
        self._nav_email.setSizePolicy(QSizePolicy.Policy.Ignored,
                                      QSizePolicy.Policy.Minimum)
        self._nav_name.setSizePolicy(QSizePolicy.Policy.Ignored,
                                     QSizePolicy.Policy.Minimum)
        who.addWidget(self._nav_email)
        mini.addLayout(who, 1)
        nav_lay.addLayout(mini)
        nav_lay.addSpacing(10)
        self._search = QLineEdit()
        self._search.setPlaceholderText("Search settings…")
        self._search.setFont(display_font(12, 400))
        self._search.setClearButtonEnabled(True)
        self._search.setStyleSheet(
            f"background: {NAVY}; color: {WHITE}; "
            f"border: 1px solid {LINE}; border-radius: 10px; "
            f"padding: 8px 10px;")
        self._search.textChanged.connect(self._on_search)
        nav_lay.addWidget(self._search)
        self._search_results = QVBoxLayout()
        self._search_results.setSpacing(2)
        nav_lay.addLayout(self._search_results)
        nav_lay.addSpacing(6)
        self._nav_btns: dict[str, QPushButton] = {}
        _nav_short = {"language": "Language & Wake",
                      "awareness": "Awareness"}
        for key, label, icon_name in self._PAGES:
            btn = QPushButton(
                _nav_short.get(key, label).replace("&", "&&"))
            btn.setIcon(icon(icon_name, GREY_TEXT, 17))
            btn.setFont(display_font(12, 600))
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setCheckable(True)
            btn.clicked.connect(
                lambda _c=False, k=key: self.show_page(k))
            nav_lay.addWidget(btn)
            self._nav_btns[key] = btn
        nav_lay.addStretch()
        foot = QLabel("Nova is FREE — no plans,\nno payments. Data stays\non this PC.")
        foot.setFont(display_font(10, 400))
        foot.setStyleSheet(f"color: {GREY_DIM};")
        nav_lay.addWidget(foot)
        shell.addWidget(nav)
        # ── right pages ───────────────────────────────────────────
        self._stack = QStackedWidget()
        self._stack.setStyleSheet("background: transparent;")
        self._page_lays: dict[str, QVBoxLayout] = {}
        for key, label, _icon_name in self._PAGES:
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.Shape.NoFrame)
            scroll.setHorizontalScrollBarPolicy(
                Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            scroll.setStyleSheet(
                "QScrollArea { background: transparent; border: none; }"
                "QScrollBar:vertical { background: transparent; "
                "width: 8px; }"
                "QScrollBar::handle:vertical { background: #3A4A5A; "
                "border-radius: 4px; min-height: 24px; }"
                "QScrollBar::handle:vertical:hover { "
                "background: #22D3EE; }")
            content = QWidget()
            content.setStyleSheet("background: transparent;")
            content.setMinimumWidth(0)
            content.setSizePolicy(QSizePolicy.Policy.Ignored,
                                  QSizePolicy.Policy.Preferred)
            lay = QVBoxLayout(content)
            lay.setContentsMargins(2, 2, 10, 12)
            lay.setSpacing(10)
            head = QLabel(label)
            head.setFont(display_font(17, 700))
            head.setStyleSheet(f"color: {WHITE};")
            lay.addWidget(head)
            scroll.setWidget(content)
            scroll.viewport().setStyleSheet(
                "background: transparent;")
            self._page_lays[key] = lay
            self._stack.addWidget(scroll)
        shell.addWidget(self._stack, 1)
        self.body.addLayout(shell, 1)

        self._build_profile_page(cfg)
        self._build_voice_page(cfg)
        self._build_language_page(cfg)
        self._build_toggle_page(cfg, "awareness", [
            ("Awareness (top bar)", ("awareness", "enabled"),
             "Nova local work context (messages + active window "
             "title) dekh kar madad suggest karta hai. OFF = privacy, "
             "context clear, kuch record nahi."),
            ("Camera", ("camera", "enabled"),
             "Camera alag switch hai, default OFF. ON kiye baghair "
             "Nova camera kabhi istemal nahi karta."),
        ])
        self._build_toggle_page(cfg, "appearance", [
            ("Animations", ("appearance", "animations"),
             "Wave Flow, globe aur figure ki smooth animation. OFF "
             "par calm static frame (reduced motion)."),
        ], extra=self._appearance_extra)
        self._build_toggle_page(cfg, "privacy", [
            ("Memory on-device", ("privacy", "memory_on_device"),
             "Yaadein sirf is PC par rehti hain, upload nahi hotin."),
            ("Save voice recordings",
             ("privacy", "save_voice_recordings"),
             "Voice recordings save karna — default OFF."),
            ("Analytics", ("privacy", "analytics"),
             "Usage analytics bhejna — default OFF."),
            ("Crash reports", ("privacy", "crash_reports"),
             "Crash report bhejna — default OFF."),
        ])
        self._build_toggle_page(cfg, "notifications", [
            ("Daily brief", ("notifications", "daily_brief"),
             "Subah ka daily brief (08:00) aur shaam summary."),
            ("Task reminders", ("notifications", "task_reminders"),
             "Tasks aur reminders ki alerts."),
            ("Headline alerts", ("notifications", "headline_alerts"),
             "Your World headlines ki alerts."),
        ])
        self._build_engine_page(cfg)
        self._build_email_page(cfg)
        self._build_toggle_page(cfg, "startup", [
            ("Launch on boot", ("startup", "launch_on_boot"),
             "Windows start par Nova khud khule."),
        ], extra=self._startup_extra)
        for lay in self._page_lays.values():
            lay.addStretch()
        self.show_page(page if page in self._page_lays else "profile")

    # -- page helpers ------------------------------------------------------
    def show_page(self, key: str) -> None:
        keys = [k for k, _l, _i in self._PAGES]
        if key not in keys:
            key = "profile"
        self._stack.setCurrentIndex(keys.index(key))
        self.current_page = key
        for k, btn in self._nav_btns.items():
            active = k == key
            btn.setChecked(active)
            btn.setIcon(icon(dict((kk, ii) for kk, _l, ii
                                  in self._PAGES)[k],
                             CYAN if active else GREY_TEXT, 17))
            btn.setStyleSheet(
                f"QPushButton {{ color: {WHITE if active else GREY_TEXT}; "
                f"background: {'#12303A' if active else 'transparent'}; "
                f"border: 1px solid {CYAN if active else 'transparent'}; "
                f"border-radius: 10px; padding: 8px 10px; "
                f"text-align: left; }}"
                f"QPushButton:hover {{ background: #16222E; "
                f"color: {WHITE}; }}")

    def _on_search(self, text: str) -> None:
        while self._search_results.count():
            item = self._search_results.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        q = text.strip().lower()
        if len(q) < 2:
            return
        shown = 0
        for row_text, page in self._search_rows:
            if q in row_text.lower() and shown < 6:
                btn = QPushButton(row_text)
                btn.setFont(display_font(11, 500))
                btn.setCursor(Qt.CursorShape.PointingHandCursor)
                btn.setStyleSheet(
                    f"QPushButton {{ color: {CYAN}; background: "
                    f"transparent; border: none; padding: 4px 6px; "
                    f"text-align: left; }}")
                btn.clicked.connect(
                    lambda _c=False, p=page: self.show_page(p))
                self._search_results.addWidget(btn)
                shown += 1
        if not shown:
            lab = QLabel("No setting matches.")
            lab.setFont(display_font(11, 400))
            lab.setStyleSheet(f"color: {GREY_DIM};")
            self._search_results.addWidget(lab)

    def _card(self, page: str, title: str,
              desc: str = "") -> QVBoxLayout:
        card = QFrame()
        card.setObjectName("setting_card")
        card.setMinimumWidth(0)
        card.setSizePolicy(QSizePolicy.Policy.Expanding,
                           QSizePolicy.Policy.Minimum)
        card.setStyleSheet(
            f"QFrame#setting_card {{ background: {PANEL_2}; "
            f"border: 1px solid {LINE}; border-radius: 14px; }}")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(16, 13, 16, 13)
        lay.setSpacing(6)
        if title:
            lab = QLabel(title)
            lab.setFont(display_font(13, 700))
            lab.setStyleSheet(f"color: {WHITE};")
            lab.setWordWrap(True)
            lab.setSizePolicy(QSizePolicy.Policy.Ignored,
                              QSizePolicy.Policy.Minimum)
            lay.addWidget(lab)
            self._search_rows.append((title, page))
        if desc:
            d = QLabel(desc)
            d.setFont(display_font(11, 400))
            d.setStyleSheet(f"color: {GREY_TEXT};")
            d.setWordWrap(True)
            d.setSizePolicy(QSizePolicy.Policy.Ignored,
                            QSizePolicy.Policy.Minimum)
            lay.addWidget(d)
        self._page_lays[page].addWidget(card)
        return lay

    def _toggle_row(self, page: str, label: str, keys: tuple,
                    desc: str) -> QCheckBox:
        lay = self._card(page, "", "")
        row = QHBoxLayout()
        row.setSpacing(12)
        texts = QVBoxLayout()
        texts.setSpacing(2)
        lab = QLabel(label)
        lab.setFont(display_font(13, 600))
        lab.setStyleSheet(f"color: {WHITE};")
        lab.setWordWrap(True)
        lab.setSizePolicy(QSizePolicy.Policy.Ignored,
                          QSizePolicy.Policy.Minimum)
        texts.addWidget(lab)
        if desc:
            d = QLabel(desc)
            d.setFont(display_font(11, 400))
            d.setStyleSheet(f"color: {GREY_TEXT};")
            d.setWordWrap(True)
            d.setSizePolicy(QSizePolicy.Policy.Ignored,
                            QSizePolicy.Policy.Minimum)
            texts.addWidget(d)
        row.addLayout(texts, 1)
        box = QCheckBox(label)
        # The checkbox text is the accessible/test name; visually the
        # row label carries it, so hide the duplicate text by making
        # it transparent and zero-width-ish via stylesheet colour.
        box.setChecked(bool(self.agent.config.get(*keys, default=False)))
        box.setCursor(Qt.CursorShape.PointingHandCursor)
        box.setFixedWidth(46)
        box.setStyleSheet(
            f"QCheckBox {{ color: transparent; spacing: 0px; }}"
            f"QCheckBox::indicator {{ width: 40px; height: 22px; "
            f"border-radius: 11px; border: 1px solid {LINE}; "
            f"background: #1A2432; }}"
            f"QCheckBox::indicator:checked {{ background: {CYAN}; "
            f"border: 1px solid {CYAN}; }}"
            f"QCheckBox::indicator:hover {{ border: 1px solid {CYAN}; }}")
        box.stateChanged.connect(
            lambda _s, k=keys, b=box: (
                self.agent.config.set(*k, value=b.isChecked()),
                self.changed.emit()))
        row.addWidget(box)
        lay.addLayout(row)
        self._search_rows.append((label, page))
        return box

    def _build_toggle_page(self, cfg, page, items, extra=None):
        for label, keys, desc in items:
            self._toggle_row(page, label, keys, desc)
        if extra is not None:
            extra(cfg)

    def _field(self, lay, label, value="", placeholder="",
               password=False):
        lab = QLabel(label)
        lab.setFont(display_font(11, 700))
        lab.setStyleSheet(f"color: {GREY_TEXT}; letter-spacing: 1px;")
        lay.addWidget(lab)
        edit = QLineEdit(value)
        edit.setPlaceholderText(placeholder)
        edit.setFont(display_font(13, 400))
        if password:
            edit.setEchoMode(QLineEdit.EchoMode.Password)
        edit.setStyleSheet(
            f"background: {NAVY}; color: {WHITE}; "
            f"border: 1px solid {LINE}; border-radius: 10px; "
            f"padding: 9px 11px;")
        lay.addWidget(edit)
        return edit

    def _primary_btn(self, text, slot, icon_name=None):
        btn = QPushButton(text)
        if icon_name:
            btn.setIcon(icon(icon_name, "#050508", 16))
        btn.setFont(display_font(13, 700))
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setStyleSheet(
            f"QPushButton {{ background: {CYAN}; color: #050508; "
            f"border: none; border-radius: 999px; padding: 10px 18px; }}"
            f"QPushButton:hover {{ background: #67E8F9; }}")
        btn.clicked.connect(slot)
        return btn

    # -- Profile page --------------------------------------------------------
    def _build_profile_page(self, cfg) -> None:
        data = _profile_data(self.agent)
        lay = self._card(
            "profile", "Edit profile",
            "Naam, country aur about yahan se badlein — avatar, "
            "greeting aur profile detail foran update ho jate hain. "
            "Email login ID hai, is liye yahan change nahi hota.")
        top = QHBoxLayout()
        top.setSpacing(14)
        self._profile_avatar = _avatar_label(data, 64)
        top.addWidget(self._profile_avatar)
        who = QVBoxLayout()
        self._profile_name_lab = QLabel(_full_name(data) or "Nova user")
        self._profile_name_lab.setFont(display_font(16, 700))
        self._profile_name_lab.setStyleSheet(f"color: {WHITE};")
        who.addWidget(self._profile_name_lab)
        em = QLabel(str(data.get("email") or "Email not set"))
        em.setFont(display_font(12, 400))
        em.setStyleSheet(f"color: {GREY_TEXT};")
        who.addWidget(em)
        top.addLayout(who, 1)
        lay.addLayout(top)
        row = QHBoxLayout()
        row.setSpacing(12)
        left = QVBoxLayout()
        self._prof_first = self._field(
            left, "FIRST NAME", str(data.get("first_name") or ""))
        row.addLayout(left, 1)
        right = QVBoxLayout()
        self._prof_last = self._field(
            right, "LAST NAME", str(data.get("last_name") or ""))
        row.addLayout(right, 1)
        lay.addLayout(row)
        row2 = QHBoxLayout()
        row2.setSpacing(12)
        left2 = QVBoxLayout()
        self._prof_country = self._field(
            left2, "COUNTRY", str(data.get("country") or ""))
        row2.addLayout(left2, 1)
        right2 = QVBoxLayout()
        self._prof_tz = self._field(
            right2, "TIMEZONE", str(data.get("timezone") or ""),
            placeholder="Asia/Karachi")
        row2.addLayout(right2, 1)
        lay.addLayout(row2)
        self._prof_about = self._field(
            lay, "ABOUT", str(data.get("about") or ""),
            placeholder="Apne baare mein ek line")
        self.profile_status = QLabel("")
        self.profile_status.setWordWrap(True)
        self.profile_status.setFont(display_font(11, 500))
        self.profile_status.setStyleSheet(f"color: {MUTED};")
        lay.addWidget(self.profile_status)
        lay.addWidget(self._primary_btn(
            "Save profile", self._save_profile, "check"))
        # Password change card.
        play = self._card(
            "profile", "Change password",
            "Current password lazmi hai. Naya password kam az kam "
            "8 characters. Password kabhi plain text mein save "
            "nahi hota (scrypt hash).")
        self._pw_current = self._field(
            play, "CURRENT PASSWORD", password=True)
        self._pw_new = self._field(play, "NEW PASSWORD", password=True)
        self._pw_confirm = self._field(
            play, "CONFIRM NEW PASSWORD", password=True)
        self.password_status = QLabel("")
        self.password_status.setWordWrap(True)
        self.password_status.setFont(display_font(11, 500))
        self.password_status.setStyleSheet(f"color: {MUTED};")
        play.addWidget(self.password_status)
        play.addWidget(self._primary_btn(
            "Change password", self._change_password, "privacy"))

    def _save_profile(self) -> None:
        cfg = self.agent.config
        values = {
            "first_name": self._prof_first.text().strip(),
            "last_name": self._prof_last.text().strip(),
            "country": self._prof_country.text().strip(),
            "about": self._prof_about.text().strip(),
            "timezone": self._prof_tz.text().strip(),
        }
        store = AccountStore(self.agent.paths.base / "account.json")
        try:
            if store.exists():
                store.update_profile(
                    values["first_name"], values["last_name"],
                    values["country"], values["about"],
                    language=str(cfg.get("profile", "language",
                                         default="auto") or "auto"),
                    timezone=values["timezone"])
            else:
                for k in ("first_name", "last_name", "country", "about"):
                    if not values[k]:
                        raise ValueError(
                            f"{k.replace('_', ' ').title()} is required.")
        except ValueError as exc:
            self.profile_status.setText(str(exc))
            self.profile_status.setStyleSheet("color: #F87171;")
            return
        for key, value in values.items():
            cfg.set("profile", key, value=value)
        data = _profile_data(self.agent)
        self._profile_name_lab.setText(_full_name(data) or "Nova user")
        self._nav_name.setText(_full_name(data) or "Nova user")
        for old, size in ((self._profile_avatar, 64),
                          (self._nav_avatar, 40)):
            fresh = _avatar_label(data, size)
            old.setText(fresh.text())
        self.profile_status.setText(
            "Profile saved — avatar aur greeting update ho gaye.")
        self.profile_status.setStyleSheet(f"color: {CYAN};")
        self.changed.emit()

    def _change_password(self) -> None:
        if self._pw_new.text() != self._pw_confirm.text():
            self.password_status.setText(
                "New password aur confirm match nahi karte.")
            self.password_status.setStyleSheet("color: #F87171;")
            return
        store = AccountStore(self.agent.paths.base / "account.json")
        try:
            store.change_password(self._pw_current.text(),
                                  self._pw_new.text())
        except ValueError as exc:
            self.password_status.setText(str(exc))
            self.password_status.setStyleSheet("color: #F87171;")
            return
        for edit in (self._pw_current, self._pw_new, self._pw_confirm):
            edit.clear()
        self.password_status.setText(
            "Password change ho gaya — agle log-in par naya "
            "password lagega.")
        self.password_status.setStyleSheet(f"color: {CYAN};")

    # -- Voice page ----------------------------------------------------------
    def _build_voice_page(self, cfg) -> None:
        self._toggle_row(
            "voice", "Voice replies", ("voice", "voice_replies"),
            "Nova jawab bol kar bhi de (text hamesha chat mein).")
        self._toggle_row(
            "voice", "Voice enabled", ("voice", "enabled"),
            "Voice system on/off. OFF par sirf text chat.")
        lay = self._card(
            "voice", "Spoken voice",
            "Piper fasih (male) / aegis (female) Roman Urdu ke liye, "
            "Kokoro English ke liye, speed 1.0x. Jo asal mein "
            "installed hai wahi neeche dikhta hai.")
        self.voice_status = QLabel("")
        self.voice_status.setWordWrap(True)
        self.voice_status.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Minimum)
        self.voice_status.setFont(mono_font(11))
        self.voice_status.setStyleSheet(f"color: {MUTED};")
        lay.addWidget(self.voice_status)
        for label, items, key, default in (
                ("Voice gender (Piper):",
                 ["male", "female"], ("voice", "gender"), "female"),
                ("Live voice (Gemini):",
                 sorted(LIVE_VOICES), ("voice", "live_voice"),
                 DEFAULT_LIVE_VOICE)):
            row = QHBoxLayout()
            lab = QLabel(label)
            lab.setFont(display_font(12, 600))
            lab.setStyleSheet(f"color: {WHITE};")
            row.addWidget(lab)
            pick = QComboBox()
            pick.addItems(items)
            pick.setFont(display_font(12, 500))
            pick.setCurrentText(
                str(cfg.get(*key, default=default) or default))
            pick.currentTextChanged.connect(
                lambda v, k=key: (cfg.set(*k, value=v),
                                  self._refresh_voice_status(),
                                  self.changed.emit()))
            row.addWidget(pick, 1)
            lay.addLayout(row)
            if key == ("voice", "gender"):
                self._gender_pick = pick
            else:
                self._live_voice_pick = pick
        lang_note = QLabel(
            "Languages: English, Roman Urdu, Urdu, Sindhi — "
            "auto-detected per message. Spoken: English (Kokoro "
            "af_heart), Roman Urdu / Urdu (Piper aegis female by "
            "default / fasih male). Hindi (Devanagari) voice is not "
            "wired into Nova's TTS yet.")
        lang_note.setWordWrap(True)
        lang_note.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Minimum)
        lang_note.setFont(display_font(11, 400))
        lang_note.setStyleSheet(f"color: {MUTED};")
        lay.addWidget(lang_note)
        play = self._card(
            "voice", "Push-to-talk & hands-free",
            "PTT pill hold karein to mic khulta hai, chhorein to "
            "band. Key sirf Nova window focused ho to kaam karti "
            "hai (global hotkey nahi). Hands-free mein mic session "
            "khula rehta hai aur launch par voice auto-start hoti hai.")
        row = QHBoxLayout()
        lab = QLabel("Push-to-talk key:")
        lab.setFont(display_font(12, 600))
        lab.setStyleSheet(f"color: {WHITE};")
        row.addWidget(lab)
        self._ptt_pick = QComboBox()
        self._ptt_pick.addItems(["`", "Ctrl+Space", "Ctrl+`", "Insert"])
        _ptt_key = str(cfg.get("voice", "ptt_key", default="`") or "`")
        if _ptt_key not in ["`", "Ctrl+Space", "Ctrl+`", "Insert"]:
            _ptt_key = "`"
        self._ptt_pick.setCurrentText(_ptt_key)
        self._ptt_pick.setFont(display_font(12, 500))
        self._ptt_pick.currentTextChanged.connect(
            lambda v: (cfg.set("voice", "ptt_key", value=v),
                       self.changed.emit()))
        row.addWidget(self._ptt_pick, 1)
        play.addLayout(row)
        self._hands_free = QCheckBox(
            "Hands-free — always listening (default: voice "
            "auto-starts and Nova greets you on launch)")
        self._hands_free.setChecked(
            bool(cfg.get("voice", "hands_free", default=True)))
        self._hands_free.setFont(display_font(12, 500))
        self._hands_free.setStyleSheet(f"color: {WHITE};")
        self._hands_free.stateChanged.connect(
            lambda _s: (cfg.set("voice", "hands_free",
                                value=self._hands_free.isChecked()),
                        self.changed.emit()))
        play.addWidget(self._hands_free)
        self._refresh_voice_status()

    # -- Language & wake page --------------------------------------------------
    def _build_language_page(self, cfg) -> None:
        lay = self._card(
            "language", "Language",
            "Auto par Nova har message ki language khud pehchanta "
            "hai — English, Roman Urdu ya Sindhi — aur usi mein "
            "jawab deta hai.")
        row = QHBoxLayout()
        lab = QLabel("Language:")
        lab.setFont(display_font(12, 600))
        lab.setStyleSheet(f"color: {WHITE};")
        row.addWidget(lab)
        picker = QComboBox()
        picker.addItems(["auto", "en", "roman_urdu", "sindhi"])
        picker.setFont(display_font(12, 500))
        picker.setCurrentText(
            str(cfg.get("profile", "language", default="auto")))
        picker.currentTextChanged.connect(
            lambda v: (cfg.set("profile", "language", value=v),
                       self.changed.emit()))
        row.addWidget(picker, 1)
        lay.addLayout(row)
        self._toggle_row(
            "language", "Wake word ('Hey Nova')",
            ("wake_word", "enabled"),
            "'Hey Nova' / 'Nova suno' se command shuru karein. "
            "Hands-free default mein Nova pehle se sun raha hota hai.")
        wlay = self._card(
            "language", "Wake phrase",
            "Woh jumla jis se Nova jaagta hai.")
        row = QHBoxLayout()
        lab = QLabel("Wake phrase:")
        lab.setFont(display_font(12, 600))
        lab.setStyleSheet(f"color: {WHITE};")
        row.addWidget(lab)
        self._wake_phrase = QLineEdit(
            str(cfg.get("wake_word", "phrase", default="hey nova")
                or "hey nova"))
        self._wake_phrase.setPlaceholderText("hey nova")
        self._wake_phrase.setFont(display_font(12, 400))
        self._wake_phrase.editingFinished.connect(
            lambda: cfg.set("wake_word", "phrase",
                            value=self._wake_phrase.text().strip()
                            or "hey nova"))
        row.addWidget(self._wake_phrase, 1)
        wlay.addLayout(row)

    def _appearance_extra(self, cfg) -> None:
        lay = self._card(
            "appearance", "Theme & font",
            "Nova ka professional dark theme: near-black panels, "
            "cyan accent, bundled Inter font poori app mein "
            "(headings, settings, chat — har jagah) aur JetBrains "
            "Mono technical text ke liye. Font files app ke saath "
            "aati hain, system font par depend nahi.")

    def _startup_extra(self, cfg) -> None:
        lay = self._card(
            "startup", "Auto-update",
            "Update check sirf fresh open par hota hai — running "
            "session kabhi interrupt nahi hoti. Update/Skip aap "
            "ke haath mein, data aur API key mehfooz rehte hain.")
        self._toggle_row(
            "startup", "Check for updates on open",
            ("updates", "auto_check"),
            "Fresh open par naya version check karein.")

    # -- Engine page -----------------------------------------------------------
    def _build_engine_page(self, cfg) -> None:
        lay = self._card(
            "engine", "ENGINE — API KEY, USAGE & LIMITS",
            "Nova FREE hai — koi plan, koi payment nahi. Engine "
            "aapki apni free Gemini key hai, ya key na ho to "
            "local-only.")
        self.engine_status = QLabel("")
        self.engine_status.setWordWrap(True)
        self.engine_status.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Minimum)
        self.engine_status.setFont(mono_font(11))
        self.engine_status.setStyleSheet(f"color: {MUTED};")
        lay.addWidget(self.engine_status)
        self._refresh_engine_status()
        klay = self._card(
            "engine", "Gemini API key",
            "Free key Google AI Studio (aistudio.google.com) se "
            "milti hai. Key encrypted save hoti hai, sirf is PC "
            "par — kabhi plain text, kabhi chat mein nahi.")
        row = QHBoxLayout()
        lab = QLabel("Gemini API key:")
        lab.setFont(display_font(12, 600))
        lab.setStyleSheet(f"color: {WHITE};")
        row.addWidget(lab)
        self.key_edit = QLineEdit()
        self.key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.key_edit.setPlaceholderText(
            "AIza… (stored encrypted, local only)")
        self.key_edit.setFont(display_font(12, 400))
        row.addWidget(self.key_edit, 1)
        save_btn = self._primary_btn("Save key", self._save_key)
        row.addWidget(save_btn)
        klay.addLayout(row)
        self.key_status = QLabel(
            "Key stored: "
            + ("YES (encrypted)" if self.agent.has_key() else "NO")
            + "  ·  Cloud sync: not set up (P2 — needs a Supabase "
              "project)")
        self.key_status.setWordWrap(True)
        self.key_status.setFont(mono_font(11))
        self.key_status.setStyleSheet(f"color: {MUTED};")
        klay.addWidget(self.key_status)
        dlay = self._card(
            "engine", "DATA — STAYS ON THIS PC",
            "Your files and memory stay on this PC unless YOU ask "
            "Nova to send, share or upload something. Awareness "
            "and Camera have separate OFF switches — Awareness "
            "listens for context, Camera is off by default and "
            "Nova does not use it unless you turn it on.")
        _ = dlay

    # -- Email page --------------------------------------------------------------
    def _build_email_page(self, cfg) -> None:
        lay = self._card(
            "email", "EMAIL SERVER — PASSWORD RESET",
            "Reset codes EMAILED only when this server is set up — "
            "from your Gmail, with a Google App Password (turn on "
            "2-Step Verification, then create an App Password for "
            "Nova at myaccount.google.com -> Security -> App "
            "passwords). Without a sender, Nova cannot send a "
            "reset email at all. The app password is stored "
            "encrypted, never in plain text.")
        self._smtp_enabled = QCheckBox("Email reset codes (SMTP)")
        self._smtp_enabled.setChecked(
            bool(cfg.get("smtp", "enabled", default=False)))
        self._smtp_enabled.setFont(display_font(12, 500))
        self._smtp_enabled.setStyleSheet(f"color: {WHITE};")
        lay.addWidget(self._smtp_enabled)
        self._smtp_server = self._field(
            lay, "SMTP SERVER",
            str(cfg.get("smtp", "server", default="") or ""),
            placeholder="smtp.gmail.com")
        self._smtp_port = self._field(
            lay, "PORT", str(cfg.get("smtp", "port", default=587) or 587))
        self._smtp_user = self._field(
            lay, "USERNAME (EMAIL)",
            str(cfg.get("smtp", "username", default="") or ""),
            placeholder="you@example.com")
        self._smtp_pass = self._field(
            lay, "APP PASSWORD", placeholder="App password (stored encrypted)",
            password=True)
        lay.addWidget(self._primary_btn(
            "Save email server", self._save_smtp, "email"))
        self.smtp_status = QLabel("")
        self.smtp_status.setWordWrap(True)
        self.smtp_status.setFont(mono_font(11))
        self.smtp_status.setStyleSheet(f"color: {MUTED};")
        lay.addWidget(self.smtp_status)

    def _refresh_voice_status(self) -> None:
        gender = str(self.agent.config.get("voice", "gender",
                                           default="female") or "female")
        live = str(self.agent.config.get("voice", "live_voice",
                                         default=DEFAULT_LIVE_VOICE)
                   or DEFAULT_LIVE_VOICE)
        self.voice_status.setText(
            "Spoken voice: " + describe_voice(gender)
            + f"  ·  Live voice: {live} ({LIVE_VOICES.get(live, '?')})"
            + "  ·  Speed 1.0x  ·  Piper model: put "
            "ur_PK-fasih-medium.onnx / ur_PK-aegis_female-medium.onnx "
            "in Nova/voices/ or set NOVA_PIPER_MODEL.")

    def _refresh_engine_status(self) -> None:
        has_key = self.agent.has_key()
        live = str(self.agent.config.get("voice", "live_voice",
                                         default=DEFAULT_LIVE_VOICE)
                   or DEFAULT_LIVE_VOICE)
        self.engine_status.setText(
            "Gemini API key: " + ("STORED (encrypted, local only)"
                                  if has_key else "NOT SET — add it in "
                                  "the API step or below (Gemini API key)")
            + "  ·  Nova is FREE — no plans, no payments. "
            "Engine: " + ("Gemini Live (" + live + ") + local "
                          "Piper/Kokoro" if has_key else "local only "
                          "(Piper/Kokoro); cloud voice needs the key")
            + "  ·  Gemini free tier has daily request limits — Nova "
            "never says 'unlimited'. Local Piper/Kokoro have no "
            "limits. In-app guidance: free key from Google AI Studio "
            "(aistudio.google.com) — no video needed, the API step "
            "walks through it.")

    def _save_key(self) -> None:
        key = self.key_edit.text().strip()
        if not key:
            return
        try:
            mechanism = self.agent.save_key(key)
            self.key_status.setText(
                f"Key saved (encrypted, {mechanism}).")
            self.key_edit.clear()
            self._refresh_engine_status()
        except Exception as exc:
            self.key_status.setText(f"Key save failed: {exc}")

    def _save_smtp(self) -> None:
        """Save the SMTP server settings; the app password is stored
        encrypted in keystore/smtp/ (never in config.json)."""
        try:
            port = int((self._smtp_port.text() or "587").strip())
        except ValueError:
            self.smtp_status.setText("Port must be a number.")
            return
        cfg = self.agent.config
        cfg.set("smtp", "enabled", value=self._smtp_enabled.isChecked())
        cfg.set("smtp", "server", value=self._smtp_server.text().strip())
        cfg.set("smtp", "port", value=port)
        cfg.set("smtp", "username", value=self._smtp_user.text().strip())
        pw = self._smtp_pass.text()
        if pw:
            try:
                Keystore(self.agent.paths.keystore_dir / "smtp").save_key(pw)
            except Exception as exc:
                self.smtp_status.setText(f"App password save failed: {exc}")
                return
            self._smtp_pass.clear()
        self.smtp_status.setText(
            "Email server saved. Reset codes will be emailed when it is "
            "enabled and filled in; without a sender, Nova cannot send "
            "a reset email at all.")


# ── first-run login ────────────────────────────────────────────────────────

class LocalAccount(AccountStore):
    """Local-first account (kept for backwards compatibility).

    All rules live in nova.auth.AccountStore now: scrypt hashing,
    sign-up validation (all fields required, Country included,
    password >= 8), exact log-in errors, and the real-email
    reset flow. The live flow uses AuthWindow; this class is only
    here so older code that imported it keeps working.
    """

    def __init__(self, path: str | Path):
        super().__init__(path)


class LoginOverlay(QWidget):
    """First-run flow, per the approved spec: blurred login → API-key box
    → fade into the agent. Emits `done` when the user is through.

    Step 1: create account OR log in (local-first; cloud sync only when
    Supabase exists — the screen says so).
    Step 2: Gemini API-key box (beautiful, border-radius, animated).
    Then the card fades/blurs out and the agent front appears.
    """

    done = pyqtSignal()

    def __init__(self, parent, agent):
        super().__init__(parent)
        self.agent = agent
        self.account = LocalAccount(agent.paths.base / "account.json")
        self.setStyleSheet(
            f"background: rgba(5, 5, 8, 0.88);")
        self.setGeometry(parent.rect())
        self._step = 1
        self._build()

    def _build(self) -> None:
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        card = QFrame()
        card.setFixedWidth(420)
        card.setStyleSheet(
            f"background: {NAVY}; border: 1px solid {LINE}; "
            f"border-radius: 12px; padding: 8px;")
        self._card_layout = QVBoxLayout(card)
        layout.addWidget(card)
        self._card = card
        self._show_step1()

    def _field(self, placeholder: str, password: bool = False) -> QLineEdit:
        edit = QLineEdit()
        edit.setPlaceholderText(placeholder)
        if password:
            edit.setEchoMode(QLineEdit.EchoMode.Password)
        edit.setStyleSheet(
            f"background: {PAPER_WARM}; border: 1px solid {LINE}; "
            f"border-radius: 10px; padding: 10px; color: {INK};")
        return edit

    def _show_step1(self) -> None:
        self._clear_card()
        title = QLabel("Welcome to Nova" if not self.account.exists()
                       else "Welcome back to Nova")
        title.setFont(display_font(20, 700))
        title.setStyleSheet(f"color: {INK};")
        self._card_layout.addWidget(title)
        sub = QLabel(
            "Create your Nova account — First Name, Last Name, Country, "
            "About, Email, Password — stored on this device only. "
            "Cloud sync is not set up yet (P2 — needs a Supabase "
            "project); your account works fully offline."
            if not self.account.exists() else
            "Log in with your local Nova account.")
        sub.setWordWrap(True)
        sub.setStyleSheet(f"color: {MUTED}; font-size: 12px;")
        self._card_layout.addWidget(sub)
        self._first = self._field("First name")
        self._last = self._field("Last name")
        self._country = self._field("Country")
        self._email = self._field("Email")
        self._password = self._field("Password (min 8 characters)", True)
        self._about = self._field("About / description")
        self._lang = QComboBox()
        self._lang.addItems(["auto", "en", "roman_urdu", "sindhi"])
        self._status = QLabel("")
        self._status.setStyleSheet("color: #D64545;")
        for w in (self._first, self._last, self._country, self._email,
                  self._password, self._about, self._lang):
            self._card_layout.addWidget(w)
        if self.account.exists():
            for w in (self._first, self._last, self._country, self._about,
                      self._lang):
                w.hide()
        btn = QPushButton("Continue" if not self.account.exists()
                          else "Log in")
        btn.setStyleSheet(
            f"background: {NAVY_2}; color: {CYAN}; "
            f"border: 1px solid {CYAN}; border-radius: 999px; "
            f"padding: 12px; font-size: 14px;")
        btn.clicked.connect(self._submit_step1)
        self._card_layout.addWidget(btn)
        self._card_layout.addWidget(self._status)

    def _submit_step1(self) -> None:
        email = self._email.text().strip()
        password = self._password.text()
        if not email or "@" not in email or not password:
            self._status.setText("Email aur password dono chahiye.")
            return
        try:
            if self.account.exists():
                error = self.account.login_error(email, password)
                if error is not None:
                    self._status.setText(error)
                    return
                profile = self.account.profile()
                self.agent.config.set("profile", "first_name",
                                      value=profile.get("first_name", ""))
                self.agent.config.set("profile", "last_name",
                                      value=profile.get("last_name", ""))
                self.agent.config.set("profile", "country",
                                      value=profile.get("country", ""))
                self.agent.config.set("profile", "language",
                                      value=profile.get("language", "auto"))
                self.agent.config.set("profile", "timezone",
                                      value=profile.get("timezone", ""))
            else:
                if not self._first.text().strip():
                    self._status.setText("First name chahiye.")
                    return
                import time as _time
                tz = _time.tzname[0] if _time.tzname else ""
                self.account.create(
                    self._first.text(), self._last.text(), email, password,
                    about=self._about.text(),
                    country=self._country.text(),
                    language=self._lang.currentText(), timezone=tz)
                self.agent.config.set("profile", "first_name",
                                      value=self._first.text().strip())
                self.agent.config.set("profile", "last_name",
                                      value=self._last.text().strip())
                self.agent.config.set("profile", "country",
                                      value=self._country.text().strip())
                self.agent.config.set("profile", "language",
                                      value=self._lang.currentText())
                self.agent.config.set("profile", "timezone", value=tz)
            self._show_step2()
        except Exception as exc:
            self._status.setText(str(exc))

    def _show_step2(self) -> None:
        self._step = 2
        self._clear_card()
        title = QLabel("Add your Gemini API key")
        title.setFont(display_font(20, 700))
        title.setStyleSheet(f"color: {INK};")
        self._card_layout.addWidget(title)
        sub = QLabel(
            "Free key from Google AI Studio (aistudio.google.com). "
            "It is stored ENCRYPTED on this device only — never in the "
            "cloud, never in chat. Free tier has daily limits; Nova never "
            "says 'unlimited'. You can skip this and add the key later in "
            "Settings — Nova still does local work (memory, tasks, tools).")
        sub.setWordWrap(True)
        sub.setStyleSheet(f"color: {MUTED}; font-size: 12px;")
        self._card_layout.addWidget(sub)
        self._key = self._field("Paste your Gemini API key (AIza…)")
        self._card_layout.addWidget(self._key)
        self._status = QLabel("")
        self._status.setStyleSheet("color: #D64545;")
        save = QPushButton("Save key & start Nova")
        save.setStyleSheet(
            f"background: {NAVY_2}; color: {CYAN}; "
            f"border: 1px solid {CYAN}; border-radius: 999px; "
            f"padding: 12px; font-size: 14px;")
        save.clicked.connect(self._submit_key)
        self._card_layout.addWidget(save)
        skip = QPushButton("Skip for now — add the key later")
        skip.setStyleSheet(
            f"background: transparent; color: {CYAN};")
        skip.clicked.connect(self._finish)
        self._card_layout.addWidget(skip)
        self._card_layout.addWidget(self._status)

    def _submit_key(self) -> None:
        key = self._key.text().strip()
        if not key:
            self._status.setText("Key paste karein, ya Skip dabayein.")
            return
        try:
            mechanism = self.agent.save_key(key)
            self._status.setStyleSheet(f"color: {CYAN_DEEP};")
            self._status.setText(f"Key saved (encrypted, {mechanism}).")
            QTimer.singleShot(400, self._finish)
        except Exception as exc:
            self._status.setText(f"Key save failed: {exc}")

    def _finish(self) -> None:
        self.agent.config.set("first_run", "setup_done", value=True)
        # Fade the card out, then hide the overlay (the agent front
        # appears underneath). The single-shot is a fallback so the
        # overlay can never get stuck visible if the animation stalls.
        anim = QPropertyAnimation(self, b"windowOpacity", self)
        anim.setDuration(400)
        anim.setStartValue(1.0)
        anim.setEndValue(0.0)
        anim.finished.connect(self._emit_done)
        anim.start()
        self._anim = anim
        QTimer.singleShot(600, self._emit_done)

    def _emit_done(self) -> None:
        if self.isHidden():
            return  # already done (animation + fallback both fire)
        self.hide()
        self.done.emit()

    def _clear_card(self) -> None:
        # Synchronous deletion (see AuthWindow._clear_card): deleteLater
        # only fires inside a running event loop, so old widgets would
        # paint over the new card until then.
        while self._card_layout.count():
            item = self._card_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.setParent(None)
                _sip_delete(widget)


class ApprovalOverlay(OverlayDialog):
    """Safety Guard approval modal (Day 5, 2026-12-16).

    Shown when a sensitive action pauses for approval. Approve /
    Reject buttons call back into the agent ('approve karo' /
    'nahi karo'); closing the modal without a choice leaves the
    action pending — it never runs by default."""

    def __init__(self, parent, action_text: str, category: str,
                 on_decision=None):
        super().__init__(parent, "⏸ APPROVAL CHAHIYE")
        self.setFixedSize(560, 380)
        self._on_decision = on_decision
        what = {
            "send": "message/email bhejna",
            "delete": "delete karna (wapas nahi aata)",
            "pay": "payment/khareedari",
            "install": "install/uninstall karna",
            "system": "system band/restart ya password change",
            "publish": "public post/upload karna",
        }.get(category, category)
        intro = QLabel(
            f"Ye sensitive action hai ({what}).\n"
            "Nova ye aapki ijazat ke baghair nahi karega:")
        intro.setWordWrap(True)
        self.body.addWidget(intro)
        action = QLabel(f"“{action_text}”")
        action.setWordWrap(True)
        action.setStyleSheet(
            f"background: {NAVY_2}; border: 1px solid {CYAN}; "
            f"border-radius: 10px; padding: 12px; color: {PAPER};")
        self.body.addWidget(action)
        hint = QLabel("Esc do dafa = sab stop. Modal band karne se "
                      "action pending rahega, chalega nahi.")
        hint.setWordWrap(True)
        hint.setStyleSheet(f"color: {MUTED};")
        self.body.addWidget(hint)
        row = QHBoxLayout()
        approve = QPushButton("Approve karo")
        approve.setIcon(icon("check", "#2FBF71", 16))
        approve.setStyleSheet(
            f"background: #0E3A2E; color: #2FBF71; "
            f"border: 1px solid #2FBF71; border-radius: 999px; "
            f"padding: 10px 22px; font-weight: 700;")
        approve.clicked.connect(lambda: self._decide(True))
        reject = QPushButton("Nahi karo")
        reject.setIcon(icon("close", "#D64545", 16))
        reject.setStyleSheet(
            f"background: #3A1420; color: #D64545; "
            f"border: 1px solid #D64545; border-radius: 999px; "
            f"padding: 10px 22px; font-weight: 700;")
        reject.clicked.connect(lambda: self._decide(False))
        row.addWidget(approve)
        row.addWidget(reject)
        self.body.addLayout(row)
        self.body.addStretch()

    def _decide(self, approved: bool) -> None:
        self.close()
        if self._on_decision is not None:
            self._on_decision(approved)


class _DemoCanvas(QWidget):
    """Painted virtual demo desktop (Day 6): app icons, the open
    demo window with its elements, and Nova's annotations —
    numbered highlight boxes on every target BEFORE the click,
    plus a cursor marker on the last target."""

    def __init__(self, state: dict, parent=None):
        super().__init__(parent)
        self._state = state or {}
        self.setFixedSize(860, 484)  # 960x540 demo screen, scaled

    def paintEvent(self, _event):  # noqa: N802 - Qt naming
        from ..plugins.computer_control import APPS, SCREEN_H, SCREEN_W
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        sx, sy = self.width() / SCREEN_W, self.height() / SCREEN_H

        def rect(r):
            from PyQt6.QtCore import QRectF
            return QRectF(r[0] * sx, r[1] * sy, r[2] * sx, r[3] * sy)

        # Desktop background + taskbar.
        p.fillRect(self.rect(), QColor("#0B1220"))
        p.fillRect(0, int(500 * sy), self.width(),
                   int(40 * sy), QColor("#111C30"))
        p.setPen(QColor(MUTED))
        p.setFont(mono_font(9))
        p.drawText(12, int(525 * sy),
                   "Nova Demo Desktop — asli computer band hai · "
                   "Esc x2 = stop")
        # App icons.
        open_app = self._state.get("open_app")
        for name, app in APPS.items():
            r = rect(app["rect"])
            p.setPen(QColor(CYAN if name == open_app else LINE))
            p.setBrush(QColor("#12303A" if name == open_app
                              else PANEL_2))
            p.drawRoundedRect(r, 10, 10)
            p.setPen(QColor(PAPER))
            p.setFont(display_font(10, 600))
            short = app["label"].replace(" (demo)", "")
            p.drawText(r.adjusted(2, 0, -2, 0),
                       Qt.AlignmentFlag.AlignCenter,
                       f"{app['icon']}\n{short}")
        # Open demo window + elements.
        if open_app in APPS:
            win = rect((280, 100, 480, 340))
            p.setPen(QColor(CYAN))
            p.setBrush(QColor(PANEL))
            p.drawRoundedRect(win, 12, 12)
            p.setPen(QColor(PAPER))
            p.setFont(display_font(12, 700))
            p.drawText(int(300 * sx), int(128 * sy),
                       APPS[open_app]["label"])
            content = {
                "notepad": self._state.get("notepad_text", ""),
                "calculator": (self._state.get("calc_expr", "")
                               + (f" = {self._state.get('calc_result')}"
                                  if self._state.get("calc_result")
                                  is not None else "")),
                "mail": self._state.get("mail_body", ""),
                "files": ("(delete ho gayi)"
                          if self._state.get("file_deleted")
                          else "purani-report.txt"),
                "browser": self._state.get("browser_url", ""),
            }.get(open_app, "")
            for el_name, el in APPS[open_app]["elements"].items():
                r = rect(el["rect"])
                is_button = el["kind"] == "button"
                p.setPen(QColor(CYAN if is_button else LINE))
                p.setBrush(QColor("#12303A" if is_button
                                  else "#0E1626"))
                p.drawRoundedRect(r, 8, 8)
                p.setPen(QColor(PAPER))
                p.setFont(display_font(10, 600 if is_button else 400))
                label = el["label"]
                if not is_button and content:
                    label = content[:42]
                p.drawText(r.adjusted(8, 0, -8, 0),
                           Qt.AlignmentFlag.AlignVCenter
                           | Qt.AlignmentFlag.AlignLeft, label)
        # Annotations: numbered highlight on each target.
        anns = self._state.get("last_annotations") or []
        for ann in anns:
            r = rect(ann["rect"]).adjusted(-4, -4, 4, 4)
            p.setPen(QColor("#FFB020"))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(r, 10, 10)
            badge_r = 13
            cx, cy = r.left(), r.top()
            p.setBrush(QColor("#FFB020"))
            p.setPen(QColor("#1A1200"))
            p.drawEllipse(int(cx - badge_r), int(cy - badge_r),
                          badge_r * 2, badge_r * 2)
            p.setFont(display_font(11, 700))
            p.drawText(int(cx - badge_r), int(cy - badge_r),
                       badge_r * 2, badge_r * 2,
                       Qt.AlignmentFlag.AlignCenter,
                       str(ann.get("step", "?")))
        # Cursor marker on the last target.
        if anns:
            x, y, w, h = anns[-1]["rect"]
            cx, cy = (x + w / 2) * sx, (y + h / 2) * sy
            p.setPen(QColor("#FFB020"))
            p.setBrush(QColor("#FFB020"))
            p.drawEllipse(int(cx - 5), int(cy - 5), 10, 10)
        p.end()


class DemoDesktopOverlay(OverlayDialog):
    """Computer Control demo overlay (Day 6, 2026-12-17): the
    virtual demo desktop with annotation highlights + the step
    list, so the user sees every target Nova clicked and why.
    The real desktop is never shown or touched here."""

    def __init__(self, parent, state: dict):
        super().__init__(parent, "DEMO DESKTOP — COMPUTER CONTROL")
        self.setFixedSize(920, 720)
        self.body.addWidget(_DemoCanvas(state))
        steps = (state or {}).get("last_steps") or []
        if steps:
            lines = "\n".join(
                f"{'[OK]' if s.get('ok') else '[!]'} Step {s['n']}: "
                f"{s['label']} — {s.get('detail', '')}"
                for s in steps)
        else:
            lines = "Abhi koi demo step nahi chala."
        lab = QLabel(lines)
        lab.setWordWrap(True)
        lab.setStyleSheet(f"color: {PAPER};")
        self.body.addWidget(lab)
        hint = QLabel(
            "Har step pehle annotate (peela highlight + number), "
            "phir click/type, phir verify. Send/Delete par "
            "approval, Esc do dafa = stop. Asli desktop sirf "
            "aapki OK ke baad.")
        hint.setWordWrap(True)
        hint.setStyleSheet(f"color: {MUTED};")
        self.body.addWidget(hint)
        self.body.addStretch()
