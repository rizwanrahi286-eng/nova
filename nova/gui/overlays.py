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
                             QLineEdit, QPushButton, QScrollArea, QTextEdit,
                             QVBoxLayout, QHBoxLayout, QWidget)
from PyQt6.sip import delete as _sip_delete

from ..auth import AccountStore
from ..keystore import Keystore
from ..voice import (DEFAULT_LIVE_VOICE, LIVE_VOICES, describe_voice)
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
    QCheckBox {{ color: {PAPER}; background: transparent; }}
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
    btn = QPushButton("✕")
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

    def __init__(self, parent, title: str):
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


class SettingsOverlay(OverlayDialog):
    """Real settings toggles, wired to Config. Changing one saves it."""

    changed = pyqtSignal()

    def __init__(self, parent, agent):
        super().__init__(parent, "SETTING")
        self.agent = agent
        cfg = agent.config
        self._toggles: list[tuple[QCheckBox, tuple, bool]] = []
        groups = [
            ("VOICE", [
                ("Voice replies", ("voice", "voice_replies")),
                ("Voice enabled", ("voice", "enabled")),
            ]),
            ("LANGUAGE", [
                ("Auto-detect language", None),  # handled by the picker below
            ]),
            ("WAKE WORD", [
                ("Wake word ('Hey Nova')", ("wake_word", "enabled")),
            ]),
            ("AWARENESS & CAMERA", [
                ("Awareness (top bar)", ("awareness", "enabled")),
                ("Camera", ("camera", "enabled")),
            ]),
            ("APPEARANCE", [
                ("Animations", ("appearance", "animations")),
            ]),
            ("PRIVACY", [
                ("Memory on-device", ("privacy", "memory_on_device")),
                ("Save voice recordings", ("privacy", "save_voice_recordings")),
                ("Analytics", ("privacy", "analytics")),
                ("Crash reports", ("privacy", "crash_reports")),
            ]),
            ("NOTIFICATIONS", [
                ("Daily brief", ("notifications", "daily_brief")),
                ("Task reminders", ("notifications", "task_reminders")),
                ("Headline alerts", ("notifications", "headline_alerts")),
            ]),
            ("STARTUP & KEYS", [
                ("Launch on boot", ("startup", "launch_on_boot")),
            ]),
        ]
        for group, items in groups:
            head = QLabel(group)
            head.setFont(display_font(12, 700))
            head.setStyleSheet(f"color: {CYAN};")
            self.body.addWidget(head)
            for label, keys in items:
                if keys is None:
                    row = QHBoxLayout()
                    row.addWidget(QLabel("Language:"))
                    picker = QComboBox()
                    picker.addItems(["auto", "en", "roman_urdu", "sindhi"])
                    current = cfg.get("profile", "language", default="auto")
                    picker.setCurrentText(str(current))
                    picker.currentTextChanged.connect(
                        lambda v: (cfg.set("profile", "language", value=v),
                                   self.changed.emit()))
                    row.addWidget(picker)
                    row.addStretch()
                    self.body.addLayout(row)
                    continue
                box = QCheckBox(label)
                box.setChecked(bool(cfg.get(*keys, default=False)))
                box.setStyleSheet(f"color: {PAPER};")
                box.stateChanged.connect(
                    lambda _s, k=keys, b=box: (
                        cfg.set(*k, value=b.isChecked()),
                        self.changed.emit()))
                self.body.addWidget(box)
        # ── Spoken voice (original voice, reset 2026-12-06) ───────
        # Piper fasih (male) / aegis (female) for Roman Urdu + Kokoro
        # af_heart for English, speed 1.0x. Shows what is actually
        # installed so a missing voice is visible instead of silently
        # text-only. Voice is open to anyone — no verification.
        self.voice_status = QLabel("")
        self.voice_status.setWordWrap(True)
        self.voice_status.setFont(mono_font(11))
        self.voice_status.setStyleSheet(f"color: {MUTED};")
        self.body.addWidget(self.voice_status)
        # Male / female pick (Piper + Live voice). Default FEMALE
        # (2026-12-07) — Nova sounds like Stonic's woman.
        for label, items, key, default in (
                ("Voice gender (Piper):",
                 ["male", "female"], ("voice", "gender"), "female"),
                ("Live voice (Gemini):",
                 sorted(LIVE_VOICES), ("voice", "live_voice"),
                 DEFAULT_LIVE_VOICE)):
            row = QHBoxLayout()
            row.addWidget(QLabel(label))
            pick = QComboBox()
            pick.addItems(items)
            pick.setCurrentText(str(cfg.get(*key, default=default) or default))
            pick.currentTextChanged.connect(
                lambda v, k=key: (cfg.set(*k, value=v),
                                  self._refresh_voice_status(),
                                  self.changed.emit()))
            row.addWidget(pick, 1)
            self.body.addLayout(row)
            if key == ("voice", "gender"):
                self._gender_pick = pick
            else:
                self._live_voice_pick = pick
        lang_note = QLabel(
            "Languages: English, Roman Urdu, Urdu, Sindhi — auto-detected "
            "per message. Spoken: English (Kokoro af_heart), Roman Urdu / "
            "Urdu (Piper aegis female by default / fasih male). Hindi "
            "(Devanagari) voice is not wired into Nova's TTS yet — Kokoro "
            "Hindi voices exist in the video tools only.")
        lang_note.setWordWrap(True)
        lang_note.setStyleSheet(f"color: {MUTED}; font-size: 11px;")
        self.body.addWidget(lang_note)
        # Push-to-talk key + hands-free (Stonic parity).
        ptt_row = QHBoxLayout()
        ptt_row.addWidget(QLabel("Push-to-talk key:"))
        self._ptt_pick = QComboBox()
        self._ptt_pick.addItems(["`", "Ctrl+Space", "Ctrl+`", "Insert"])
        _ptt_key = str(cfg.get("voice", "ptt_key", default="`") or "`")
        if _ptt_key not in ["`", "Ctrl+Space", "Ctrl+`", "Insert"]:
            _ptt_key = "`"  # config default, if an old value is unknown
        self._ptt_pick.setCurrentText(_ptt_key)
        self._ptt_pick.currentTextChanged.connect(
            lambda v: (cfg.set("voice", "ptt_key", value=v),
                       self.changed.emit()))
        ptt_row.addWidget(self._ptt_pick, 1)
        self.body.addLayout(ptt_row)
        ptt_note = QLabel(
            "Push-to-talk: hold the PTT pill on the main front to "
            "talk, release to gate the mic off. The key toggles "
            "push-to-talk (press once to talk, again to release) "
            "while the Nova window is focused — it is not a global "
            "hotkey. Hands-free below keeps the mic session open "
            "for normal conversation instead, and auto-starts voice "
            "on launch when a Gemini key is present. The same "
            "Hands-free toggle is on the main front, above the "
            "input.")
        ptt_note.setWordWrap(True)
        ptt_note.setStyleSheet(f"color: {MUTED}; font-size: 11px;")
        self.body.addWidget(ptt_note)
        self._hands_free = QCheckBox(
            "Hands-free — always listening (default: voice "
            "auto-starts and Nova greets you on launch)")
        self._hands_free.setChecked(
            bool(cfg.get("voice", "hands_free", default=True)))
        self._hands_free.setStyleSheet(f"color: {PAPER};")
        self._hands_free.stateChanged.connect(
            lambda _s: (cfg.set("voice", "hands_free",
                                value=self._hands_free.isChecked()),
                        self.changed.emit()))
        self.body.addWidget(self._hands_free)
        # Wake phrase (stored; always-on wake detection is NOT built
        # — see the honest gap in VERIFICATION.md).
        wake_row = QHBoxLayout()
        wake_row.addWidget(QLabel("Wake phrase:"))
        self._wake_phrase = QLineEdit(
            str(cfg.get("wake_word", "phrase", default="hey nova")
                or "hey nova"))
        self._wake_phrase.setPlaceholderText("hey nova")
        self._wake_phrase.editingFinished.connect(
            lambda: cfg.set("wake_word", "phrase",
                            value=self._wake_phrase.text().strip()
                            or "hey nova"))
        wake_row.addWidget(self._wake_phrase, 1)
        self.body.addLayout(wake_row)
        self._refresh_voice_status()
        # ── Engine: API key + usage / limits (Stonic parity) ───────
        # Nova is FREE — no plans, no payments. The engine is the
        # user's own free Gemini key, or local-only when no key.
        engine_head = QLabel("ENGINE — API KEY, USAGE & LIMITS")
        engine_head.setFont(display_font(12, 700))
        engine_head.setStyleSheet(f"color: {CYAN};")
        self.body.addWidget(engine_head)
        self.engine_status = QLabel("")
        self.engine_status.setWordWrap(True)
        self.engine_status.setFont(mono_font(11))
        self.engine_status.setStyleSheet(f"color: {MUTED};")
        self.body.addWidget(self.engine_status)
        self._refresh_engine_status()
        # ── Data rule (Stonic parity) ──────────────────────────────
        data_head = QLabel("DATA — STAYS ON THIS PC")
        data_head.setFont(display_font(12, 700))
        data_head.setStyleSheet(f"color: {CYAN};")
        self.body.addWidget(data_head)
        data_note = QLabel(
            "Your files and memory stay on this PC unless YOU ask Nova "
            "to send, share or upload something. Awareness and Camera "
            "have separate OFF switches above — Awareness listens for "
            "context, Camera is off by default and Nova does not use "
            "it unless you turn it on.")
        data_note.setWordWrap(True)
        data_note.setStyleSheet(f"color: {MUTED}; font-size: 11px;")
        self.body.addWidget(data_note)
        # ── Email server (password reset) ──────────────────────────
        smtp_head = QLabel("EMAIL SERVER — PASSWORD RESET")
        smtp_head.setFont(display_font(12, 700))
        smtp_head.setStyleSheet(f"color: {CYAN};")
        self.body.addWidget(smtp_head)
        smtp_note = QLabel(
            "Reset codes are EMAILED only when this server is set up — "
            "from your Gmail, with a Google App Password (turn on "
            "2-Step Verification, then create an App Password for Nova "
            "at myaccount.google.com -> Security -> App passwords). "
            "Without a sender, Nova cannot send a reset email at all. "
            "The app password is stored encrypted, never in plain text.")
        smtp_note.setWordWrap(True)
        smtp_note.setStyleSheet(f"color: {MUTED}; font-size: 11px;")
        self.body.addWidget(smtp_note)
        self._smtp_enabled = QCheckBox("Email reset codes (SMTP)")
        self._smtp_enabled.setChecked(
            bool(cfg.get("smtp", "enabled", default=False)))
        self._smtp_enabled.setStyleSheet(f"color: {PAPER};")
        self.body.addWidget(self._smtp_enabled)
        self._smtp_server = QLineEdit(
            str(cfg.get("smtp", "server", default="") or ""))
        self._smtp_server.setPlaceholderText("smtp.gmail.com")
        self._smtp_port = QLineEdit(
            str(cfg.get("smtp", "port", default=587) or 587))
        self._smtp_user = QLineEdit(
            str(cfg.get("smtp", "username", default="") or ""))
        self._smtp_user.setPlaceholderText("you@example.com")
        self._smtp_pass = QLineEdit()
        self._smtp_pass.setEchoMode(QLineEdit.EchoMode.Password)
        self._smtp_pass.setPlaceholderText(
            "App password (stored encrypted)")
        for label, widget in (("SMTP server:", self._smtp_server),
                              ("Port:", self._smtp_port),
                              ("Username (email):", self._smtp_user),
                              ("App password:", self._smtp_pass)):
            row = QHBoxLayout()
            row.addWidget(QLabel(label))
            row.addWidget(widget)
            self.body.addLayout(row)
        smtp_btn = QPushButton("Save email server")
        smtp_btn.clicked.connect(self._save_smtp)
        self.body.addWidget(smtp_btn)
        self.smtp_status = QLabel("")
        self.smtp_status.setFont(mono_font(11))
        self.smtp_status.setStyleSheet(f"color: {MUTED};")
        self.body.addWidget(self.smtp_status)
        key_row = QHBoxLayout()
        key_row.addWidget(QLabel("Gemini API key:"))
        self.key_edit = QLineEdit()
        self.key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.key_edit.setPlaceholderText(
            "AIza… (stored encrypted, local only)")
        key_row.addWidget(self.key_edit)
        save_btn = QPushButton("Save key")
        save_btn.clicked.connect(self._save_key)
        key_row.addWidget(save_btn)
        self.body.addLayout(key_row)
        self.key_status = QLabel(
            "Key stored: " + ("YES (encrypted)" if agent.has_key() else "NO")
            + "  ·  Cloud sync: not set up (P2 — needs a Supabase project)")
        self.key_status.setFont(mono_font(11))
        self.key_status.setStyleSheet(f"color: {MUTED};")
        self.body.addWidget(self.key_status)
        self.body.addStretch()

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
        approve = QPushButton("✅ Approve karo")
        approve.setStyleSheet(
            f"background: #0E3A2E; color: #2FBF71; "
            f"border: 1px solid #2FBF71; border-radius: 999px; "
            f"padding: 10px 22px; font-weight: 700;")
        approve.clicked.connect(lambda: self._decide(True))
        reject = QPushButton("🚫 Nahi karo")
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
        super().__init__(parent, "🖥️ DEMO DESKTOP — COMPUTER CONTROL")
        self.setFixedSize(920, 720)
        self.body.addWidget(_DemoCanvas(state))
        steps = (state or {}).get("last_steps") or []
        if steps:
            lines = "\n".join(
                f"{'✅' if s.get('ok') else '⚠️'} Step {s['n']}: "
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
