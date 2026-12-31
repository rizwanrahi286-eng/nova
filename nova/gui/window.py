"""Nova — main window (PyQt6), STONIC FRONT (2026-12-06, v4 2026-12-07,
v6 responsive 2026-12-07, v7 mockup port 2026-12-07).

Rebuilt to match the Stonic screenshot (image-9540464d.png) exactly
in layout — Muhammad's order: "is tarah ka ho complete". Front v7
(2026-12-07): the dashboard is ported pixel-for-pixel from the
approved front-v7 mockup (front-v7-preview/index.html) — mockup
proportions (left 360 / right 592 / rail 208 at 1920), the exact
mockup hub suggestions + fallback picks, angled rail pills with
coloured connector wires, the Awareness pill toggle, the gradient
avatar, a date-only left column, and an IDLE right panel with
SYSTEM READY + intro + a slim always-visible voice row (Start
voice / Hands-free / Interrupt) + input, so real voice can be
started from the front; the centre Terminate / PTT row appears
while connecting / a voice session is live (Step 1).

Rebuilt to match the Stonic screenshot (image-9540464d.png) exactly
in layout — Muhammad's order: "is tarah ka ho complete". Front v4
(2026-12-07, approved "oky done"): the centre figure is now the
APPROVED generated character image (assets/character.png) instead
of code-drawn ribbons — smoky bust, face right-of-centre half-hidden
in smoke, ribbons left, black background transparent, shimmer only
(glow pulse + 1.00-1.02 breathing scale + opacity breath; speaking
driven by the REAL audio level).

  Top bar: N logo only (no "NOVA" text) + version, Feedback /
           Support / Explore; right:
           Floating / Awareness toggle ON / profile avatar / window
           controls. (No billing — Nova has none.)
  Left panel — YOUR WORLD: dotted rotating globe (cyan dots on
           dark, drawn in code), current date, "Three things for
           you today" + 3 news cards (bold title + summary + arrow)
           from the daily web research, REFRESH.
  Centre top: "new / classic" toggle + gear (Settings).
  Centre middle: left rail of 4 pills — MEMORY (cyan), SKILLS
           (green), CHARACTER (red), SETTING (grey) — each joined
           to the centre panel by a coloured angled line; centre
           panel holds the APPROVED generated character image
           (assets/character.png — smoky bust, face right-of-centre
           half-hidden in smoke, ribbons left, black background
           transparent, NO box edge; shimmer only: glow pulse +
           1.00-1.02 breathing scale + opacity breath, no mouth),
           animated by the REAL audio level, with a status pill
           "Opening the voice channel..." + X.
           Below the panel only a slim row while voice is live:
           small Terminate text button + small PTT pill (true
           press-and-hold mic gate) + key hint (no big bar).
           REPORT is NOT on the rail any more — it lives in NOTES
           only (v5: the REPORT pill left the Visual Hub header
           too — the mockup's hub header is just Visual Hub /
           Gesture).
  Centre bottom — VISUAL HUB · Ready: "Visual Hub / Gesture" tabs,
           isometric wireframe graphic (drawn in code), "What do
           you want to see?" + 4 numbered Nova suggestions.
  Right panel — VOICE / NOTES tabs: robot icon, "SYSTEM READY",
           Roman Urdu "Aapka personal AI assistant. Bataye main
           kaise madad kar sakta hoon?", live conversation board
           (Nova left, user right, voice↔chat sync tags), input
           "Type to Nova Voice..." + attach + send.

Colours: near-black #050508, cyan #22D3EE, white headings, grey
secondary text. Font: Inter everywhere + JetBrains Mono for
code/technical. Sora / Space Grotesk appear nowhere.

Auth gate: this dashboard is created ONLY after the auth window
(nova.gui.auth_window.AuthWindow) finishes sign-up -> log-in ->
API key. Constructing it without authenticated=True raises.
The dashboard is never visible while auth runs.

Threading rule (from the v1 AGENTS.md, kept): exactly one QApplication;
tools and the voice session run on worker threads, never the Qt thread.
The agent calls back into the GUI through Qt signals only — the agent
never touches a widget.
"""

from __future__ import annotations

import array
import html as _html
import math
import re
import threading
import time
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

from PyQt6.QtCore import (QEvent, QEventLoop, QObject, QSize, Qt,
                          QTimer, pyqtSignal)
from PyQt6.QtGui import (QFont, QFontMetrics, QIcon, QKeySequence,
                         QPixmap, QShortcut)
from PyQt6.QtWidgets import (QApplication, QComboBox, QFileDialog, QFrame,
                             QHBoxLayout, QLabel, QLineEdit, QMainWindow,
                             QMenu, QMessageBox, QProgressDialog,
                             QPushButton, QScrollArea,
                             QSizePolicy, QStackedWidget,
                             QSystemTrayIcon, QVBoxLayout, QWidget)

from ..agent import Agent
from ..auth import AccountStore
from ..voice import SpeakerSink, build_tts_engine, tts_blocker
try:
    # Step 1 real voice conversation core (built against this exact
    # contract). Imported lazily-tolerantly so the GUI still boots —
    # text chat fully working — if the core module is absent.
    from ..voice_conversation import VoiceConversation
except Exception:  # pragma: no cover - core not present yet
    VoiceConversation = None  # type: ignore[assignment]
from .auth_window import AuthWindow
from .call_window import CallDialog
from .nova_sky import NovaSkyOverlay
from .icons import icon
from .overlays import (ApprovalOverlay, CharacterOverlay,
                       DemoDesktopOverlay,
                       MemoryOverlay, ProfileOverlay, ReportOverlay,
                       SettingsOverlay, SkillsOverlay)
from .theme import (BG, CYAN_DEEP, GREY_DIM, GREY_TEXT, HEADER_HEIGHT,
                    LOGO_SIZE, PANEL, PANEL_2,
                    PANEL_BORDER, STONIC_CYAN, WHITE, display_font,
                    load_fonts, mono_font)
from .wave_flow import WaveFlowBackground
from .widgets import (ChamferPanel, ConnectorStrip, DottedGlobeWidget,
                      EtherealFigure, HubSuggestionButton, IsometricHubWidget,
                      RailButton, RobotIconWidget, ToggleSwitch,
                      HomeDashboardWidget, TeamCardsWidget,
                      TraceNodesWidget)

# Visual Hub suggestions — the EXACT four from the approved
# front-v7 mockup (v7): Nova draws / shows these, word for word.
HUB_SUGGESTIONS = [
    "Draw a SpaceX Starship blueprint",
    "Show how a black hole bends light",
    "Look inside a fusion reactor",
    "Plan a crewed mission to Mars",
]

RAIL_COLORS = {"MEMORY": STONIC_CYAN, "SKILLS": "#2FBF71",
               "CHARACTER": "#D64545", "SETTING": "#8A94A6"}
# Rail icons are professional painted line icons (nova/gui/icons.py);
# RAIL_GLYPHS kept as the icon-name map for the fit code/tests.
RAIL_GLYPHS = {"MEMORY": "memory", "SKILLS": "skills",
               "CHARACTER": "character", "SETTING": "settings"}

# Graceful fallback picks ("Your World"): shown when the web research
# fetch fails (no network, Bing blocked, …) AND shown immediately at
# boot, before the live fetch returns — the three cards are always
# visible, even in the loading state. These are the SAME three real
# article-style picks as the approved front-v4 mockup (v5): real
# topics with real summaries. A "Nova — your AI assistant" self-promo
# card is NEVER a pick — _usable_pick() rejects it from live results
# too, and _show_picks() pads any short live list with these.
FALLBACK_PICKS = [
    {"title": "Pakistan IT exports",
     "summary": "Pakistan ki services exports 22.6% barh kar $2.72 "
                "billion ho gayi (Jul–Sep 2026), IT aur computer "
                "exports ki wajah se. Software bechne ke liye market "
                "acha ho raha hai."},
    {"title": "AI software margins",
     "summary": "KeyBanc ki AI x Software report: AI se bechne wali "
                "companies tez barhti hain, lekin profit kam hai aur "
                "token costs zyada. Pricing aur margin pe nazar "
                "rakhein."},
    {"title": "Godzilla Minus Zero",
     "summary": "Godzilla Minus Zero North America mein 6 November "
                "ko release hui, Godzilla Minus One ka sequel. "
                "Cinematic mood ke liye dekhne layak film."},
]


class _PickCard(QFrame):
    """Clickable news card (emits `clicked` on mouse press)."""

    clicked = pyqtSignal()

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt naming
        self.clicked.emit()
        super().mousePressEvent(event)


class MainWindow(QMainWindow):
    # Signals: the agent (any thread) emits through these; slots run on
    # the Qt thread.
    _chat_sig = pyqtSignal(str, str, str)   # who, text, tag
    _state_sig = pyqtSignal(str)
    _log_sig = pyqtSignal(str)
    _headline_sig = pyqtSignal(list)
    _level_sig = pyqtSignal(float)   # real audio level -> figure
    # VoiceConversation worker callbacks -> Qt thread (signals only;
    # the controller/mic threads never touch a widget).
    _voice_state_sig = pyqtSignal(str)
    _voice_error_sig = pyqtSignal(str)
    _voice_transcript_sig = pyqtSignal(str, str, bool)  # text, who, final
    _voice_level_sig = pyqtSignal(float, str)           # level, mic|model
    _voice_text_sig = pyqtSignal(str)
    _voice_started_sig = pyqtSignal(int)                # generation
    _approval_sig = pyqtSignal(str, str)  # Safety Guard modal
    _sky_sig = pyqtSignal(str, str)  # Nova Sky state/bubble updates
    _demo_sig = pyqtSignal(dict)  # Computer Control overlay
    _trace_sig = pyqtSignal(dict)  # Trace View nodes board
    _team_sig = pyqtSignal(dict)  # 7-Agent Team cards board
    _home_sig = pyqtSignal(dict)  # Home Dashboard board
    _wave_sig = pyqtSignal(bool)  # Wave Flow motion on/off
    _voice_start_failed_sig = pyqtSignal(int, str)      # generation, error

    def __init__(self, agent: Agent | None = None,
                 authenticated: bool = False):
        if not authenticated:
            raise RuntimeError(
                "Nova dashboard needs log-in + API key first — "
                "it is only created after the auth window finishes.")
        super().__init__()
        self.agent = agent or Agent()
        self.setWindowTitle("Nova — Weblitex")
        # Scoped to the window itself: the old unqualified rule
        # (`background/color` with no selector) cascaded onto every
        # child widget and painted boxes behind labels and buttons.
        self.setStyleSheet(f"QMainWindow {{ background: {BG}; }}")
        self.setMinimumSize(900, 680)
        # Cap to the screen's available geometry (never bigger than
        # the screen offers). v5: the old floor was max(800, ...) —
        # on Muhammad's laptop (Windows 150% DPI scaling) the
        # available height is only ~720 logical px, so the window
        # was forced to 800 logical = 1200 physical px, TALLER than
        # the screen: the bottom of the window (Visual Hub lines 03
        # half, 04 gone) fell off the screen. The floor is now the
        # window minimum (680), never above what the screen offers.
        _screen = QApplication.primaryScreen()
        if _screen is not None:
            avail = _screen.availableGeometry()
            w = max(1280, min(1600, avail.width()))
            h = max(680, min(900, avail.height()))
            self.resize(w, h)
        else:
            self.resize(1600, 900)
        # Real voice conversation controller (VoiceConversation) or
        # None. _live/_mic kept as aliases for older code/tests.
        self._voice = None
        self._live = None
        self._mic = None
        self._voice_starting = False
        self._voice_gen = 0
        self._voice_state = "idle"
        self._state = "idle"
        self._ptt_held = False
        self._ptt_key_on = False
        self._pending_ptt_pressed = False
        self._pending_voice_texts: list[str] = []
        self._live_bubbles: dict[str, tuple] = {}
        self._last_voice_error = ""
        self._last_voice_error_at = 0.0
        self._last_voice_text = ""
        self._pending_typed_echo = ""
        self._last_mic_level = 0.0
        self._last_model_level = 0.0
        self._font_scale = 1.0
        self._narrow_right = False
        self._right_tab_px = 12
        self._settle_queued = False
        self._settle_passes = 0
        self._pick_title_labels: list = []
        self._pick_summary_labels: list = []
        self._mic_thread: threading.Thread | None = None
        self._mic_stop = threading.Event()
        self._voice_thread: threading.Thread | None = None
        # Step 1.1 (2026-12-08 order): voice auto-starts when the
        # dashboard opens, Nova greets by full name first, then
        # always listening (hands-free). No button needed; buttons
        # remain only as controls (stop/interrupt/PTT).
        self._auto_voice_timer: QTimer | None = None
        self._auto_voice_cancelled = False
        # Voice Guard (2026-12-21): auto-on, NEVER auto-stop.
        # Only user (button / 'Stop Nova') stops; unexpected
        # session drop reconnects automatically, fast.
        from ..voice_guard import VoiceGuard
        self._voice_guard = VoiceGuard()
        self._reconnect_timer = QTimer(self)
        self._reconnect_timer.setSingleShot(True)
        self._reconnect_timer.timeout.connect(self._auto_start_voice)
        self._greeting_pending = False
        self._greeting_done = False
        # Voice — the ORIGINAL voice, restored (reset 2026-12-06):
        # Piper fasih (male) / aegis (female) for Roman Urdu, Kokoro
        # af_heart for English, speed 1.0x, choice "auto". The engine
        # is built from the stored settings (gender etc.) so the
        # Settings pick actually changes the voice; the Piper-model
        # bug fix lives in build_tts_engine (a real model file when
        # one is installed, never a silent text-only engine).
        self._tts = build_tts_engine(self.agent.config)
        self._ptt_shortcut = None
        # Front Activation (Day 18): tray presence + wake-to-front.
        self._tray = None
        self._quitting = False
        self._last_front_at = 0.0
        self._tray_hint_shown = False
        self._build()
        self._setup_tray()
        self._register_ptt_shortcut()
        # Safety Guard (Day 5): Esc twice = instant stop;
        # mouse takeover pauses an armed control session;
        # sensitive actions open the approval modal.
        self._last_esc_at = 0.0
        self._last_takeover_check = 0.0
        self._esc_shortcut = QShortcut(QKeySequence('Escape'), self)
        self._esc_shortcut.activated.connect(self._on_escape)
        self._approval_sig.connect(self._show_approval_modal)
        self.agent.on_approval_needed = (
            lambda text, cat: self._approval_sig.emit(text, cat))
        self._demo_sig.connect(self._show_demo_desktop)
        self.agent.on_demo_desktop = (
            lambda state: self._demo_sig.emit(state))
        self._wave_sig.connect(
            lambda on: self.wave_bg.set_motion(on))
        self.agent.on_wave_flow_changed = (
            lambda on: self._wave_sig.emit(on))
        # Awareness watch timer (title-only, local; OFF stops it).
        _aw_secs = int(self.agent.config.get(
            "awareness", "check_seconds", default=30) or 30)
        self._awareness_timer = QTimer(self)
        self._awareness_timer.setInterval(max(5, _aw_secs) * 1000)
        self._awareness_timer.timeout.connect(self._awareness_tick)
        if self.agent.awareness.enabled:
            self._awareness_timer.start()
        _app = QApplication.instance()
        if _app is not None:
            _app.installEventFilter(self)
        self._wire_agent()
        self._chat_sig.connect(self._add_chat_bubble)
        self._trace_sig.connect(self._add_trace_board)
        self._team_sig.connect(self._add_team_board)
        self._home_sig.connect(self._add_home_board)
        self.agent.on_home = (
            lambda data: self._home_sig.emit(data))
        self._sky_sig.connect(self._on_sky_update)
        self._sky = None
        self._state_sig.connect(self._set_state)
        self._log_sig.connect(self._log_line)
        self._headline_sig.connect(self._show_picks)
        self._level_sig.connect(self.figure.set_audio_level)
        self._voice_state_sig.connect(self._on_voice_state)
        self._voice_error_sig.connect(self._on_voice_error)
        self._voice_transcript_sig.connect(self._on_voice_transcript)
        self._voice_level_sig.connect(self._on_voice_level)
        self._voice_text_sig.connect(self._on_voice_text)
        self._voice_started_sig.connect(self._on_voice_started)
        self._voice_start_failed_sig.connect(self._on_voice_start_failed)
        self._level_queue: list[float] = []
        self._level_timer = QTimer(self)
        self._level_timer.timeout.connect(self._pump_level)
        self._level_timer.start(100)
        self._refresh_headlines()
        # The three pick cards are populated on first show (see
        # showEvent): _show_picks() before the window is shown
        # settles the left column's height-for-width chain at a
        # wrong width, and every later _show_picks() then renders
        # squeezed cards. The live Bing fetch (short timeout,
        # background thread) replaces the fallback picks when it
        # is ready.
        # Step 1.1 auto voice: as soon as the dashboard opens
        # after log-in (key already entered in the auth flow),
        # voice starts by itself in hands-free mode and Nova
        # speaks first — a warm greeting by full name — then
        # stays always listening. If the key is missing the
        # greeting simply waits (dashboard is only created after
        # the key step); if voice cannot start, a plain Roman
        # Urdu error shows and text chat keeps working.
        auto_voice = (
            bool(self.agent.config.get("voice", "enabled",
                                       default=True))
            and bool(self.agent.config.get("voice", "auto_start",
                                           default=True))
            and self.agent.has_key())
        if auto_voice:
            self._greeting_pending = True
            # Always listening by default — even if an old config
            # saved hands_free=False. The toggle stays as a
            # control for this session.
            self.agent.config.set("voice", "hands_free", value=True)
            btn = getattr(self, "hands_free_btn", None)
            if btn is not None and not btn.isChecked():
                btn.blockSignals(True)
                btn.setChecked(True)
                btn.blockSignals(False)
            # The spoken name greeting replaces the old first-run
            # TTS greeting — never two greetings.
            if self.agent.first_run_pending():
                from ..plugins import first_run_greeting as _frg
                _frg.mark_first_run_done(self.agent.session_memory())
            self._auto_voice_timer = QTimer(self)
            self._auto_voice_timer.setSingleShot(True)
            self._auto_voice_timer.timeout.connect(
                self._auto_start_voice)
            self._auto_voice_timer.start(700)
        elif self.agent.first_run_pending():
            self.agent.run_first_run()
        # Proactive Gate (Day 23, 2026-12-31): login rundown
        # din mein aik dafa khud chat mein — policy quiet ho
        # aur urgent na ho to kuch nahi aata.
        self._login_rundown_timer = QTimer(self)
        self._login_rundown_timer.setSingleShot(True)
        self._login_rundown_timer.timeout.connect(
            self._show_login_rundown)
        self._login_rundown_timer.start(1400)

    def _show_login_rundown(self) -> None:
        try:
            from ..plugins import proactive_gate as _pg
            text = _pg.login_check(self.agent.session_memory())
        except Exception:
            text = ""
        if text:
            self._add_chat_bubble("nova", text, "proactive gate")

    def showEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().showEvent(event)
        # First paint: the three pick cards are visible immediately
        # (fallback picks), even while the live Bing fetch is still
        # running — never an empty "Three things" column, never a
        # self-promo card. Only if the fetch has not already filled
        # them (it can beat the first paint on a fast connection).
        if not self.pick_cards:
            self._show_picks(list(FALLBACK_PICKS))

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().resizeEvent(event)
        wave = getattr(self, "wave_bg", None)
        central = self.centralWidget()
        if wave is not None and central is not None:
            wave.setGeometry(central.rect())
            wave.lower()
        self._apply_responsive()
        self._settle_passes = 0
        self._queue_settle()

    def _apply_responsive(self) -> None:
        """Responsive v7 — screen-size driven (Stonic design unchanged,
        only sizes adjust; the 2026-12-07 standing rule: the front
        must fit EVERY screen and DPI scaling, not just 1920x1080).

        Widths are PROPORTIONAL to the window at the MOCKUP's
        proportions (front v7, 1920 reference: left 360, right 592,
        rail 208, connector gap 196), clamped so small screens stay
        usable and big screens don't grow without bound. Fonts scale
        gently with the window (kf, floored at 0.80 so text never
        gets unreadably small). The figure height comes from a HEIGHT
        BUDGET: header + toggle + hub minimum are measured first,
        and the figure takes what is left (clamped 120..46% of the
        window height) — so at 1366x768 and at 150% DPI scaling
        (1280x720 logical) the centre column fits WITHOUT its
        scrollbar, and hub lines 01-04 are always fully inside the
        window. If the budget ever goes negative (very large system
        fonts), the figure clamps at 120 and the centre scroll area
        is the graceful fallback — nothing clips."""
        if not hasattr(self, "left_panel"):
            return
        w, h = self.width(), self.height()
        k = min(w / 1920.0, h / 1080.0)
        kf = min(max(k, 0.80), 1.08)
        self._font_scale = kf
        left_w = int(max(220, min(360, round(w * 360 / 1920))))
        right_w = int(max(260, min(592, round(w * 592 / 1920))))
        rail_w = int(max(112, min(208, round(w * 208 / 1920))))
        strip_w = int(max(40, min(196, round(w * 196 / 1920))))
        wide = w >= 1280
        strip_visible = w >= 1000
        self.left_panel.setFixedWidth(left_w)
        self.right_panel.setFixedWidth(right_w)
        self.rail_frame.setFixedWidth(rail_w)
        compact = rail_w <= 120
        self._fit_rail_buttons(rail_w, compact)
        # Rail buttons shrink with the window: 4 x 62px + gaps is
        # 314px of mid-row minimum, which alone overflowed a 720px-
        # high window at 150% DPI scaling. They shrink FASTER than
        # the fonts (kf**1.5, floored at 40px) so the rail never
        # becomes the binding constraint on the centre column.
        for btn in self.rail_buttons.values():
            btn.setFixedHeight(max(40, round(62 * kf ** 1.5)))
        self._rail_lay.setSpacing(max(10, round(22 * kf ** 1.5)))
        self._rail_lay.setContentsMargins(0, max(10, round(16 * kf)),
                                           0, max(10, round(16 * kf)))
        self.connector.setFixedWidth(strip_w)
        # Hub graphic scales too (its 220x180 minimum was a second
        # floor under the hub at small sizes).
        self.hub_graphic.setMinimumSize(int(300 * kf), int(260 * kf))
        # Globe: fill the left panel, never wider than it (a globe
        # wider than the panel viewport was clipped at the edge).
        # Mockup globe is 304px in the 360px panel; 280px here —
        # the panel's content (3 tall pick cards at Qt point sizes)
        # needs the 24px so the tap line stays above the fold with
        # no scrollbar at 1920x1080.
        self.globe.set_size(int(max(150, min(280, left_w - 40))))
        # Fonts that must shrink with the window (size-critical text).
        self._scale_font(self._hub_question, 17, 700)
        self._scale_font(self._hub_sub, 13, 400)
        self._scale_font(self.status_line, 12, 500)
        self._scale_font(self.state_chip, 15, 700)
        self._scale_font(self._intro_label, 14, 400)
        for lbl in getattr(self, "_pick_title_labels", []):
            self._scale_font(lbl, 14, 600)
        for lbl in getattr(self, "_pick_summary_labels", []):
            self._scale_font(lbl, 12, 400)
        # Hub suggestion buttons: font + minimum height from the
        # (scaled) font metrics, tighter padding when small.
        for btn in self.hub_suggestions:
            btn.setFont(display_font(max(10, round(14 * kf)), 500))
            btn.setMinimumHeight(btn.fontMetrics().height()
                                 + (14 if kf >= 1.0 else 10))
            # Suggestions stay visible at EVERY width (2026-12-23
            # gesture/hub responsive fix) — narrow windows stack
            # the hub and the centre column scrolls instead of
            # hiding content.
            btn.setVisible(True)
        self.connector.setVisible(strip_visible)
        self._fit_left_heading(left_w)
        # Visual Hub / Gesture tabs + state: ALWAYS visible and
        # tappable, compact at narrow widths (they used to vanish
        # below 1280px, so Gesture was unreachable on small
        # screens / 150% DPI).
        self._hub_compact = not wide
        self.hub_tabs.setVisible(True)
        self.hub_state.setVisible(w >= 1000)
        self._hub_question.setWordWrap(not wide)
        self._hub_sub.setWordWrap(not wide)
        if hasattr(self, "_gesture_title"):
            self._scale_font(self._gesture_title, 17, 700)
        self._set_hub_tab(getattr(self, "_hub_tab", "visual"))
        self._set_hub_stacked(not wide)
        # Right-panel header: VOICE/NOTES + icon buttons must fit
        # the panel. No fullscreen button any more (2026-12-23);
        # call / new-chat / history stay at every width, compact
        # when the panel is narrow.
        narrow_right = right_w < 300
        self._narrow_right = narrow_right
        self._right_tab_px = 10 if narrow_right else 12
        icon_pad = "4px 4px" if narrow_right else "4px 8px"
        for btn in (self.call_entry, self._right_new_chat,
                    self._right_history):
            btn.setStyleSheet(
                f"color: {GREY_TEXT}; background: transparent; "
                f"border: none; padding: {icon_pad};")
        _isz = 15 if narrow_right else 17
        self.call_entry.setIcon(icon("call", GREY_TEXT, _isz))
        self.call_entry.setIconSize(QSize(_isz, _isz))
        self._right_new_chat.setIcon(icon("plus", GREY_TEXT, _isz))
        self._right_new_chat.setIconSize(QSize(_isz, _isz))
        self._right_history.setIcon(icon("history", GREY_TEXT, _isz))
        self._right_history.setIconSize(QSize(_isz, _isz))
        # The 14px gap between VOICE and NOTES shrinks as well.
        gap = self._right_head.itemAt(1)
        if gap is not None and gap.spacerItem() is not None:
            gap.spacerItem().changeSize(
                8 if narrow_right else 14, 0, QSizePolicy.Policy.Fixed,
                QSizePolicy.Policy.Minimum)
        self._right_head.setSpacing(
            4 if (narrow_right or not wide) else 6)
        # Re-apply the tab styles/fonts at the new sizes.
        self._set_right_tab(
            "voice" if self.right_stack.currentIndex() == 0 else "notes")
        self._fit_mic_row(right_w)
        self._ptt_hint.setText(
            "hold to talk · or press the PTT key to toggle" if wide
            else "hold to talk")
        # Hub minimum comes from its CONTENT (font metrics included),
        # measured after the scaled fonts above are applied.
        self._apply_figure_budget()

    def _fit_mic_row(self, right_w: int) -> None:
        """Mic row (Start voice / Hands-free / Interrupt / Nova
        Sky) must fit the right panel at 1366px — it used to
        overflow both edges and clip the button text."""
        if not hasattr(self, "mic_btn"):
            return
        compact = right_w < 500
        pad = "3px 7px" if compact else "3px 10px"
        font = mono_font(9 if compact else 10)
        for btn, color in ((self.mic_btn, STONIC_CYAN),
                           (self.hands_free_btn, None),
                           (self.interrupt_btn, GREY_TEXT)):
            btn.setFont(font)
            if btn is self.hands_free_btn:
                btn.setStyleSheet(
                    f"QPushButton {{ color: {GREY_TEXT}; background: "
                    f"transparent; border: 1px solid {PANEL_BORDER}; "
                    f"border-radius: 999px; padding: {pad}; }} "
                    f"QPushButton:checked {{ color: {STONIC_CYAN}; "
                    f"border: 1px solid {STONIC_CYAN}; }}")
            else:
                btn.setStyleSheet(
                    f"color: {color}; background: transparent; "
                    f"border: 1px solid {PANEL_BORDER}; "
                    f"border-radius: 999px; padding: {pad};")
        self.mic_btn.setIconSize(QSize(12 if compact else 14,
                                       12 if compact else 14))
        self.nova_sky_btn.setFont(font)
        self.nova_sky_btn.setStyleSheet(
            f"color: #050508; background: {STONIC_CYAN}; "
            f"border: 1px solid {STONIC_CYAN}; "
            f"border-radius: 999px; "
            f"padding: {'3px 8px' if compact else '3px 12px'}; "
            f"font-weight: 700;")
        self.nova_sky_btn.setIconSize(QSize(14 if compact else 16,
                                            14 if compact else 16))

    def _apply_figure_budget(self) -> bool:
        """Measure the hub minimum and give the figure the height
        that is left of the centre column (see _apply_responsive).
        Returns True when the figure minimum height changed by more
        than 1px. The hub's word-wrapped question label only reports
        its true height at the REAL width, so this runs once now and
        once more from the deferred _settle_responsive pass, after
        the layout has settled at the new width."""
        hub_lay = self.hub.layout()
        avail = self.height() - 52 - 24  # header + body top/bottom
        toggle_h = 44
        ctl_row = getattr(self, "_ctl_row", None)
        ctl_h = 28 if (ctl_row is not None and ctl_row.isVisible()) else 0
        # The mid row is at least as tall as the rail (4 buttons +
        # gaps), so the hub floor must leave room for the rail + a
        # 120px figure — otherwise the rail becomes the binding
        # constraint and the centre scrollbar appears at 720px-high
        # windows while a voice session is live.
        rail_min_h = 0
        if hasattr(self, "_rail_lay"):
            self._rail_lay.activate()
            rail_min_h = self._rail_lay.totalMinimumSize().height()
        mid_floor = max(rail_min_h, 120 + 52)
        hub_min_h = 0
        if hub_lay is not None:
            hub_lay.activate()
            hub_min_h = hub_lay.totalMinimumSize().height()
            # v7: the hub takes its share of the centre column, like
            # the mockup (hub ~44% of the body height at 1920x1080)
            # — measured content is the floor, never the ceiling —
            # but capped so the rail + a 120px figure still fit.
            hub_floor = int(round(avail * 0.44))
            hub_cap = avail - toggle_h - ctl_h - mid_floor - 30 - 4
            hub_min_h = max(hub_min_h, min(hub_floor, hub_cap))
            self.hub.setMinimumHeight(hub_min_h)
        # Figure height budget: what is left of the centre column
        # after the header, the toggle row, the slim control row
        # (only while a voice session is live — hidden in idle, so
        # it costs 0 then), the hub and the three 10px gaps — minus
        # the status pill row and the figure panel's own margins.
        # 4px safety margin: a 1px rounding slip must not pop the
        # centre scrollbar up.
        pill_h = max(30, self.status_pill.sizeHint().height())
        fig_panel_target = avail - toggle_h - ctl_h - hub_min_h - 30 - 4
        figure_min_h = int(max(120, min(round(self.height() * 0.46),
                                         fig_panel_target
                                         - pill_h - 22)))
        changed = abs(figure_min_h
                      - self.figure.minimumSize().height()) > 1
        self.figure.setMinimumSize(200, figure_min_h)
        fig_lay = self.figure_panel.layout()
        if fig_lay is not None:
            fig_lay.activate()
            self.figure_panel.setMinimumHeight(
                fig_lay.totalMinimumSize().height())
        # Closed loop: the centre scroll area sizes its content to
        # the layout's SIZEHINT, not its minimum (the hub's sizeHint
        # runs ~12px above its minimum — stylesheet padding on the
        # suggestion buttons). So fit the sizeHint total to the
        # viewport, not just the minimum total: shrink the figure by
        # whatever the sizeHint total still overshoots.
        for _ in range(2):
            outer = self._centre_scroll.widget().layout()
            if outer is None:
                break
            outer.activate()
            over = (outer.totalSizeHint().height()
                    - (self.height() - 76))
            if over <= 0:
                break
            new_fig = max(120, self.figure.minimumSize().height()
                          - over)
            if new_fig >= self.figure.minimumSize().height():
                break
            self.figure.setMinimumSize(200, new_fig)
            changed = True
            if fig_lay is not None:
                fig_lay.activate()
                self.figure_panel.setMinimumHeight(
                    fig_lay.totalMinimumSize().height())
        return changed

    def _queue_settle(self) -> None:
        """Queue one deferred _settle_responsive pass (coalesced)."""
        if getattr(self, "_settle_queued", False):
            return
        self._settle_queued = True
        QTimer.singleShot(0, self._settle_responsive)

    def _settle_responsive(self) -> None:
        """Deferred half of _apply_responsive: after the layout has
        settled at the new width, re-measure the hub minimum (its
        word-wrapped labels report true heights only now) and redo
        the figure budget. Runs at most twice per resize."""
        self._settle_queued = False
        if not hasattr(self, "left_panel"):
            return
        if getattr(self, "_settle_passes", 0) >= 2:
            return
        self._settle_passes = getattr(self, "_settle_passes", 0) + 1
        try:
            if self._apply_figure_budget():
                self._queue_settle()
        except RuntimeError:
            pass  # window closed before the timer fired

    def _scale_font(self, widget, base_px: int, weight: int) -> None:
        """Apply the responsive font scale to one widget (no-op if
        the widget does not exist yet — _apply_responsive runs
        before some labels are built)."""
        if widget is None:
            return
        kf = getattr(self, "_font_scale", 1.0)
        widget.setFont(display_font(max(9, round(base_px * kf)), weight))

    def _fit_rail_buttons(self, rail_w: int, compact: bool) -> None:
        """Pick the rail button mode + size so the text fits the rail
        — never clipped (the 1366px and 150%-DPI screenshots showed
        MEMORY/CHARACTER/SETTING cut off at a 113-120px rail).

        RailButton draws itself: "full" = 26px icon box + name,
        "compact" = glyph + name as text, "name" = name only. The
        text must fit the space left of the 7px dot (20px from the
        right edge); the font carries the mockup's 12% letter
        spacing, so it is measured with that spacing on."""
        avail_full = rail_w - 81   # icon box 14+26+11, dot zone 28
        avail_text = rail_w - 60   # icon+text at x=32, dot zone 28
        mode, size = "name", 8
        for px in (11, 10, 9, 8):
            font = display_font(px, 700)
            font.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 112)
            fm = QFontMetrics(font)
            if all(fm.horizontalAdvance(n) <= avail_full
                   for n in RAIL_GLYPHS):
                mode, size = "full", px
                break
        else:
            for px in (11, 10, 9, 8):
                font = display_font(px, 700)
                font.setLetterSpacing(
                    QFont.SpacingType.PercentageSpacing, 112)
                fm = QFontMetrics(font)
                if all(fm.horizontalAdvance(n) <= avail_text
                       for n in RAIL_GLYPHS):
                    mode, size = "compact", px
                    break
        for btn in self.rail_buttons.values():
            btn.set_mode(mode, size)

    def _fit_left_heading(self, left_w: int | None = None) -> None:
        """Shrink "Three things for you today" until it fits the
        left panel on one line (no wrap, no clip): 15px bold is
        257px wide, but a 280px panel only shows 246px of content.
        Uses the TARGET panel width (left_w), not the panel's
        current width — during a resize event the panel still has
        its old width, so measuring it picks a size that is too big
        for the new width."""
        if not hasattr(self, "left_heading"):
            return
        if left_w is None:
            left_w = self.left_panel.width()
        avail = left_w - 40  # margins + scrollbar
        for px in (17, 16, 15, 14, 13, 12, 11, 10):
            font = display_font(px, 700)
            width = QFontMetrics(font).horizontalAdvance(
                self.left_heading.text())
            if width <= avail:
                self.left_heading.setFont(font)
                return
        self.left_heading.setFont(display_font(10, 700))

    def _refresh_voice(self) -> None:
        """Rebuild the TTS engine + push-to-talk key from Settings,
        and keep the main-front Hands-free toggle in sync with the
        Settings checkbox (same config key)."""
        self._tts = build_tts_engine(self.agent.config)
        self._register_ptt_shortcut()
        btn = getattr(self, "hands_free_btn", None)
        if btn is not None:
            on = bool(self.agent.config.get(
                "voice", "hands_free", default=True))
            if btn.isChecked() != on:
                btn.blockSignals(True)
                btn.setChecked(on)
                btn.blockSignals(False)
            if self._voice is not None and not self._voice_starting:
                try:
                    self._voice.set_mode(
                        "hands_free" if on else "ptt")
                except Exception:
                    pass

    def _register_ptt_shortcut(self) -> None:
        """Push-to-talk key from Settings. QShortcut only reports the
        press (no release), and only while the Nova window is
        focused — a true global hotkey needs a platform hook and is
        NOT claimed. So the key honestly TOGGLES push-to-talk:
        press once to start talking (starts a PTT session if none
        is live), press again to release the mic gate. The on-screen
        PTT pill is true press-and-hold."""
        if self._ptt_shortcut is not None:
            try:
                self._ptt_shortcut.setEnabled(False)
                self._ptt_shortcut.deleteLater()
            except Exception:
                pass
            self._ptt_shortcut = None
        key = str(self.agent.config.get("voice", "ptt_key",
                                        default="`") or "`")
        try:
            self._ptt_shortcut = QShortcut(QKeySequence(key), self)
            self._ptt_shortcut.activated.connect(self._ptt_toggle)
        except Exception:
            self._ptt_shortcut = None

    def _on_escape(self) -> None:
        """Esc twice within 600 ms = Safety Guard instant stop."""
        now = time.time()
        if now - self._last_esc_at <= 0.6:
            self._last_esc_at = 0.0
            from ..plugins import safety_guard as _sg
            msg = _sg.request_stop(self.agent.session_memory(),
                                   reason="Esc x2")
            if self._voice is not None:
                try:
                    self._voice.interrupt()
                except Exception:
                    pass
            self._add_chat_bubble("nova", msg, "safety guard")
        else:
            self._last_esc_at = now

    def eventFilter(self, obj, event):  # noqa: N802 - Qt naming
        """Mouse takeover: while a control session is armed, the
        user's own mouse movement auto-pauses Nova. Throttled;
        not armed = zero effect on normal use."""
        try:
            if event.type() == QEvent.Type.MouseMove:
                now = time.time()
                if now - self._last_takeover_check >= 0.5:
                    self._last_takeover_check = now
                    from ..plugins import safety_guard as _sg
                    if _sg.session_armed(self.agent.session_memory()):
                        msg = _sg.takeover_pause(
                            self.agent.session_memory())
                        if msg:
                            self._add_chat_bubble(
                                "nova", msg, "safety guard")
        except Exception:
            pass
        return super().eventFilter(obj, event)

    def _show_approval_modal(self, text: str, category: str) -> None:
        def _decide(approved: bool) -> None:
            reply = "approve karo" if approved else "nahi karo"
            threading.Thread(target=self._handle_text_safe,
                             args=(reply,), daemon=True,
                             name="nova-approval").start()
        if getattr(self, "_sky", None) is not None \
                and self._sky.isVisible():
            self._sky.show_approval(
                f"{category}: {text}", callback=_decide)
            return
        modal = ApprovalOverlay(self, text, category,
                                on_decision=_decide)
        modal.show()

    def _show_demo_desktop(self, state: dict) -> None:
        DemoDesktopOverlay(self, state).show()

    def _ptt_toggle(self) -> None:
        if self._ptt_key_on:
            self._ptt_key_on = False
            self._ptt_stop()
        else:
            self._ptt_key_on = True
            self._ptt_start()

    # ── layout ─────────────────────────────────────────────────────────────
    def _build(self) -> None:
        central = QWidget()
        # Wave Flow (Day 7): slow navy/cyan lehren behind the whole
        # dashboard. Opaque panels sit on top — text never cut or
        # overlapped; waves show in the gaps + header.
        self.wave_bg = WaveFlowBackground(central)
        from ..plugins import wave_flow as _wf
        self.wave_bg.set_motion(
            _wf.motion_on(self.agent.session_memory()))
        # The central widget paints the app background itself: the
        # scroll-area viewports below are transparent, so without
        # this the default (light) viewport colour shows through
        # around the centre column and through the panels' cut
        # corners.
        central.setStyleSheet("background: transparent;")
        self.setCentralWidget(central)
        self.wave_bg.setGeometry(central.rect())
        self.wave_bg.lower()
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._build_header())
        body = QHBoxLayout()
        body.setContentsMargins(12, 12, 12, 12)
        body.setSpacing(12)
        body.addWidget(self._build_left_panel())
        # v5 safety net: the centre column SCROLLS instead of
        # clipping if its content minimum ever exceeds the window
        # (HiDPI / large Windows fonts — the laptop screenshot cut
        # Visual Hub lines 03/04). At 1920x1080 and 1920x1000 the
        # content fits, so no scrollbar appears; the scroll bar
        # only shows when the content genuinely does not fit.
        centre_scroll = QScrollArea()
        centre_scroll.setWidgetResizable(True)
        centre_scroll.setFrameShape(QFrame.Shape.NoFrame)
        centre_scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        centre_scroll.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        centre_scroll.setStyleSheet(
            "QScrollArea { background: transparent; border: none; }"
            "QScrollBar:vertical { background: transparent; width: 6px; }"
            "QScrollBar::handle:vertical { background: #2A3648;"
            " border-radius: 3px; min-height: 24px; }"
            "QScrollBar::handle:vertical:hover { background: #22D3EE; }"
            "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical"
            " { height: 0; }"
            "QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical"
            " { background: transparent; }")
        centre_scroll.setWidget(self._build_centre())
        # The viewport paints its own background: without this it
        # defaults to the light palette colour and shows as a white
        # band behind the (transparent) centre column — and through
        # the chamfered panel corners. Transparent: the dark central
        # widget behind it shows through.
        centre_scroll.viewport().setStyleSheet("background: transparent;")
        self._centre_scroll = centre_scroll
        body.addWidget(centre_scroll, 1)
        body.addWidget(self._build_right_panel())
        root.addLayout(body, 1)
        self._apply_responsive()

    def _flat_btn(self, text: str, size: int = 12, color: str = GREY_TEXT,
                  bold: bool = False) -> QPushButton:
        btn = QPushButton(text)
        btn.setFont(display_font(size, 700 if bold else 500))
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setStyleSheet(
            f"color: {color}; background: transparent; border: none; "
            f"padding: 4px 8px;")
        return btn

    def _build_header(self) -> QWidget:
        bar = QFrame()
        bar.setObjectName("header_bar")
        bar.setFixedHeight(HEADER_HEIGHT + 4)  # 52px, the mockup's top bar
        bar.setStyleSheet(
            f"QFrame#header_bar {{ background: transparent; "
            f"border-bottom: 1px solid {PANEL_BORDER}; }}")
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(14, 4, 10, 4)
        logo = QLabel()
        logo_path = (Path(__file__).resolve().parent.parent.parent
                     / "assets" / "nova-logo.png")
        if logo_path.exists():
            pix = QPixmap(str(logo_path)).scaled(
                LOGO_SIZE, LOGO_SIZE, Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation)
            logo.setPixmap(pix)
        else:
            logo.setText("N")
            logo.setFont(display_font(18, 800))
            logo.setStyleSheet(f"color: {WHITE};")
        lay.addWidget(logo)
        # Muhammad (2026-12-23): top bar par sirf N logo, us ke
        # saath "NOVA" text nahi — version waisa hi rahega.
        from .. import __version__ as _nova_version
        ver = QLabel(f"v{_nova_version}")
        ver.setFont(display_font(12, 500))
        ver.setStyleSheet(f"color: {GREY_DIM};")
        lay.addWidget(ver)
        lay.addSpacing(14)
        for label, icon_name, slot in (
                ("Feedback", "feedback", self._on_feedback),
                ("Support", "support", self._on_support),
                ("Explore", "explore", self._on_explore)):
            btn = self._flat_btn(label, 13)
            btn.setIcon(icon(icon_name, GREY_TEXT, 16))
            btn.setIconSize(QSize(16, 16))
            btn.clicked.connect(slot)
            lay.addWidget(btn)
        # No Call button here any more (Stonic has none): the call
        # screen opens from the small call entry in VOICE / NOTES.
        lay.addStretch()
        self.floating_btn = self._flat_btn("Floating", 12)
        self.floating_btn.setIcon(icon("floating", GREY_TEXT, 16))
        self.floating_btn.setIconSize(QSize(16, 16))
        self.floating_btn.setCheckable(True)
        self.floating_btn.clicked.connect(self._toggle_floating)
        lay.addWidget(self.floating_btn)
        awareness_on = bool(self.agent.config.get(
            "awareness", "enabled", default=True))
        aw_icon = QLabel()
        aw_icon.setPixmap(icon("awareness", STONIC_CYAN, 16).pixmap(16, 16))
        lay.addWidget(aw_icon)
        aw_label = QLabel("Awareness")
        aw_label.setFont(display_font(12, 600))
        aw_label.setStyleSheet(
            f"color: {WHITE}; background: transparent;")
        lay.addWidget(aw_label)
        # The mockup's Awareness is a pill toggle (cyan when ON),
        # not a text button — ToggleSwitch keeps the isChecked() /
        # setChecked() / toggled API the window and tests use.
        self.awareness_btn = ToggleSwitch(checked=awareness_on)
        self.awareness_btn.setToolTip(
            "Awareness ON: Nova watches work context locally "
            "(messages + active window title) and suggests help. "
            "OFF: privacy — context cleared, nothing recorded.")
        self.awareness_btn.toggled.connect(self._toggle_awareness)
        lay.addWidget(self.awareness_btn)
        # Profile avatar (2026-12-23): click the initial ("M") to
        # open the full profile detail; edit lives in Settings ->
        # Profile. Initial comes from the real account name.
        avatar = QPushButton("M")
        avatar.setObjectName("profile_avatar")
        avatar.setFixedSize(32, 32)
        avatar.setCursor(Qt.CursorShape.PointingHandCursor)
        avatar.setToolTip("Profile — click for details")
        avatar.setFont(display_font(13, 700))
        avatar.setStyleSheet(
            f"QPushButton {{ color: {WHITE}; background: "
            f"qlineargradient(x1:0, y1:0, x2:1, y2:1, "
            f"stop:0 #2563EB, stop:0.55 #0891B2, stop:1 #F59E0B); "
            f"border: 2px solid #2a3340; border-radius: 16px; }}"
            f"QPushButton:hover {{ border: 2px solid {STONIC_CYAN}; }}")
        avatar.clicked.connect(self._open_profile)
        self.profile_avatar = avatar
        lay.addWidget(avatar)
        self._refresh_profile_avatar()
        lay.addSpacing(6)
        for icon_name, tip, slot in (
                ("minus", "Minimize", self.showMinimized),
                ("square", "Maximize / restore", self._toggle_maximise),
                ("close", "Close Nova", self.close)):
            btn = self._flat_btn("", 13, GREY_TEXT)
            btn.setIcon(icon(icon_name, GREY_TEXT, 15))
            btn.setIconSize(QSize(15, 15))
            btn.setToolTip(tip)
            btn.setFixedSize(28, 28)
            btn.clicked.connect(slot)
            lay.addWidget(btn)
        return bar

    def _panel(self, title: str) -> tuple[QFrame, QVBoxLayout]:
        """A Stonic panel: chamfered corners, thin border, dark fill.

        ChamferPanel paints its own polygon, so the frame's
        stylesheet is transparent — nothing cascades onto the labels
        inside (the old unscoped `background/border/border-radius`
        rule painted a box around every label in the panel)."""
        frame = ChamferPanel(cut=12, fill=PANEL, border=PANEL_BORDER)
        frame.setObjectName(
            "panel_" + title.lower().replace(" ", "_"))
        lay = QVBoxLayout(frame)
        lay.setContentsMargins(14, 12, 14, 12)
        return frame, lay

    # ── left: YOUR WORLD ───────────────────────────────────────────────────
    def _build_left_panel(self) -> QWidget:
        frame, lay = self._panel("YOUR WORLD")
        frame.setFixedWidth(360)
        lay.setContentsMargins(14, 10, 14, 10)
        self.left_panel = frame
        head = QHBoxLayout()
        title = QLabel("YOUR WORLD")
        title.setFont(display_font(12, 700))
        title.setStyleSheet(f"color: {STONIC_CYAN}; letter-spacing: 2px;")
        head.addWidget(title)
        head.addStretch()
        refresh_top = self._flat_btn("", 14, GREY_TEXT)
        refresh_top.setIcon(icon("refresh", GREY_TEXT, 16))
        refresh_top.setIconSize(QSize(16, 16))
        refresh_top.setToolTip("Refresh today's picks")
        refresh_top.clicked.connect(self._refresh_headlines)
        head.addWidget(refresh_top)
        sun = QLabel()
        sun.setPixmap(icon("globe", GREY_TEXT, 16).pixmap(16, 16))
        head.addWidget(sun)
        lay.addLayout(head)
        # The panel content scrolls instead of squeezing when the
        # window is short: a squeezed layout clipped pick titles at
        # the top (seen on Muhammad's laptop screenshot). The scroll
        # bar only appears when the content does not fit.
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.setStyleSheet(
            "QScrollArea { background: transparent; border: none; }"
            "QScrollBar:vertical { background: transparent; width: 6px; }"
            "QScrollBar::handle:vertical { background: #2A3648;"
            " border-radius: 3px; min-height: 24px; }"
            "QScrollBar::handle:vertical:hover { background: #22D3EE; }"
            "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical"
            " { height: 0; }"
            "QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical"
            " { background: transparent; }")
        content = QWidget()
        content.setStyleSheet("background: transparent;")
        clay = QVBoxLayout(content)
        clay.setContentsMargins(0, 0, 0, 0)
        clay.setSpacing(6)
        self.globe = DottedGlobeWidget(size=280)
        clay.addWidget(self.globe, alignment=Qt.AlignmentFlag.AlignCenter)
        # Date on ONE plain line (no boxes around it): the mockup
        # shows only "Monday, 07 December" — no time, no weather.
        self._date_text = datetime.now().strftime("%A, %d %B")
        self.weather_line = QLabel(self._date_text)
        self.weather_line.setFont(display_font(13, 500))
        self.weather_line.setStyleSheet(f"color: {GREY_TEXT};")
        self.weather_line.setWordWrap(True)
        clay.addWidget(self.weather_line)
        # One line, never wrapped — and sized to FIT the panel: the
        # mockup's 17px bold heading fits the 360px panel (the old
        # 15px was measured against the 280px panel).
        # _fit_left_heading() (called from _apply_responsive)
        # picks the largest size that fits.
        heading = QLabel("Three things for you today")
        heading.setFont(display_font(17, 700))
        heading.setStyleSheet(f"color: {WHITE};")
        heading.setWordWrap(False)
        self.left_heading = heading
        clay.addWidget(heading)
        sub = QLabel("Picked from your memories, found on the web today.")
        sub.setFont(display_font(11, 400))
        sub.setStyleSheet(f"color: {GREY_TEXT};")
        sub.setWordWrap(True)
        clay.addWidget(sub)
        self.headline_box = QVBoxLayout()
        self.headline_box.setSpacing(8)
        clay.addLayout(self.headline_box)
        self.pick_cards: list[QFrame] = []
        # The mockup's footer is just this line — no REFRESH pill
        # here (refresh lives in the header ↻ icon) and no daily-jobs
        # line under it.
        tap = QLabel("Tap one to talk about it")
        tap.setFont(display_font(12, 400))
        tap.setStyleSheet(f"color: {GREY_DIM};")
        tap.setWordWrap(True)
        clay.addWidget(tap)
        clay.addStretch()
        scroll.setWidget(content)
        # Same viewport rule as the centre column: the viewport
        # paints its own background, and the default light colour
        # would show through the panel's chamfered bottom corners.
        scroll.viewport().setStyleSheet("background: transparent;")
        self._left_content = content
        lay.addWidget(scroll, 1)
        return frame

    def _pick_card(self, title: str, summary: str) -> QFrame:
        # A QFrame, not a QPushButton: a button's sizeHint ignores
        # child layouts, so a button card clipped its own title and
        # summary to ~50px. A frame sizes to its content — and the
        # left panel scrolls instead of squeezing, so a word-wrapped
        # title/summary is never cut (the laptop screenshot showed
        # titles clipped at the top and summaries cut mid-line).
        card = _PickCard()
        card.setObjectName("pick_card")
        card.setCursor(Qt.CursorShape.PointingHandCursor)
        # Hover = ONE main border on the card only (2026-12-23).
        # The old unscoped QFrame rule also matched the QLabel
        # children (QLabel is a QFrame), so hovering painted a
        # border around the title, summary AND card. Scoped to
        # #pick_card, labels stay borderless.
        card.setStyleSheet(
            f"QFrame#pick_card {{ background: {PANEL_2}; "
            f"border: 1px solid {PANEL_BORDER}; border-radius: 12px; }}"
            f"QFrame#pick_card:hover {{ background: #111C28; "
            f"border: 1px solid {STONIC_CYAN}; }}"
            f"QFrame#pick_card QLabel {{ background: transparent; "
            f"border: none; }}")
        inner = QVBoxLayout(card)
        inner.setContentsMargins(12, 8, 12, 8)
        inner.setSpacing(4)
        top = QHBoxLayout()
        t = QLabel(title)
        t.setFont(display_font(14, 600))
        t.setStyleSheet(f"color: {WHITE};")
        t.setWordWrap(True)
        self._pick_title_labels.append(t)
        top.addWidget(t, 1)
        arrow = QLabel()
        arrow.setPixmap(
            icon("arrow-up-right", STONIC_CYAN, 16).pixmap(16, 16))
        top.addWidget(arrow)
        inner.addLayout(top)
        s = QLabel(summary)
        s.setFont(display_font(12, 400))
        s.setStyleSheet(f"color: {GREY_TEXT};")
        s.setWordWrap(True)
        self._pick_summary_labels.append(s)
        inner.addWidget(s)
        card.clicked.connect(
            lambda tt=title: self._send_suggestion(tt))
        return card

    # ── centre: rail + figure + Visual Hub ───────────────────────────────
    def _build_centre(self) -> QWidget:
        wrap = QWidget()
        outer = QVBoxLayout(wrap)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(10)
        # Top row: "new / classic" toggle + gear (Settings).
        top = QHBoxLayout()
        top.addStretch()
        toggle = QFrame()
        toggle.setObjectName("mode_toggle")
        toggle.setStyleSheet(
            f"QFrame#mode_toggle {{ background: {PANEL}; "
            f"border: 1px solid {PANEL_BORDER}; border-radius: 999px; }}")
        tlay = QHBoxLayout(toggle)
        tlay.setContentsMargins(6, 4, 6, 4)
        tlay.setSpacing(2)
        self.mode_new = QPushButton("●  new")
        self.mode_new.setFont(display_font(12, 700))
        self.mode_new.setCursor(Qt.CursorShape.PointingHandCursor)
        self.mode_new.setStyleSheet(
            f"color: {WHITE}; background: {PANEL_2}; "
            f"border: 1px solid {PANEL_BORDER}; border-radius: 999px; "
            f"padding: 5px 16px;")
        self.mode_new.clicked.connect(lambda: self._set_mode("new"))
        self.mode_classic = QPushButton("○  classic")
        self.mode_classic.setFont(display_font(12, 500))
        self.mode_classic.setCursor(Qt.CursorShape.PointingHandCursor)
        self.mode_classic.setStyleSheet(
            f"color: {GREY_TEXT}; background: transparent; border: none; "
            f"padding: 5px 16px;")
        self.mode_classic.clicked.connect(lambda: self._set_mode("classic"))
        tlay.addWidget(self.mode_new)
        tlay.addWidget(self.mode_classic)
        top.addWidget(toggle)
        gear = QPushButton()
        gear.setIcon(icon("settings", WHITE, 18))
        gear.setIconSize(QSize(18, 18))
        gear.setToolTip("Settings")
        gear.setCursor(Qt.CursorShape.PointingHandCursor)
        gear.setFixedSize(36, 36)
        gear.setStyleSheet(
            f"color: {WHITE}; background: {PANEL}; "
            f"border: 1px solid {PANEL_BORDER}; border-radius: 18px;")
        gear.clicked.connect(lambda: self._open_overlay("SETTING"))
        top.addWidget(gear)
        top.addStretch()
        outer.addLayout(top)
        # Middle row: rail + connector lines + figure panel.
        mid = QHBoxLayout()
        mid.setSpacing(0)
        mid.setContentsMargins(0, 0, 0, 0)
        # The mockup's rail is NOT a panel — the four angled pills
        # float straight on the background, full-bleed to the
        # connector strip (0 side margins, so the pointed tips
        # touch the wires).
        rail = QWidget()
        rail.setStyleSheet("background: transparent;")
        rail.setFixedWidth(208)
        self.rail_frame = rail
        rail_lay = QVBoxLayout(rail)
        self._rail_lay = rail_lay
        rail_lay.setContentsMargins(0, 16, 0, 16)
        rail_lay.setSpacing(22)
        self.rail_buttons: dict[str, RailButton] = {}
        for name in ("MEMORY", "SKILLS", "CHARACTER", "SETTING"):
            btn = RailButton(name, RAIL_GLYPHS[name], RAIL_COLORS[name])
            btn.set_mode("full", 11)
            btn.clicked.connect(
                lambda _c, n=name: self._open_overlay(n))
            rail_lay.addWidget(btn)
            self.rail_buttons[name] = btn
        rail_lay.addStretch()
        mid.addWidget(rail)
        # Figure panel (built first so the connector strip can point
        # at it; the strip is inserted between rail and panel).
        # Chamfered only top-left + bottom-right, like the mockup.
        self.figure_panel = ChamferPanel(cut=16, fill="#0B1018",
                                         border="#1E3A4A",
                                         corners=frozenset({"tl", "br"}))
        self.figure_panel.setMinimumHeight(330)
        fig_lay = QVBoxLayout(self.figure_panel)
        fig_lay.setContentsMargins(8, 8, 8, 10)
        fig_lay.setSpacing(4)
        self.figure = EtherealFigure(size=280)
        # Backwards-compatible alias: older code/tests use window.orb.
        self.orb = self.figure
        fig_lay.addWidget(self.figure, 1)
        pill_row = QHBoxLayout()
        pill_row.addStretch()
        self.status_pill = QFrame()
        self.status_pill.setObjectName("status_pill")
        self.status_pill.setStyleSheet(
            f"QFrame#status_pill {{ background: #101820; "
            f"border: 1px solid {PANEL_BORDER}; border-radius: 999px; }}")
        pill_lay = QHBoxLayout(self.status_pill)
        pill_lay.setContentsMargins(14, 6, 8, 6)
        pill_lay.setSpacing(8)
        self.status_line = QLabel("Nova is ready")
        self.status_line.setFont(display_font(12, 500))
        self.status_line.setStyleSheet(f"color: {WHITE};")
        pill_lay.addWidget(self.status_line)
        pill_x = QPushButton()
        pill_x.setIcon(icon("close", GREY_TEXT, 12))
        pill_x.setIconSize(QSize(12, 12))
        pill_x.setFont(display_font(11, 700))
        pill_x.setCursor(Qt.CursorShape.PointingHandCursor)
        pill_x.setFixedSize(20, 20)
        pill_x.setStyleSheet(
            f"color: {GREY_TEXT}; background: transparent; border: none;")
        pill_x.clicked.connect(self.status_pill.hide)
        pill_lay.addWidget(pill_x)
        pill_row.addWidget(self.status_pill)
        pill_row.addStretch()
        fig_lay.addLayout(pill_row)
        self.connector = ConnectorStrip(
            rail_buttons=self.rail_buttons, target=self.figure_panel,
            colors=RAIL_COLORS)
        mid.addWidget(self.connector)
        mid.addWidget(self.figure_panel, 1)
        outer.addLayout(mid, 1)
        # Slim voice controls below the centre panel (Stonic has no
        # big bar here — just the small status pill above): a small
        # red terminate text button + a small PTT pill + the key hint.
        # Push-to-talk itself is unchanged (hold the pill, or press
        # the PTT key from Settings).
        # This centre row is HIDDEN in idle (the mockup has nothing
        # here) and appears while connecting / a voice session is
        # live — _update_voice_rows() toggles it. Voice is started
        # from the always-visible slim mic row above the input in
        # the right panel, so idle still has a reachable start.
        ctl_widget = QWidget()
        ctl_widget.setStyleSheet("background: transparent;")
        ctl_row = QHBoxLayout(ctl_widget)
        ctl_row.setContentsMargins(0, 0, 0, 0)
        ctl_row.setSpacing(8)
        terminate = QPushButton("Terminate")
        terminate.setIcon(icon("close", "#F87171", 13))
        terminate.setIconSize(QSize(13, 13))
        terminate.setObjectName("terminate_btn")
        terminate.setFixedHeight(28)
        terminate.setFont(display_font(11, 600))
        terminate.setCursor(Qt.CursorShape.PointingHandCursor)
        terminate.setStyleSheet(
            f"color: #F87171; background: transparent; "
            f"border: 1px solid #7F2D2D; border-radius: 999px; "
            f"padding: 3px 12px;")
        terminate.clicked.connect(self._terminate_voice)
        self.terminate_btn = terminate
        self.ptt = QPushButton("●  PTT")
        self.ptt.setObjectName("ptt_btn")
        self.ptt.setFixedHeight(28)
        self.ptt.setFont(display_font(11, 700))
        self.ptt.setCursor(Qt.CursorShape.PointingHandCursor)
        self.ptt.setToolTip("Push-to-talk — hold to talk")
        self.ptt.setStyleSheet(
            f"color: {STONIC_CYAN}; background: transparent; "
            f"border: 1px solid {STONIC_CYAN}; border-radius: 999px; "
            f"padding: 3px 14px;")
        self.ptt.pressed.connect(self._ptt_start)
        self.ptt.released.connect(self._ptt_stop)
        ptt_hint = QLabel("hold to talk · or press the PTT key to toggle")
        self._ptt_hint = ptt_hint
        ptt_hint.setFont(display_font(11, 400))
        ptt_hint.setStyleSheet(f"color: {GREY_DIM};")
        ctl_row.addWidget(terminate)
        ctl_row.addWidget(self.ptt)
        ctl_row.addWidget(ptt_hint)
        ctl_row.addStretch()
        self._ctl_row = ctl_widget
        ctl_widget.setVisible(False)
        outer.addWidget(ctl_widget)
        # Visual Hub.
        outer.addWidget(self._build_visual_hub())
        return wrap

    def _build_visual_hub(self) -> QWidget:
        self.hub = ChamferPanel(cut=12, fill=PANEL, border=PANEL_BORDER)
        lay = QVBoxLayout(self.hub)
        self._hub_lay = lay
        # v5: tighter hub — smaller margins/padding so all four
        # suggestion lines fit at 1080 AND 1000px height, on Windows
        # fonts too (the laptop screenshot cut line 03 half and
        # hid 04 entirely).
        lay.setContentsMargins(16, 10, 16, 10)
        lay.setSpacing(6)
        head = QHBoxLayout()
        hub_icon = QLabel()
        hub_icon.setPixmap(icon("visual", STONIC_CYAN, 16).pixmap(16, 16))
        head.addWidget(hub_icon)
        hub_title = QLabel("VISUAL HUB")
        hub_title.setFont(display_font(12, 700))
        hub_title.setStyleSheet(f"color: {STONIC_CYAN}; letter-spacing: 2px;")
        head.addWidget(hub_title)
        self.hub_state = QLabel("Ready")
        self.hub_state.setFont(display_font(11, 400))
        self.hub_state.setStyleSheet(f"color: {GREY_TEXT};")
        head.addWidget(self.hub_state)
        head.addStretch()
        tabs = QFrame()
        tabs.setObjectName("hub_tabs")
        self.hub_tabs = tabs
        tabs.setStyleSheet(
            f"QFrame#hub_tabs {{ background: {PANEL_2}; "
            f"border: 1px solid {PANEL_BORDER}; border-radius: 999px; }}")
        tlay = QHBoxLayout(tabs)
        tlay.setContentsMargins(4, 3, 4, 3)
        tlay.setSpacing(2)
        self.hub_tab_visual = QPushButton("Visual Hub")
        self.hub_tab_visual.setIcon(icon("visual", WHITE, 15))
        self.hub_tab_visual.setIconSize(QSize(15, 15))
        self.hub_tab_visual.setFont(display_font(11, 700))
        self.hub_tab_visual.setCursor(Qt.CursorShape.PointingHandCursor)
        self.hub_tab_visual.setStyleSheet(
            f"color: {WHITE}; background: #1A2836; border-radius: 999px; "
            f"padding: 4px 14px;")
        self.hub_tab_visual.clicked.connect(
            lambda: self._set_hub_tab("visual"))
        self.hub_tab_gesture = QPushButton("Gesture")
        self.hub_tab_gesture.setIcon(icon("gesture", GREY_TEXT, 15))
        self.hub_tab_gesture.setIconSize(QSize(15, 15))
        self.hub_tab_gesture.setFont(display_font(11, 500))
        self.hub_tab_gesture.setCursor(Qt.CursorShape.PointingHandCursor)
        self.hub_tab_gesture.setStyleSheet(
            f"color: {GREY_TEXT}; background: transparent; border: none; "
            f"padding: 4px 14px;")
        self.hub_tab_gesture.clicked.connect(
            lambda: self._set_hub_tab("gesture"))
        tlay.addWidget(self.hub_tab_visual)
        tlay.addWidget(self.hub_tab_gesture)
        head.addWidget(tabs)
        # NO fullscreen/expand button here (2026-12-23, Muhammad's
        # order) and no REPORT button — header is Visual Hub /
        # Gesture only. REPORT stays reachable from NOTES.
        lay.addLayout(head)
        body = QHBoxLayout()
        self._hub_body = body
        body.setSpacing(16)
        self.hub_graphic = IsometricHubWidget()
        # Mockup body grid: 380px graphic column + the text column.
        body.addWidget(self.hub_graphic, 380)
        text_widget = QStackedWidget()
        text_widget.setStyleSheet("background: transparent;")
        self._hub_text = text_widget
        self._hub_stack = text_widget
        visual_page = QWidget()
        visual_page.setStyleSheet("background: transparent;")
        right = QVBoxLayout(visual_page)
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(6)
        q = QLabel("What do you want to see?")
        self._hub_question = q
        q.setFont(display_font(17, 700))
        q.setStyleSheet(f"color: {WHITE};")
        # Never wrapped: at every width the text column is wider
        # than the question, and a wrapped label reports a stale
        # 2-line sizeHint that inflates the hub minimum (and the
        # centre column with it) on small screens.
        q.setWordWrap(False)
        right.addWidget(q)
        qs = QLabel("Ask out loud. Nova draws it here as it explains.")
        self._hub_sub = qs
        # Same as the question above: never wrapped (always fits
        # the text column), so its sizeHint never inflates to two
        # lines at a stale width — a wrapped sub added 18px to the
        # hub's sizeHint and popped the centre scrollbar at 900x700.
        qs.setWordWrap(False)
        qs.setFont(display_font(13, 400))
        qs.setStyleSheet(f"color: {GREY_TEXT};")
        right.addWidget(qs)
        right.addSpacing(6)
        self.hub_suggestions: list[QPushButton] = []
        for i, text in enumerate(HUB_SUGGESTIONS, start=1):
            # Mockup row: cyan number + text. HubSuggestionButton
            # keeps PLAIN text ("01   ...") and paints the cyan
            # number itself — QPushButton does not render rich-text
            # HTML here (it showed the raw tags).
            btn = HubSuggestionButton(f"{i:02d}", text)
            btn.setFont(display_font(14, 500))
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            # Minimum height from the FONT (not a magic number): on
            # Windows the fonts render larger than on the VM, and
            # without this the layout squeezed the buttons until
            # their text clipped at the top (seen on Muhammad's
            # laptop screenshot). Padding is 6px top + 6px bottom +
            # 1px border = 13px, plus 1px slack. (v5: was 9px
            # padding / +20 — the hub ran out of room at 1080px.)
            btn.setMinimumHeight(
                btn.fontMetrics().height() + 14)
            btn.clicked.connect(
                lambda _c, t=text: self._send_suggestion(t))
            right.addWidget(btn)
            self.hub_suggestions.append(btn)
        right.addStretch()
        text_widget.addWidget(visual_page)
        text_widget.addWidget(self._build_gesture_page())
        body.addWidget(text_widget, 500)
        self._hub_stacked = False
        lay.addLayout(body, 1)
        return self.hub

    def _set_hub_stacked(self, stacked: bool) -> None:
        """Stack the hub at narrow widths: graphic on top, question
        + suggestions below (full width). Side-by-side below 1280px
        squeezes the text column to ~90px, so the question breaks
        into five lines and the sub-text clips at the panel edge."""
        if stacked == self._hub_stacked:
            return
        self._hub_stacked = stacked
        lay = self._hub_lay
        if stacked:
            lay.removeItem(self._hub_body)
            self.hub_graphic.setMinimumHeight(120)
            lay.addWidget(self.hub_graphic, 0)
            lay.addWidget(self._hub_text, 1)
        else:
            lay.removeWidget(self.hub_graphic)
            lay.removeWidget(self._hub_text)
            self.hub_graphic.setMinimumHeight(0)
            self._hub_body.addWidget(self.hub_graphic, 380)
            self._hub_body.addWidget(self._hub_text, 500)
            lay.addLayout(self._hub_body, 1)

    def _set_mode(self, mode: str) -> None:
        active = (f"color: {WHITE}; background: {PANEL_2}; "
                  f"border: 1px solid {PANEL_BORDER}; border-radius: 999px; "
                  f"padding: 5px 16px;")
        idle = (f"color: {GREY_TEXT}; background: transparent; border: none; "
                f"padding: 5px 16px;")
        if mode == "new":
            self.mode_new.setText("●  new")
            self.mode_new.setStyleSheet(active)
            self.mode_new.setFont(display_font(12, 700))
            self.mode_classic.setText("○  classic")
            self.mode_classic.setStyleSheet(idle)
            self.mode_classic.setFont(display_font(12, 500))
        else:
            self.mode_classic.setText("●  classic")
            self.mode_classic.setStyleSheet(active)
            self.mode_classic.setFont(display_font(12, 700))
            self.mode_new.setText("○  new")
            self.mode_new.setStyleSheet(idle)
            self.mode_new.setFont(display_font(12, 500))

    def _set_hub_tab(self, tab: str) -> None:
        compact = getattr(self, "_hub_compact", False)
        pad = "4px 9px" if compact else "4px 14px"
        active = (f"color: {WHITE}; background: #1A2836; "
                  f"border-radius: 999px; padding: {pad};")
        idle = (f"color: {GREY_TEXT}; background: transparent; "
                f"border: none; padding: {pad};")
        font_px = 10 if compact else 11
        if tab == "visual":
            self.hub_tab_visual.setStyleSheet(active)
            self.hub_tab_visual.setIcon(icon("visual", WHITE, 15))
            self.hub_tab_visual.setFont(display_font(font_px, 700))
            self.hub_tab_gesture.setStyleSheet(idle)
            self.hub_tab_gesture.setIcon(icon("gesture", GREY_TEXT, 15))
            self.hub_tab_gesture.setFont(display_font(font_px, 500))
            self.hub_state.setText("Ready")
            if hasattr(self, "_hub_stack"):
                self._hub_stack.setCurrentIndex(0)
        else:
            self.hub_tab_gesture.setStyleSheet(active)
            self.hub_tab_gesture.setIcon(icon("gesture", WHITE, 15))
            self.hub_tab_gesture.setFont(display_font(font_px, 700))
            self.hub_tab_visual.setStyleSheet(idle)
            self.hub_tab_visual.setIcon(icon("visual", GREY_TEXT, 15))
            self.hub_tab_visual.setFont(display_font(font_px, 500))
            self._refresh_gesture_status()
            self.hub_state.setText(self._gesture_state_text)
            if hasattr(self, "_hub_stack"):
                self._hub_stack.setCurrentIndex(1)
        self._hub_tab = tab

    def _build_gesture_page(self) -> QWidget:
        """Gesture tab (2026-12-23): a real, responsive page —
        honest camera/hand-tracking status, what each gesture
        will do, and a button into Settings. Hand tracking itself
        needs a camera + tracking engine; Nova says so plainly
        instead of pretending gestures already work."""
        page = QWidget()
        page.setStyleSheet("background: transparent;")
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        title = QLabel("Gesture control")
        title.setFont(display_font(17, 700))
        title.setStyleSheet(f"color: {WHITE};")
        title.setWordWrap(True)
        self._gesture_title = title
        lay.addWidget(title)
        self.gesture_status = QLabel("")
        self.gesture_status.setFont(display_font(12, 400))
        self.gesture_status.setStyleSheet(f"color: {GREY_TEXT};")
        self.gesture_status.setWordWrap(True)
        lay.addWidget(self.gesture_status)
        for name, desc in (
                ("Open palm — pause / resume",
                 "Hath uthayein, Nova ruk jaye; dobara dikhayein, "
                 "phir shuru."),
                ("Pinch — select / click",
                 "Angutha aur ungli milayein, screen par click."),
                ("Swipe — next / back",
                 "Hath left/right ghumayein, agla ya pichla page.")):
            row = QHBoxLayout()
            row.setSpacing(10)
            ic = QLabel()
            ic.setPixmap(icon("gesture", STONIC_CYAN, 18).pixmap(18, 18))
            row.addWidget(ic)
            texts = QVBoxLayout()
            texts.setSpacing(1)
            t = QLabel(name)
            t.setFont(display_font(13, 600))
            t.setStyleSheet(f"color: {WHITE};")
            t.setWordWrap(True)
            texts.addWidget(t)
            d = QLabel(desc)
            d.setFont(display_font(11, 400))
            d.setStyleSheet(f"color: {GREY_TEXT};")
            d.setWordWrap(True)
            texts.addWidget(d)
            row.addLayout(texts, 1)
            lay.addLayout(row)
        btn = QPushButton("Camera settings")
        btn.setIcon(icon("camera", "#050508", 15))
        btn.setIconSize(QSize(15, 15))
        btn.setFont(display_font(12, 700))
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setStyleSheet(
            f"color: #050508; background: {STONIC_CYAN}; "
            f"border: none; border-radius: 999px; padding: 8px 16px;")
        btn.clicked.connect(
            lambda: self._open_overlay("SETTING", page="awareness"))
        self.gesture_settings_btn = btn
        lay.addWidget(btn)
        lay.addStretch()
        self._refresh_gesture_status()
        scroll = QScrollArea()
        scroll.setObjectName("gesture_scroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setStyleSheet(
            "QScrollArea { background: transparent; border: none; }"
            "QScrollBar:vertical { background: transparent; width: 6px; }"
            "QScrollBar::handle:vertical { background: #2A3648;"
            " border-radius: 3px; min-height: 24px; }")
        scroll.setWidget(page)
        scroll.viewport().setStyleSheet("background: transparent;")
        return scroll

    def _refresh_gesture_status(self) -> None:
        camera_on = bool(self.agent.config.get(
            "camera", "enabled", default=False))
        if camera_on:
            text = ("Camera ON hai, lekin hand-tracking engine "
                    "abhi installed nahi — gestures abhi kaam nahi "
                    "karte. Engine aate hi yehi page live ho jayega; "
                    "tab tak voice aur Nova Sky se control karein.")
            state = "Gesture — tracking engine pending"
        else:
            text = ("Camera OFF hai (Settings → Awareness & "
                    "Camera). Gesture control ke liye camera ON "
                    "aur hand-tracking engine dono chahiye — engine "
                    "abhi installed nahi, is liye Nova jhoot nahi "
                    "bolta ke gestures chal rahe hain.")
            state = "Gesture — camera off"
        if hasattr(self, "gesture_status"):
            self.gesture_status.setText(text)
        self._gesture_state_text = state

    # ── right: VOICE / NOTES ───────────────────────────────────────────────
    def _build_right_panel(self) -> QWidget:
        frame, lay = self._panel("VOICE")
        frame.setFixedWidth(592)
        self.right_panel = frame
        head = QHBoxLayout()
        self._right_head = head
        self.tab_voice = QPushButton("VOICE")
        self.tab_voice.setFont(display_font(12, 700))
        self.tab_voice.setCursor(Qt.CursorShape.PointingHandCursor)
        self.tab_voice.setStyleSheet(
            f"color: {STONIC_CYAN}; background: transparent; border: none;")
        self.tab_voice.clicked.connect(lambda: self._set_right_tab("voice"))
        self.tab_notes = QPushButton("NOTES")
        self.tab_notes.setFont(display_font(12, 500))
        self.tab_notes.setCursor(Qt.CursorShape.PointingHandCursor)
        self.tab_notes.setStyleSheet(
            f"color: {GREY_TEXT}; background: transparent; border: none;")
        self.tab_notes.clicked.connect(lambda: self._set_right_tab("notes"))
        head.addWidget(self.tab_voice)
        head.addSpacing(14)
        head.addWidget(self.tab_notes)
        head.addStretch()
        # Small call entry (the top-bar Call button moved here):
        # a quiet icon button, not a loud pill.
        self.call_entry = self._flat_btn("", 14, GREY_TEXT)
        self.call_entry.setIcon(icon("call", GREY_TEXT, 17))
        self.call_entry.setIconSize(QSize(17, 17))
        self.call_entry.setObjectName("call_entry")
        self.call_entry.setToolTip("Call — Nova Remote (in-app voice call)")
        self.call_entry.clicked.connect(self._open_call)
        head.addWidget(self.call_entry)
        new_chat = self._flat_btn("", 16, GREY_TEXT)
        new_chat.setIcon(icon("plus", GREY_TEXT, 17))
        new_chat.setIconSize(QSize(17, 17))
        new_chat.setToolTip("New conversation")
        self._right_new_chat = new_chat
        new_chat.clicked.connect(self._new_conversation)
        head.addWidget(new_chat)
        history = self._flat_btn("", 14, GREY_TEXT)
        history.setIcon(icon("history", GREY_TEXT, 17))
        history.setIconSize(QSize(17, 17))
        history.setToolTip("Daily report / history")
        self._right_history = history
        history.clicked.connect(lambda: self._open_overlay("REPORT"))
        head.addWidget(history)
        # NO fullscreen button in the chatbot panel (2026-12-23,
        # Muhammad's order). Window maximise stays in the top bar.
        lay.addLayout(head)
        # Stacked pages: VOICE (intro + chat board) / NOTES (report).
        self.right_stack = QStackedWidget()
        voice_page = QWidget()
        vlay = QVBoxLayout(voice_page)
        vlay.setContentsMargins(0, 0, 0, 0)
        vlay.setSpacing(6)
        vlay.addWidget(RobotIconWidget(size=74),
                       alignment=Qt.AlignmentFlag.AlignCenter)
        self.state_chip = QLabel("SYSTEM READY")
        self.state_chip.setFont(display_font(15, 700))
        self.state_chip.setStyleSheet(
            f"color: #cbd5e1; letter-spacing: 3px;")
        self.state_chip.setAlignment(Qt.AlignmentFlag.AlignCenter)
        vlay.addWidget(self.state_chip)
        intro = QLabel("Aapka personal AI assistant.\n"
                       "Bataye main kaise madad kar\n"
                       "sakta hoon?")
        self._intro_label = intro
        intro.setFont(display_font(14, 400))
        intro.setStyleSheet(f"color: {GREY_TEXT};")
        intro.setAlignment(Qt.AlignmentFlag.AlignCenter)
        intro.setWordWrap(True)
        vlay.addWidget(intro)
        # Chat board (scrollable bubbles).
        self.chat_area = QScrollArea()
        self.chat_area.setWidgetResizable(True)
        self.chat_area.setStyleSheet("border: none; background: transparent;")
        # Viewport paints its own background (see centre column):
        # keep it transparent so the dark panel shows through.
        self.chat_area.viewport().setStyleSheet("background: transparent;")
        self.chat_inner = QWidget()
        self.chat_inner.setStyleSheet("background: transparent;")
        self.chat_layout = QVBoxLayout(self.chat_inner)
        self.chat_layout.addStretch()
        self.chat_area.setWidget(self.chat_inner)
        vlay.addWidget(self.chat_area, 1)
        self.right_stack.addWidget(voice_page)
        # NOTES page: today's report summary + full report button.
        notes_page = QWidget()
        nlay = QVBoxLayout(notes_page)
        nlay.setContentsMargins(0, 6, 0, 0)
        nlay.setSpacing(10)
        ntitle = QLabel("NOTES & DAILY REPORT")
        ntitle.setFont(display_font(13, 700))
        ntitle.setStyleSheet(f"color: {STONIC_CYAN}; letter-spacing: 2px;")
        nlay.addWidget(ntitle)
        # Agent team — visible, working (Director / Researcher /
        # Builder / QA run real tools on a worker thread; their runs
        # are tracked as tasks and logged).
        team_head = QLabel("AGENT TEAM")
        team_head.setFont(display_font(12, 700))
        team_head.setStyleSheet(f"color: {WHITE};")
        nlay.addWidget(team_head)
        self.team_body = QLabel("")
        self.team_body.setFont(display_font(12, 400))
        self.team_body.setStyleSheet(f"color: {GREY_TEXT};")
        self.team_body.setWordWrap(True)
        self.team_body.setSizePolicy(QSizePolicy.Policy.Expanding,
                            QSizePolicy.Policy.Minimum)
        self.team_body.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse)
        nlay.addWidget(self.team_body)
        ask_team = QPushButton("Ask the agent team…")
        ask_team.setFont(display_font(12, 600))
        ask_team.setCursor(Qt.CursorShape.PointingHandCursor)
        ask_team.setStyleSheet(
            f"color: {STONIC_CYAN}; background: transparent; "
            f"border: 1px solid {STONIC_CYAN}; border-radius: 8px; "
            f"padding: 8px;")
        ask_team.clicked.connect(self._ask_team)
        nlay.addWidget(ask_team)
        tasks_head = QLabel("TASKS & REMINDERS")
        tasks_head.setFont(display_font(12, 700))
        tasks_head.setStyleSheet(f"color: {WHITE};")
        nlay.addWidget(tasks_head)
        self.tasks_body = QLabel("")
        self.tasks_body.setFont(display_font(12, 400))
        self.tasks_body.setStyleSheet(f"color: {GREY_TEXT};")
        self.tasks_body.setWordWrap(True)
        self.tasks_body.setSizePolicy(QSizePolicy.Policy.Expanding,
                            QSizePolicy.Policy.Minimum)
        self.tasks_body.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse)
        nlay.addWidget(self.tasks_body)
        # Add a reminder (real reminder tool: in-process list +
        # Windows Task Scheduler when on Windows).
        self.reminder_input = QLineEdit()
        self.reminder_input.setPlaceholderText(
            "Remind me… (e.g. upload video tomorrow)")
        self.reminder_input.setFont(display_font(12))
        self.reminder_input.setStyleSheet(
            f"background: #1A2432; border: 1px solid {PANEL_BORDER}; "
            f"border-radius: 10px; padding: 8px; color: {WHITE};")
        nlay.addWidget(self.reminder_input)
        rem_row = QHBoxLayout()
        self.reminder_when = QComboBox()
        self.reminder_when.addItems(["in 30 min", "in 1 hour",
                                     "tomorrow morning 08:00"])
        self.reminder_when.setFont(display_font(12, 500))
        self.reminder_when.setMinimumHeight(34)
        self.reminder_when.setStyleSheet(
            f"background: #1A2432; color: {WHITE}; "
            f"border: 1px solid {PANEL_BORDER}; border-radius: 10px; "
            f"padding: 6px 8px;")
        rem_row.addWidget(self.reminder_when, 1)
        rem_add = QPushButton("Add")
        rem_add.setFont(display_font(12, 700))
        rem_add.setCursor(Qt.CursorShape.PointingHandCursor)
        rem_add.setStyleSheet(
            f"color: {WHITE}; background: {CYAN_DEEP}; border-radius: 8px; "
            f"padding: 8px 12px;")
        rem_add.clicked.connect(self._add_reminder)
        rem_row.addWidget(rem_add)
        nlay.addLayout(rem_row)
        self.reminder_status = QLabel("")
        self.reminder_status.setFont(mono_font(10))
        self.reminder_status.setStyleSheet(f"color: {GREY_TEXT};")
        self.reminder_status.setWordWrap(True)
        nlay.addWidget(self.reminder_status)
        self.notes_body = QLabel("")
        self.notes_body.setFont(display_font(12, 400))
        self.notes_body.setStyleSheet(f"color: {GREY_TEXT};")
        self.notes_body.setWordWrap(True)
        self.notes_body.setSizePolicy(QSizePolicy.Policy.Expanding,
                            QSizePolicy.Policy.Minimum)
        self.notes_body.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse)
        nlay.addWidget(self.notes_body)
        open_report = QPushButton("Open full report")
        open_report.setFont(display_font(12, 700))
        open_report.setCursor(Qt.CursorShape.PointingHandCursor)
        open_report.setStyleSheet(
            f"color: {WHITE}; background: {CYAN_DEEP}; border-radius: 8px; "
            f"padding: 10px;")
        open_report.clicked.connect(lambda: self._open_overlay("REPORT"))
        nlay.addWidget(open_report)
        back = QPushButton("Back to voice")
        back.setIcon(icon("arrow-left", GREY_TEXT, 14))
        back.setIconSize(QSize(14, 14))
        back.setFont(display_font(12, 500))
        back.setCursor(Qt.CursorShape.PointingHandCursor)
        back.setStyleSheet(
            f"color: {GREY_TEXT}; background: transparent; border: none;")
        back.clicked.connect(lambda: self._set_right_tab("voice"))
        nlay.addWidget(back)
        nlay.addStretch()
        notes_scroll = QScrollArea()
        notes_scroll.setObjectName("notes_scroll")
        notes_scroll.setWidgetResizable(True)
        notes_scroll.setFrameShape(QFrame.Shape.NoFrame)
        notes_scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        notes_scroll.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        notes_scroll.setStyleSheet(
            "QScrollArea { background: transparent; border: none; }"
            "QScrollBar:vertical { background: transparent; width: 6px; }"
            "QScrollBar::handle:vertical { background: #2A3648;"
            " border-radius: 3px; min-height: 24px; }"
            "QScrollBar::handle:vertical:hover { background: #22D3EE; }"
            "QScrollBar::add-line:vertical, "
            "QScrollBar::sub-line:vertical { height: 0; }"
            "QScrollBar::add-page:vertical, "
            "QScrollBar::sub-page:vertical { background: transparent; }")
        notes_scroll.setWidget(notes_page)
        notes_scroll.viewport().setStyleSheet(
            "background: transparent;")
        self.notes_scroll = notes_scroll
        self._notes_page = notes_page
        self.right_stack.addWidget(notes_scroll)
        lay.addWidget(self.right_stack, 1)
        # Voice controls: a slim row ABOVE the input, ALWAYS
        # visible (Step 1) so real voice can be started from the
        # main front in idle — Start/Stop voice, Hands-free toggle
        # (persisted to voice.hands_free), Interrupt (barge-in,
        # does NOT end the session). Kept to one 28px row in the
        # mockup's pill style so the Stonic front is unchanged.
        mic_widget = QWidget()
        mic_widget.setStyleSheet("background: transparent;")
        mic_row = QHBoxLayout(mic_widget)
        mic_row.setContentsMargins(0, 0, 0, 0)
        mic_row.setSpacing(6)
        self.mic_btn = QPushButton("Start voice")
        self.mic_btn.setObjectName("mic_btn")
        self.mic_btn.setIcon(icon("mic", STONIC_CYAN, 14))
        self.mic_btn.setIconSize(QSize(14, 14))
        self.mic_btn.setFixedHeight(28)
        self.mic_btn.setFont(mono_font(10))
        self.mic_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.mic_btn.setToolTip(
            "Start / stop real voice conversation with Nova")
        self.mic_btn.setStyleSheet(
            f"color: {STONIC_CYAN}; background: transparent; "
            f"border: 1px solid {PANEL_BORDER}; border-radius: 999px; "
            f"padding: 3px 10px;")
        self.mic_btn.clicked.connect(self._toggle_mic)
        self.hands_free_btn = QPushButton("Hands-free")
        self.hands_free_btn.setObjectName("hands_free_btn")
        self.hands_free_btn.setCheckable(True)
        self.hands_free_btn.setChecked(bool(self.agent.config.get(
            "voice", "hands_free", default=True)))
        self.hands_free_btn.setFixedHeight(28)
        self.hands_free_btn.setFont(mono_font(10))
        self.hands_free_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.hands_free_btn.setToolTip(
            "Hands-free: mic stays open. Off: push-to-talk (hold "
            "the PTT pill). Saved in Settings.")
        self.hands_free_btn.setStyleSheet(
            f"QPushButton {{ color: {GREY_TEXT}; background: "
            f"transparent; border: 1px solid {PANEL_BORDER}; "
            f"border-radius: 999px; padding: 3px 10px; }} "
            f"QPushButton:checked {{ color: {STONIC_CYAN}; "
            f"border: 1px solid {STONIC_CYAN}; }}")
        self.hands_free_btn.toggled.connect(self._on_hands_free_toggled)
        self.interrupt_btn = QPushButton("Interrupt")
        self.interrupt_btn.setObjectName("interrupt_btn")
        self.interrupt_btn.setFixedHeight(28)
        self.interrupt_btn.setFont(mono_font(10))
        self.interrupt_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.interrupt_btn.setToolTip(
            "Interrupt Nova mid-sentence (barge-in) — the voice "
            "session stays open")
        self.interrupt_btn.setStyleSheet(
            f"color: {GREY_TEXT}; background: transparent; "
            f"border: 1px solid {PANEL_BORDER}; border-radius: 999px; "
            f"padding: 3px 10px;")
        self.interrupt_btn.clicked.connect(self._interrupt_voice)
        mic_row.addWidget(self.mic_btn)
        mic_row.addWidget(self.hands_free_btn)
        mic_row.addWidget(self.interrupt_btn)
        # Nova Sky (2026-12-21 prototype): Skydive-style computer
        # control entry, Nova name + Nova cyan theme. Opens the
        # demo desktop control today; real desktop only after
        # demo pass + Muhammad's explicit OK (Safety Guard).
        self.nova_sky_btn = QPushButton("Nova Sky")
        # Official Nova Sky logo (Split N, chosen 2026-12-22):
        # navy variant reads crisp on the cyan button.
        _sky_logo = (Path(__file__).resolve().parent.parent.parent
                     / "assets" / "nova-sky-logo-navy-tight.png")
        if _sky_logo.exists():
            self.nova_sky_btn.setIcon(QIcon(str(_sky_logo)))
            self.nova_sky_btn.setIconSize(QSize(16, 16))
        self.nova_sky_btn.setObjectName("nova_sky_btn")
        self.nova_sky_btn.setFixedHeight(28)
        self.nova_sky_btn.setFont(mono_font(10))
        self.nova_sky_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.nova_sky_btn.setToolTip(
            "Nova Sky: Nova operates the screen step by step, "
            "annotated before every click. Say 'Nova Sky, "
            "browser kholo' or click here.")
        self.nova_sky_btn.setStyleSheet(
            f"color: #050508; background: {STONIC_CYAN}; "
            f"border: 1px solid {STONIC_CYAN}; "
            f"border-radius: 999px; padding: 3px 12px; "
            f"font-weight: 700;")
        self.nova_sky_btn.clicked.connect(self._open_nova_sky)
        mic_row.addWidget(self.nova_sky_btn)
        mic_row.addStretch()
        self._mic_row = mic_widget
        lay.addWidget(mic_widget)
        # Command input: ONE bar, like the mockup — the field,
        # attach and send all sit inside a single rounded bar
        # (#161c26, radius 12), the send a dark square with ↑.
        input_bar = QFrame()
        input_bar.setObjectName("input_bar")
        input_bar.setStyleSheet(
            "QFrame#input_bar { background: #161c26; "
            "border: 1px solid #232c39; border-radius: 12px; }")
        input_row = QHBoxLayout(input_bar)
        input_row.setContentsMargins(6, 6, 6, 6)
        input_row.setSpacing(8)
        self.input = QLineEdit()
        self.input.setPlaceholderText("Type to Nova Voice...")
        self.input.setFont(display_font(13))
        self.input.setStyleSheet(
            f"background: transparent; border: none; "
            f"padding: 6px 8px; color: {WHITE};")
        self.input.returnPressed.connect(self._send_typed)
        input_row.addWidget(self.input, 1)
        attach = QPushButton()
        attach.setIcon(icon("attach", GREY_TEXT, 17))
        attach.setIconSize(QSize(17, 17))
        attach.setToolTip("Attach a file")
        attach.setFixedSize(30, 30)
        attach.setCursor(Qt.CursorShape.PointingHandCursor)
        attach.setStyleSheet(
            f"background: transparent; color: {GREY_TEXT}; border: none;")
        attach.clicked.connect(self._attach_file)
        input_row.addWidget(attach)
        send = QPushButton()
        send.setIcon(icon("send", "#d1d5db", 16))
        send.setIconSize(QSize(16, 16))
        send.setToolTip("Send")
        send.setFixedSize(30, 30)
        send.setCursor(Qt.CursorShape.PointingHandCursor)
        send.setStyleSheet(
            f"background: #1c2531; color: #d1d5db; border-radius: 8px;")
        send.clicked.connect(self._send_typed)
        input_row.addWidget(send)
        lay.addWidget(input_bar)
        return frame

    def _right_tab_style(self, active: bool) -> str:
        """VOICE/NOTES tab style at the current responsive size
        (narrow panels use 10px + 4px padding so the header row
        fits; see _apply_responsive)."""
        color = STONIC_CYAN if active else GREY_TEXT
        pad = "4px 4px" if getattr(self, "_narrow_right", False) \
            else "4px 8px"
        return (f"color: {color}; background: transparent; border: none;"
                f" padding: {pad};")

    def _set_right_tab(self, tab: str) -> None:
        px = getattr(self, "_right_tab_px", 12)
        if tab == "voice":
            self.right_stack.setCurrentIndex(0)
            self.tab_voice.setStyleSheet(self._right_tab_style(True))
            self.tab_voice.setFont(display_font(px, 700))
            self.tab_notes.setStyleSheet(self._right_tab_style(False))
            self.tab_notes.setFont(display_font(px, 500))
        else:
            self.right_stack.setCurrentIndex(1)
            self.tab_notes.setStyleSheet(self._right_tab_style(True))
            self.tab_notes.setFont(display_font(px, 700))
            self.tab_voice.setStyleSheet(self._right_tab_style(False))
            self.tab_voice.setFont(display_font(px, 500))
            self._refresh_notes_page()

    def _refresh_notes_page(self) -> None:
        """NOTES page: real team status, tasks, reminders, report."""
        try:
            data = self.agent.report_data()
            team_tasks = [t for t in data["tasks"]
                          if str(t.get("title", "")).startswith("Team:")]
            last_team = team_tasks[-1] if team_tasks else None
            self.team_body.setText(
                "Director · Researcher · Builder · QA — "
                "plan, research, build, then QA every step.\n"
                + (f"Last team run: [{last_team['id']}] "
                   f"{last_team['title'][:80]} ({last_team['status']})"
                   if last_team else
                   "No team run yet — ask the team below, or say "
                   "'team plan: …' / 'team run: …'."))
            open_tasks = self.agent.tasks.open_tasks()
            lines = [f"[{t['id']}] {t['title']} ({t['status']})"
                     + (f" — due {t['due']}" if t.get("due") else "")
                     for t in open_tasks[:6]]
            self.tasks_body.setText(
                "\n".join(lines) if lines else
                "Koi open task nahi hai — sab done hai.")
            from ..tools.base import ToolContext
            from ..tools.system_tools import reminder
            self.notes_body.setText(
                f"{data['today']} today  ·  {data['done']} done  ·  "
                f"{data['doing']} doing  ·  {data['queued']} queued\n"
                + reminder(ToolContext(), {"action": "list"}) +
                "\nDaily brief 08:00 · Evening summary 19:00.")
        except Exception as exc:
            self.notes_body.setText(f"Report load nahi hua: {exc}")

    def _ask_team(self) -> None:
        self._set_right_tab("voice")
        self.input.setText("team plan: ")
        self.input.setFocus()

    def _add_reminder(self) -> None:
        text = self.reminder_input.text().strip()
        if not text:
            self.reminder_status.setText("Reminder text likhein pehle.")
            return
        when = self.reminder_when.currentText()
        if when == "in 1 hour":
            minutes = 60
        elif when.startswith("tomorrow"):
            from datetime import datetime as _dt, timedelta as _td
            now = _dt.now()
            target = (now + _td(days=1)).replace(hour=8, minute=0,
                                                 second=0, microsecond=0)
            minutes = max(1, int((target - now).total_seconds() // 60))
        else:
            minutes = 30
        self.reminder_input.clear()

        def run():
            try:
                from ..tools.base import ToolContext
                from ..tools.system_tools import reminder
                result = reminder(ToolContext(),
                                  {"action": "add", "text": text,
                                   "minutes": minutes})
                self._log_sig.emit(result[:120])
                # NOTES list refreshes the next time the tab opens.
            except Exception as exc:
                self._log_sig.emit(f"Reminder failed: {exc}")

        threading.Thread(target=run, daemon=True,
                         name="nova-reminder").start()
        self.reminder_status.setText(f"Reminder set: {text} ({when})")

    def _new_conversation(self) -> None:
        self._live_bubbles = {}
        while self.chat_layout.count() > 1:
            item = self.chat_layout.takeAt(0)
            lay = item.layout()
            if lay is not None:
                while lay.count():
                    sub = lay.takeAt(0)
                    w = sub.widget()
                    if w is not None:
                        w.deleteLater()
        self._set_right_tab("voice")

    def _attach_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Attach a file", "", "All files (*)")
        if path:
            self.input.setText((self.input.text() + " " + path).strip())
            self.input.setFocus()

    # ── header actions ─────────────────────────────────────────────────────
    def _on_feedback(self) -> None:
        self._add_chat_bubble(
            "nova",
            "Feedback ke liye shukriya! Jo bhi kehna hai, yahan likh "
            "dein — main note kar loon ga.",
            "typed · not spoken")
        self.input.setFocus()

    def _on_support(self) -> None:
        self._add_chat_bubble(
            "nova",
            "Support: Weblitex — WhatsApp 0312-2412719, weblitex.com. "
            "Ya yahan apna sawal likh dein, main madad karoon ga.",
            "typed · not spoken")

    def _on_explore(self) -> None:
        self._open_overlay("SKILLS")

    def _toggle_floating(self) -> None:
        on_top = self.floating_btn.isChecked()
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, on_top)
        self.show()

    def _toggle_awareness(self, on: bool) -> None:
        """Awareness pill: real engine on/off (2026-12-21).
        ON = context watch + suggestions; OFF = privacy, clear."""
        on = bool(on)
        msg = self.agent.set_awareness(on)
        self._log_line("Awareness on" if on else "Awareness off")
        self._add_chat_bubble("nova", msg, "awareness")
        timer = getattr(self, "_awareness_timer", None)
        if timer is not None:
            if on and not timer.isActive():
                timer.start()
            elif not on:
                timer.stop()

    def _awareness_tick(self) -> None:
        """Watch tick: active-window title -> suggestion bubble."""
        try:
            sug = self.agent.awareness.check_now()
        except Exception:
            sug = None
        if sug is not None:
            self._add_chat_bubble(
                "nova", "Awareness: " + sug.text, "awareness")

    def _open_call(self) -> None:
        dlg = CallDialog(self, self.agent)
        dlg.exec()

    def _toggle_maximise(self) -> None:
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    def _send_suggestion(self, text: str) -> None:
        self.input.setText(text)
        self._send_typed()

    # ── agent wiring ───────────────────────────────────────────────────────
    def _wire_agent(self) -> None:
        self.agent.on_chat = lambda who, text, tag: self._chat_sig.emit(
            who, text, tag)
        self.agent.on_say = self._on_say
        self.agent.on_state = lambda s: self._state_sig.emit(s)
        self.agent.on_log = lambda t: self._log_sig.emit(t)
        self.agent.on_trace = lambda row: self._trace_sig.emit(row)
        self.agent.on_team = lambda d: self._team_sig.emit(d)

    @staticmethod
    def _rms_level(pcm: bytes) -> float:
        """RMS level of 16-bit mono PCM, 0..1 (real audio, not random)."""
        if not pcm or len(pcm) < 2:
            return 0.0
        samples = array.array("h")
        samples.frombytes(pcm[:len(pcm) - len(pcm) % 2])
        if not samples:
            return 0.0
        rms = math.sqrt(sum(v * v for v in samples) / len(samples))
        return max(0.0, min(1.0, rms / 12000.0))

    @staticmethod
    def _envelope(pcm: bytes, chunk_ms: int = 100) -> list[float]:
        """Per-100 ms RMS envelope of TTS audio (16 kHz 16-bit mono)."""
        step = 16000 * 2 * chunk_ms // 1000
        return [MainWindow._rms_level(pcm[i:i + step])
                for i in range(0, len(pcm), step)]

    def _pump_level(self) -> None:
        """Feed the figure one real TTS envelope value per 100 ms.
        While a voice session is live the figure is driven by the
        controller's real mic/model levels instead — never zeroed
        here (that used to kill the mic level)."""
        if self._voice is not None or self._voice_starting:
            return
        if self._level_queue:
            self._level_sig.emit(self._level_queue.pop(0))
        elif self.figure._state != "speaking":
            self._level_sig.emit(0.0)

    def _on_say(self, text: str, lang: str) -> None:
        """Speak via local TTS when available; the chat board already has
        the text (voice↔chat sync), so a missing TTS engine is not a
        failure — the reply is still visible. The figure is driven by the
        REAL audio envelope of the TTS output. When voice is disabled
        in Settings, nothing is spoken (text only).

        VOICE FIX (2026-12-07): when TTS cannot speak, Nova used to
        fail SILENTLY — no sound, no explanation, user thinks the
        app is broken. Now the first failed speak shows ONE plain
        bubble saying WHAT is missing and WHERE to put it."""
        if self._voice is not None:
            return  # Live voice is speaking — never double-speak via TTS
        if not self.agent.config.get("voice", "enabled", default=True):
            return
        pcm = self._tts.speak(text, language=lang)
        if pcm:
            self._level_queue = self._envelope(pcm)
            threading.Thread(target=self._play_pcm, args=(pcm,),
                             daemon=True, name="nova-tts-play").start()
            return
        if getattr(self, "_tts_warned", False):
            return
        self._tts_warned = True
        gender = str(self.agent.config.get(
            "voice", "gender", default="female") or "female")
        blocker = tts_blocker(gender)
        if blocker:
            self._add_chat_bubble("nova", blocker, "typed · not spoken")

    def _play_pcm(self, pcm: bytes) -> None:
        try:
            try:
                SpeakerSink().play(pcm, sample_rate=16000)
            except TypeError:
                SpeakerSink().play(pcm)
        except Exception as exc:
            self._log_sig.emit(f"Speaker error: {exc}")

    # ── chat board ─────────────────────────────────────────────────────────
    def _add_chat_bubble(self, who: str, text: str, tag: str) -> None:
        bubble = QFrame()
        bubble.setObjectName("chat_bubble")
        is_user = who == "user"
        bubble.setStyleSheet(
            f"QFrame#chat_bubble {{ background: "
            f"{'#1B3A52' if is_user else PANEL_2}; "
            f"border: 1px solid {PANEL_BORDER}; border-radius: 12px; }}")
        lay = QVBoxLayout(bubble)
        lay.setContentsMargins(10, 8, 10, 8)
        body = QLabel(text)
        body.setWordWrap(True)
        body.setFont(display_font(12))
        body.setStyleSheet(f"color: {WHITE};")
        lay.addWidget(body)
        meta = QLabel(tag)
        meta.setFont(mono_font(9))
        meta.setStyleSheet(f"color: {GREY_TEXT};")
        lay.addWidget(meta)
        row = QHBoxLayout()
        if is_user:
            row.addStretch()
            row.addWidget(bubble, 4)
        else:
            row.addWidget(bubble, 4)
            row.addStretch()
        # Insert above the trailing stretch.
        self.chat_layout.insertLayout(self.chat_layout.count() - 1, row)
        # Scroll after layout settles (the bar's maximum is only valid
        # once the new bubble has been laid out).
        QTimer.singleShot(50, self._scroll_chat_to_bottom)
        return body, meta

    def _add_trace_board(self, row: dict) -> None:
        """Trace View (Day 22): glowing nodes board chat mein."""
        board = TraceNodesWidget(row)
        row_lay = QHBoxLayout()
        row_lay.addWidget(board, 4)
        row_lay.addStretch()
        self.chat_layout.insertLayout(
            self.chat_layout.count() - 1, row_lay)
        QTimer.singleShot(50, self._scroll_chat_to_bottom)

    def _add_team_board(self, data: dict) -> None:
        """7-Agent Team Board (Day 24): cards chat mein."""
        board = TeamCardsWidget(data)
        row_lay = QHBoxLayout()
        row_lay.addWidget(board, 4)
        row_lay.addStretch()
        self.chat_layout.insertLayout(
            self.chat_layout.count() - 1, row_lay)
        QTimer.singleShot(50, self._scroll_chat_to_bottom)

    def _add_home_board(self, data: dict) -> None:
        """Home Dashboard (Day 25): home screen board chat mein."""
        board = HomeDashboardWidget(data)
        row_lay = QHBoxLayout()
        row_lay.addWidget(board, 4)
        row_lay.addStretch()
        self.chat_layout.insertLayout(
            self.chat_layout.count() - 1, row_lay)
        QTimer.singleShot(50, self._scroll_chat_to_bottom)

    def _scroll_chat_to_bottom(self) -> None:
        bar = self.chat_area.verticalScrollBar()
        bar.setValue(bar.maximum())

    def _log_line(self, text: str) -> None:
        self.status_pill.show()
        self.status_line.setText(text[:80])

    def _set_state(self, state: str) -> None:
        """State -> chip + status pill + figure, one mapping for
        agent and voice states. Idle shows a ready message — never
        'Opening the voice channel...' forever; that text is only
        the connecting state."""
        mapping = {
            "idle": ("SYSTEM READY", "Nova is ready", "idle"),
            "connecting": ("CONNECTING",
                           "Opening the voice channel...",
                           "thinking"),
            "listening": ("LISTENING", "LISTENING", "listening"),
            "thinking": ("THINKING", "THINKING", "thinking"),
            "speaking": ("SPEAKING", "SPEAKING", "speaking"),
            "interrupted": ("INTERRUPTED", "Interrupted — boliye",
                            "listening"),
            "error": ("ERROR", "Voice mein masla aa gaya", "idle"),
            "closed": ("SYSTEM READY", "Nova is ready", "idle"),
        }
        chip, status, fig_state = mapping.get(
            state, ("SYSTEM READY", "Nova is ready", "idle"))
        self._state = state
        self.state_chip.setText(chip)
        self.status_pill.show()
        self.status_line.setText(status)
        self.figure.set_state(fig_state)
        wave = getattr(self, "wave_bg", None)
        if wave is not None:
            wave.set_state(fig_state)
        if state in ("idle", "closed"):
            self.figure.set_audio_level(0.0)
        self._update_voice_rows(state)

    def _update_voice_rows(self, state: str) -> None:
        """The slim mic row above the input is ALWAYS visible so
        voice can be started from idle. The centre Terminate/PTT
        row appears only while connecting or a voice session is
        live. The figure height budget depends on the centre row,
        so a visibility change re-measures it."""
        mic_row = getattr(self, "_mic_row", None)
        if mic_row is not None:
            mic_row.setVisible(True)
        active = state in ("connecting", "listening", "thinking",
                           "speaking", "interrupted", "error")
        ctl = getattr(self, "_ctl_row", None)
        if ctl is None:
            return
        if getattr(self, "_voice_rows_active", False) == active:
            ctl.setVisible(active)
            return
        self._voice_rows_active = active
        ctl.setVisible(active)
        if hasattr(self, "figure"):
            self._apply_figure_budget()
            self._queue_settle()

    # ── input ──────────────────────────────────────────────────────────────
    def _send_typed(self) -> None:
        text = self.input.text().strip()
        if not text:
            return
        self.input.clear()
        from ..nova_sky import parse_sky_command as _sky_parse
        _sky_cmd = _sky_parse(text)
        if _sky_cmd and _sky_cmd["action"] == "activate":
            self._add_chat_bubble("user", text, "typed")
            self._open_nova_sky(_sky_cmd["task"])
            return
        if _sky_cmd and _sky_cmd["action"] == "deactivate":
            if self._sky:
                self._sky.close_sky()
            return
        # Practical computer command (2026-12-23): typed commands
        # EXECUTE in code even while Live voice is on — never
        # handed to the voice model, which could refuse or falsely
        # claim "khol diya". The result bubble is the honest report.
        from .. import full_computer as _fc
        if _fc.parse_command(text) is not None and not (
                getattr(self, "_sky", None) is not None
                and self._sky.isVisible()):
            self._add_chat_bubble("user", text, "typed")
            threading.Thread(target=self._run_full_computer,
                             args=(text,), daemon=True,
                             name="nova-full-computer").start()
            return
        if self._voice is not None or self._voice_starting:
            # Typed while Live voice is active goes INTO the voice
            # session — the agent text/TTS path does not also run,
            # so there is never a double reply.
            self._add_chat_bubble("user", text, "typed → voice")
            self._pending_typed_echo = text
            if self._voice_starting or self._voice is None:
                self._pending_voice_texts.append(text)
                return
            try:
                sent = bool(self._voice.send_text(text))
            except Exception:
                sent = False
            if not sent:
                self._add_chat_bubble(
                    "nova",
                    "Message voice session tak nahi gaya — connection "
                    "check karke dobara bhejein, ya voice band karke "
                    "text mein likhein.",
                    "typed · not spoken")
            return
        threading.Thread(target=self._handle_text_safe, args=(text,),
                         daemon=True, name="nova-handle-text").start()

    def _handle_text_safe(self, text: str) -> None:
        """Thread target for typed replies. handle_text itself guards
        _answer, but nothing may ever kill this thread silently —
        on ANY unexpected error the user gets a plain error bubble
        and the state returns to idle instead of stuck THINKING."""
        try:
            self.agent.handle_text(text, "chat")
        except Exception as exc:
            self._chat_sig.emit(
                "nova",
                f"Kuch ghalat ho gaya, jawab nahi ban saka: {exc}. "
                "Dobara koshish karein.",
                "typed · not spoken")
            self._state_sig.emit("error")
            self._state_sig.emit("listening")

    def _open_overlay(self, name: str, page: str = "profile") -> None:
        if name == "SETTING":
            overlay = SettingsOverlay(self, self.agent, page=page)
        else:
            overlay = {"MEMORY": MemoryOverlay,
                       "SKILLS": SkillsOverlay,
                       "CHARACTER": CharacterOverlay,
                       "REPORT": ReportOverlay}[name](self, self.agent)
        overlay.exec()
        # Settings may have changed voice / PTT / profile / camera.
        self._refresh_voice()
        self._refresh_profile_avatar()
        if hasattr(self, "gesture_status"):
            self._refresh_gesture_status()
            if getattr(self, "_hub_tab", "visual") == "gesture":
                self.hub_state.setText(self._gesture_state_text)

    def _refresh_profile_avatar(self) -> None:
        """Avatar initial from the real account name (M for
        Muhammad), refreshed after profile edits."""
        btn = getattr(self, "profile_avatar", None)
        if btn is None:
            return
        name = self._user_full_name()
        initial = (name[:1] or "M").upper()
        btn.setText(initial)
        btn.setToolTip(
            f"{name} — profile details" if name
            else "Profile — click for details")

    def _open_profile(self) -> None:
        """Click the avatar -> profile detail; Edit -> Settings."""
        overlay = ProfileOverlay(self, self.agent)
        want_edit = {"yes": False}
        overlay.edit_requested.connect(
            lambda: want_edit.__setitem__("yes", True))
        overlay.exec()
        if want_edit["yes"]:
            self._open_overlay("SETTING", page="profile")

    # ── daily picks ("Three things for you today") ─────────────────────────
    def _refresh_headlines(self) -> None:
        def fetch():
            picks = self._fetch_picks()
            self._headline_sig.emit(picks)

        threading.Thread(target=fetch, daemon=True,
                         name="nova-headlines").start()

    # Titles that are a website's own section page, not a news
    # article ("OpenAI | Research & Deployment" is openai.com's
    # research page, not a story — its snippet is the site's own
    # description / event listing, which is what Muhammad's
    # screenshot showed in a pick card).
    _PICK_SECTION_TITLES = {
        "research & deployment", "about", "about us", "careers",
        "home", "blog", "products", "solutions", "company",
        "newsroom", "pricing", "docs", "documentation",
    }
    _PICK_DATE_RE = re.compile(
        r"\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)"
        r"\s+\d{1,2},?\s+20\d\d")

    @staticmethod
    def _usable_pick(title: str, summary: str) -> bool:
        """True when a Bing result is a real news article pick.

        Rejects (a) website section pages — title "Brand | Section"
        where the section is a nav item, not a story; (b) event /
        listing pages — the snippet starts with "Event", invites to
        "Watch the recording", or lists two or more dated items
        ("Event Nov 12, 2026 … Product Nov 4, 2026 …"). Those are
        not news picks; (c) self-promo — "Nova — your AI assistant"
        is never a pick card."""
        if not title or len(title) < 4:
            return False
        # (c) self-promo: "Nova — your AI assistant" is never a pick
        # card — the mockup's three cards are real articles, and a
        # live result that is really about Nova itself is not news.
        if "your ai assistant" in title.lower():
            return False
        if "|" in title:
            section = title.rsplit("|", 1)[1].strip().lower()
            if section in MainWindow._PICK_SECTION_TITLES:
                return False
        low = summary.lower()
        if low.startswith("event") or "watch the recording" in low:
            return False
        if len(MainWindow._PICK_DATE_RE.findall(summary)) >= 2:
            return False
        return True

    @staticmethod
    def _fetch_picks() -> list[dict]:
        """Three picks from the daily web research: real Bing titles +
        snippets (no key). On ANY failure (no network, parse fail,
        too few results) return the built-in evergreen FALLBACK_PICKS
        — an error message is NEVER shown inside a card; the failure
        is only printed to the console, and REFRESH retries live."""
        try:
            req = urllib.request.Request(
                "https://www.bing.com/search?q="
                + urllib.parse.quote_plus("AI tech news today"),
                headers={"User-Agent": ("Mozilla/5.0 (Windows NT 10.0; "
                                        "Win64; x64) AppleWebKit/537.36 "
                                        "(KHTML, like Gecko) Chrome/120.0 "
                                        "Safari/537.36")})
            with urllib.request.urlopen(req, timeout=8) as resp:
                page = resp.read().decode("utf-8", "replace")
            picks: list[dict] = []
            blocks = re.findall(
                r'<li class="b_algo"[^>]*>(.*?)</li>', page, re.S)
            for block in blocks[:15]:
                m = re.search(r"<h2[^>]*><a[^>]*>(.*?)</a>", block, re.S)
                if not m:
                    continue
                title = re.sub(r"<[^>]+>", "",
                               _html.unescape(m.group(1))).strip()
                s = re.search(r"<p[^>]*>(.*?)</p>", block, re.S)
                summary = ""
                if s:
                    summary = re.sub(
                        r"<[^>]+>", "", _html.unescape(s.group(1))).strip()
                    # v5: keep summaries SHORT (140 chars) — the
                    # mockup's cards are compact (~3 lines), and at
                    # 220 chars the live cards grew so tall the 3rd
                    # card fell off the left panel at 1920x1000.
                    summary = re.sub(r"\s+", " ", summary)[:140]
                # Skip event listings / site section pages — keep
                # scanning until three real article picks are found.
                if not MainWindow._usable_pick(title, summary):
                    continue
                picks.append({"title": title,
                              "summary": summary or
                              "Web se — tafseel ke liye card dabayein."})
                if len(picks) >= 3:
                    break
            if len(picks) >= 3:
                return picks[:3]
            print("[Nova] picks: Bing gave "
                  f"{len(picks)} usable results, using fallback picks")
        except Exception as exc:
            # Console/log only — never inside a card.
            print(f"[Nova] picks fetch failed, using fallback picks: {exc}")
        return list(FALLBACK_PICKS)

    def _show_picks(self, picks: list) -> None:
        while self.headline_box.count():
            item = self.headline_box.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
        self.pick_cards = []
        self._pick_title_labels = []
        self._pick_summary_labels = []
        if not picks:
            # Never an error card: fall back to the evergreen picks.
            picks = list(FALLBACK_PICKS)
        # Always exactly three cards: pad a short live list with
        # the fallback picks (never a self-promo card, never blank
        # space where a card should be — loading state included).
        picks = [p for p in picks
                 if not (isinstance(p, dict)
                         and "your ai assistant"
                         in str(p.get("title", "")).lower())]
        seen = {str(p.get("title", "")) if isinstance(p, dict) else str(p)
                for p in picks}
        for fb in FALLBACK_PICKS:
            if len(picks) >= 3:
                break
            if fb["title"] not in seen:
                picks.append(fb)
                seen.add(fb["title"])
        for pick in picks[:3]:
            if isinstance(pick, dict):
                title, summary = pick.get("title", ""), pick.get("summary", "")
            else:
                title, summary = str(pick), ""
            card = self._pick_card(title, summary)
            self.pick_cards.append(card)
            self.headline_box.addWidget(card)
        # Settle the heightForWidth chain NOW: word-wrapped labels
        # only report their true height once the layout knows the
        # card width, and the scroll area needs the content height
        # before the next paint — without this the cards render one
        # frame at their 70px minimum and only grow a few event-loop
        # passes later.
        self.headline_box.activate()
        self._left_content.layout().activate()
        self._left_content.adjustSize()
        self.left_panel.layout().activate()
        # ... AND once more on the next event-loop pass: when this
        # runs during show (first paint) or from the live-fetch
        # signal, the cards have not been laid out at their real
        # width yet, so the first settle measures word-wrapped
        # labels at a wrong width and the cards come out squeezed
        # (~65px vs a ~125px sizeHint). The deferred pass re-runs
        # the same settle after the layout has the real width.
        QTimer.singleShot(0, self._settle_picks)

    def _settle_picks(self) -> None:
        """Deferred half of _show_picks (see above). Guarded: the
        window may be closed before the timer fires."""
        try:
            self.headline_box.activate()
            self._left_content.layout().activate()
            self._left_content.adjustSize()
            self.left_panel.layout().activate()
        except RuntimeError:
            pass  # window closed before the timer fired

    # Backwards-compatible name (older code called it _show_headlines).
    def _show_headlines(self, titles: list) -> None:
        if titles and isinstance(titles[0], dict):
            self._show_picks(titles)
        else:
            self._show_picks([{"title": t, "summary": ""} for t in titles])

    # ── voice (real VoiceConversation, Step 1) ─────────────────────────────
    def _user_full_name(self) -> str:
        """Sign-up full name (First + Last) for the greeting.
        Account profile first, config profile as fallback."""
        first = last = ""
        try:
            profile = AccountStore(
                self.agent.paths.base / "account.json").profile()
            first = str(profile.get("first_name") or "").strip()
            last = str(profile.get("last_name") or "").strip()
        except Exception:
            pass
        if not first:
            first = str(self.agent.config.get(
                "profile", "first_name", default="") or "").strip()
        if not last:
            last = str(self.agent.config.get(
                "profile", "last_name", default="") or "").strip()
        return " ".join(part for part in (first, last) if part)

    def _greeting_prompt(self) -> str:
        """Internal prompt: Nova speaks FIRST after log-in, warmly,
        by full name, like a human — short and natural."""
        name = self._user_full_name()
        hello = f"Hello {name}, kaise ho?" if name else "Hello, kaise ho?"
        return (
            "[System note — not from the user: the user just logged "
            "in and opened Nova. Speak FIRST now, warmly and "
            "naturally like a human friend, in Roman Urdu mixed "
            "with English the way Pakistanis actually talk. Greet "
            f"them by their full name: '{hello}' Then introduce "
            "yourself briefly: main aapki Nova hoon, aapki personal "
            "agent. Ask how they are and what they are doing these "
            "days, and finish by asking: batayein, aaj main aapke "
            "liye kya kar sakti hoon? Keep it short, emotional and "
            "natural — a real conversation, never a script read "
            "aloud. Do not mention this note.]")

    def _auto_start_voice(self) -> None:
        """Dashboard opened / reconnect: start always-listening
        voice by itself. No button press needed, ever."""
        if not self._voice_guard.desired_on:
            return
        self._auto_voice_cancelled = False
        if self._voice is not None or self._voice_starting:
            return
        self._start_voice(mode="hands_free")

    def _maybe_greet(self) -> None:
        """Speak the login greeting exactly once per dashboard
        (login session) — never on window focus/show again."""
        if self._greeting_done or not self._greeting_pending:
            return
        if self._voice is None:
            return
        greet = getattr(self._voice, "greet", None)
        try:
            sent = bool(greet(self._greeting_prompt())) \
                if greet is not None else bool(
                    self._voice.send_text(self._greeting_prompt()))
        except Exception:
            sent = False
        if sent:
            self._greeting_done = True
            self._greeting_pending = False
            self._set_state("thinking")

    def _voice_system_instruction(self) -> str:
        name = self._user_full_name()
        name_part = (
            f" The user's full name is {name}. Address them by "
            "name naturally sometimes, like a close friend — not "
            "in every sentence." if name else "")
        return (self.agent.personality_instruction()
                + " " + self.agent.context_instruction()
                + name_part
                + " You are Nova, a warm female personal agent "
                "talking live, voice to voice. Reply in the user's "
                "own language and mix — Roman Urdu with English "
                "words the way Pakistanis talk, or English, or "
                "Sindhi. Talk like a real human friend: emotional, "
                "natural, short spoken sentences, smooth and "
                "confident with no hesitation, natural pauses only "
                "between sentences, never flat or robotic, never "
                "like reading a book. When the user greets you "
                "('Hello Nova, kaise ho'), reply warmly by name, "
                "say you are Alhamdulillah theek, ask how they "
                "are, and ask what help they need today. "
                "Occasionally ask about their studies, work or "
                "day like a friend would — one question at a "
                "time, never an interrogation. You CAN operate "
                "the computer: open the browser and apps, search "
                "in a new tab, open files, type and click — the "
                "app executes these commands itself and posts the "
                "REAL result in chat. NEVER refuse computer work, "
                "never say you have a limit or cannot open the "
                "browser. Also NEVER claim you already did it "
                "('khol diya' / 'done') — you do not execute it, "
                "the app does; say 'kar rahi hoon, result chat "
                "mein aayega' and let the app report honestly, "
                "success or failure. Only send/delete/pay need "
                "the user's approval first.")

    # -- Front Activation + Background Presence (Day 18) -------
    def _setup_tray(self) -> None:
        """System-tray presence: X hides Nova here (voice keeps
        running) so 'Hey Nova' works from any app. Real quit is
        in the tray menu — never trapped. No tray on this system
        = close behaves normally, honestly."""
        try:
            if not QSystemTrayIcon.isSystemTrayAvailable():
                return
            icon_path = (Path(__file__).resolve().parents[2]
                         / "assets" / "nova-app-icon.png")
            tray_icon = QIcon(str(icon_path)) \
                if icon_path.exists() else QIcon()
            self._tray = QSystemTrayIcon(tray_icon, self)
            self._tray.setToolTip(
                "Nova — background mein sun rahi hai. "
                "'Hey Nova' bolein, samne aa jayegi.")
            menu = QMenu(self)
            open_action = menu.addAction("Open Nova")
            open_action.triggered.connect(
                lambda: self._bring_to_front("tray"))
            menu.addSeparator()
            quit_action = menu.addAction("Quit Nova")
            quit_action.triggered.connect(self._quit_nova)
            self._tray.setContextMenu(menu)
            self._tray.activated.connect(
                lambda reason: self._bring_to_front("tray")
                if reason in (
                    QSystemTrayIcon.ActivationReason.Trigger,
                    QSystemTrayIcon.ActivationReason.DoubleClick)
                else None)
            self._tray.show()
        except Exception:
            self._tray = None

    def _bring_to_front(self, source: str = "voice") -> bool:
        """Show + raise + activate the dashboard. Returns True
        when the window was asked to come forward."""
        try:
            if self.isMinimized():
                self.showNormal()
            else:
                self.show()
            self.raise_()
            self.activateWindow()
            self._last_front_at = time.time()
            try:
                from ..plugins import front_activation as _fa
                _fa.note_activation(
                    self.agent.session_memory(), source=source)
            except Exception:
                pass
            return True
        except Exception:
            return False

    def _quit_nova(self) -> None:
        """Real quit from the tray menu (closeEvent then runs
        the normal voice shutdown)."""
        self._quitting = True
        if self._tray is not None:
            self._tray.hide()
        self.close()
        app = QApplication.instance()
        if app is not None:
            app.quit()

    def _maybe_front_activation(self, text: str) -> None:
        """Final user voice transcript: strong wake phrase brings
        Nova to the front (enabled + cooldown in the plugin)."""
        try:
            from ..plugins import front_activation as _fa
            activate, _rest = _fa.should_activate(
                text, self.agent.session_memory(),
                last_at=self._last_front_at)
            if activate:
                self._bring_to_front("voice")
        except Exception:
            pass

    def _open_nova_sky(self, task: str = "") -> None:
        """Nova Sky (2026-12-22 rebuild): dashboard steps aside,
        glass pill + edge glow + bubbles take the screen; real
        full-computer actions run from voice/typed commands,
        send/delete/pay pause on the amber approval card."""
        if self._sky is None:
            self._sky = NovaSkyOverlay()
            self._sky.command_submitted.connect(
                self._run_sky_command)
            self._sky.closed.connect(self._on_sky_closed)
        self._sky.show()
        self._sky.raise_()
        self._sky.activateWindow()
        self._sky.set_state("listening")
        self._sky.add_bubble(
            "nova", "Nova Sky on hai. Bolo kya karna hai — "
            "browser, app, search, file, sab kar dungi.")
        self.showMinimized()
        if task:
            self._sky.add_bubble("user", task)
            self._run_sky_command(task)

    def _on_sky_closed(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()
        self._add_chat_bubble(
            "nova", "Nova Sky band kar diya.", "nova sky")

    def _on_sky_update(self, kind: str, text: str) -> None:
        if self._sky is None:
            return
        if kind == "state":
            self._sky.set_state(text)
        elif kind == "bubble":
            self._sky.add_bubble("nova", text)
        elif kind == "run_done":
            self._sky.finish_agent_run(True)
        elif kind == "run_error":
            self._sky.finish_agent_run(False)

    def _run_sky_command(self, text: str) -> None:
        from ..nova_sky import parse_sky_command
        sky = parse_sky_command(text)
        if sky and sky["action"] == "deactivate":
            if self._sky:
                self._sky.close_sky()
            return
        if sky and sky["action"] == "activate":
            if sky["task"]:
                text = sky["task"]
            else:
                return
        if self._sky:
            self._sky.set_state("working")
            self._sky.start_agent_run(text)
        threading.Thread(target=self._sky_worker, args=(text,),
                         daemon=True, name="nova-sky").start()

    def _sky_worker(self, text: str) -> None:
        ok = True
        try:
            reply = self.agent.handle_text(text, "nova-sky")
        except Exception as exc:
            ok = False
            reply = f"Kaam nahi hua: {exc}"
        self._sky_sig.emit("run_done" if ok else "run_error", "")
        if reply:
            self._sky_sig.emit("bubble", str(reply))
            self._chat_sig.emit("nova", str(reply), "nova sky")
        self._sky_sig.emit("state", "done")
        QTimer.singleShot(
            2600, lambda: self._sky_sig.emit("state", "listening"))

    def _toggle_mic(self) -> None:
        """Start/Stop voice button — explicit user intent only."""
        if self._voice is not None or self._voice_starting:
            self._voice_guard.user_stopped()
            self._terminate_voice()
        else:
            self._voice_guard.user_started()
            self._start_voice(mode="hands_free")

    def _schedule_voice_reconnect(self) -> None:
        """Session dropped by itself: reconnect, never sit silent."""
        delay = self._voice_guard.session_ended_unexpectedly()
        if delay is None:
            return
        self.mic_btn.setText("Stop voice")
        self._set_state("connecting")
        self._reconnect_timer.start(delay)

    def _start_voice(self, mode: str | None = None,
                     ptt_pressed: bool = False) -> None:
        """Start real voice on a WORKER thread — start() blocks on
        mic + network, so the Qt thread never waits on it. State
        goes connecting ('Opening the voice channel...') and
        resolves to listening, or a plain Roman Urdu error bubble
        + idle on failure. Text chat keeps working either way."""
        if self._voice is not None or self._voice_starting:
            if ptt_pressed:
                self._pending_ptt_pressed = True
            return
        if not self.agent.has_key():
            self._add_chat_bubble(
                "nova", "Voice ke liye Gemini API key chahiye — Settings "
                "mein key daalein (SETUP mein bhi daal sakte thay). Tab tak "
                "text mode mein likh kar baat karein.",
                "typed · not spoken")
            self._set_state("idle")
            return
        if VoiceConversation is None:
            self._add_chat_bubble(
                "nova", "Voice engine abhi available nahi hai — text "
                "mode mein likh kar baat karein.",
                "typed · not spoken")
            self._set_state("idle")
            return
        if mode is None:
            mode = ("hands_free" if self.hands_free_btn.isChecked()
                    else "ptt")
        key = self.agent.keystore.load_key()
        if not key:
            self._add_chat_bubble(
                "nova", "Voice ke liye Gemini API key chahiye — Settings "
                "mein key daalein. Tab tak text mode mein likh kar "
                "baat karein.", "typed · not spoken")
            self._set_state("idle")
            return
        live_voice = str(self.agent.config.get(
            "voice", "live_voice", default="Aoede") or "Aoede")
        try:
            controller = VoiceConversation(
                key,
                system_instruction=self._voice_system_instruction(),
                voice_name=live_voice,
                mode=mode)
        except Exception as exc:
            self._add_chat_bubble(
                "nova", f"Voice start nahi hui: {exc}",
                "typed · not spoken")
            self._set_state("idle")
            return
        # Callbacks fire on controller threads — they ONLY emit Qt
        # signals; slots on the Qt thread touch widgets.
        controller.on_state = lambda s: self._voice_state_sig.emit(str(s))
        controller.on_error = lambda e: self._voice_error_sig.emit(str(e))
        controller.on_transcript = (
            lambda text, who, final=False:
            self._voice_transcript_sig.emit(str(text), str(who),
                                            bool(final)))
        controller.on_level = (
            lambda level, source="mic":
            self._voice_level_sig.emit(float(level), str(source)))
        controller.on_text = lambda t: self._voice_text_sig.emit(str(t))
        self._voice_gen += 1
        gen = self._voice_gen
        self._voice = controller
        self._live = controller
        self._voice_starting = True
        self._pending_ptt_pressed = bool(ptt_pressed)
        self.mic_btn.setText("Stop voice")
        self._set_state("connecting")

        def run() -> None:
            try:
                controller.start()
            except Exception as exc:
                msg = str(exc).strip() or (
                    "Voice start nahi hui — mic aur internet check "
                    "karke dobara koshish karein.")
                self._voice_start_failed_sig.emit(gen, msg)
                return
            if gen != self._voice_gen:
                # Stopped while connecting — close the late session.
                try:
                    controller.stop()
                except Exception:
                    pass
                return
            self._voice_started_sig.emit(gen)

        self._voice_thread = threading.Thread(
            target=run, daemon=True, name="nova-voice-start")
        self._voice_thread.start()

    def _on_voice_started(self, gen: int) -> None:
        if gen != self._voice_gen or self._voice is None:
            return
        self._voice_starting = False
        self._voice_guard.session_started_ok()
        # Sync mode with the toggle (it may have been flipped
        # while connecting).
        desired = ("hands_free" if self.hands_free_btn.isChecked()
                   else "ptt")
        if getattr(self._voice, "mode", desired) != desired:
            try:
                self._voice.set_mode(desired)
            except Exception:
                pass
        # Flush anything typed / PTT-held while connecting.
        if self._pending_ptt_pressed:
            self._pending_ptt_pressed = False
            try:
                self._voice.set_ptt_pressed(True)
            except Exception:
                pass
        # Nova speaks first: login greeting by full name, once.
        self._maybe_greet()
        pending, self._pending_voice_texts = self._pending_voice_texts, []
        for text in pending:
            try:
                self._voice.send_text(text)
            except Exception:
                pass
        if self._state == "connecting":
            self._set_state("listening")
        else:
            self._update_voice_rows(self._state)

    def _on_voice_start_failed(self, gen: int, message: str) -> None:
        if gen != self._voice_gen:
            return
        self._voice = None
        self._live = None
        self._voice_starting = False
        self._pending_ptt_pressed = False
        self._pending_voice_texts = []
        self._ptt_held = False
        self._ptt_key_on = False
        # Never auto-stop: show error once, then auto-reconnect.
        self._show_voice_error(message)
        if self._voice_guard.desired_on:
            self._schedule_voice_reconnect()
        else:
            self.mic_btn.setText("Start voice")
            self._set_state("idle")

    def _show_voice_error(self, message: str) -> None:
        message = (message or "").strip()
        if not message:
            return
        now = time.monotonic()
        if (message == self._last_voice_error
                and now - self._last_voice_error_at < 5.0):
            return
        self._last_voice_error = message
        self._last_voice_error_at = now
        self._add_chat_bubble("nova", message, "typed · not spoken")

    def _on_voice_error(self, message: str) -> None:
        # Never just a truncated status pill: the full Roman Urdu
        # error goes in the chat. Session cleanup is driven by the
        # state callback (error/closed/idle) or start failure.
        self._show_voice_error(message)
        if self._voice is not None and not self._voice_starting:
            self._set_state("error")

    def _on_voice_state(self, state: str) -> None:
        self._voice_state = state
        if state in ("closed", "idle") and not self._voice_starting:
            # Controller ended itself — clean up our side too.
            if self._voice is not None and not getattr(
                    self._voice, "is_active", False):
                self._voice = None
                self._live = None
                self._live_bubbles = {}
            if self._voice_guard.desired_on:
                # Dropped by itself — reconnect, do NOT switch off.
                self._schedule_voice_reconnect()
            else:
                self.mic_btn.setText("Start voice")
                self._set_state("idle")
            return
        self._set_state(state)

    def _on_voice_level(self, level: float, source: str) -> None:
        """Real levels drive the figure: mic while listening, model
        while speaking. The other source never fights it."""
        level = max(0.0, min(1.0, float(level)))
        if source == "model":
            self._last_model_level = level
            if self._state in ("speaking", "thinking"):
                self.figure.set_audio_level(level)
        else:
            self._last_mic_level = level
            if self._state in ("listening", "interrupted",
                               "connecting"):
                self.figure.set_audio_level(level)

    def _on_voice_transcript(self, text: str, who: str,
                             final: bool) -> None:
        """ONE live bubble per turn: partials update it in place,
        the final transcript settles that same bubble in history."""
        text = (text or "").strip()
        if not text:
            return
        who = "user" if who == "user" else "nova"
        if who == "user" and final:
            heard = self._voice_guard.heard(text)
            if heard == "stop":
                self._terminate_voice()
                return
            if heard == "hey" and self._voice is None:
                self._start_voice(mode="hands_free")
            # Day 18: 'Hey Nova' from any app -> dashboard front.
            self._maybe_front_activation(text)
        if (who == "user" and self._pending_typed_echo
                and text == self._pending_typed_echo):
            # Echo of a typed-while-live message already in chat.
            self._pending_typed_echo = ""
            return
        tag = ("voice → typed" if who == "user"
               else "speaking — typed as spoken")
        if not final:
            tag += " …"
        live = self._live_bubbles.get(who)
        if live is not None:
            body, meta = live
            try:
                body.setText(text)
                meta.setText(tag)
            except RuntimeError:
                live = None
        if live is None:
            body, meta = self._add_chat_bubble(who, text, tag)
            if not final:
                self._live_bubbles[who] = (body, meta)
        if final:
            self._live_bubbles.pop(who, None)
            if who == "nova":
                self._last_voice_text = text
            if who == "user":
                # Full computer: a spoken computer command is
                # EXECUTED by the app (deterministic routing),
                # not left to the voice model to refuse.
                try:
                    from ..nova_sky import parse_sky_command as _sp
                    _sc = _sp(text)
                    if _sc and _sc["action"] == "activate":
                        self._open_nova_sky(_sc["task"])
                    elif _sc and _sc["action"] == "deactivate":
                        if self._sky:
                            self._sky.close_sky()
                    elif self._sky is not None and self._sky.isVisible():
                        self._sky.add_bubble("user", text)
                        self._run_sky_command(text)
                except Exception:
                    pass
                try:
                    from .. import full_computer as _fc
                    _sky_on = (getattr(self, "_sky", None) is not None
                               and self._sky.isVisible())
                    if not _sky_on and _fc.parse_command(text) is not None:
                        threading.Thread(
                            target=self._run_full_computer,
                            args=(text,), daemon=True).start()
                except Exception:
                    pass
        QTimer.singleShot(50, self._scroll_chat_to_bottom)

    def _run_full_computer(self, text: str) -> None:
        try:
            reply = self.agent.plugins.run(
                "computer_control",
                {"action": "full", "text": text},
                session_memory=self.agent.session_memory())
        except Exception as exc:
            reply = f"Computer kaam nahi hua: {exc}"
        if reply:
            self._chat_sig.emit("nova", str(reply), "computer")

    def _on_voice_text(self, text: str) -> None:
        """Model text with no duplicate of the spoken transcript."""
        text = (text or "").strip()
        if not text or text == self._last_voice_text:
            return
        live = self._live_bubbles.get("nova")
        if live is not None:
            try:
                if live[0].text().strip() == text:
                    return
            except RuntimeError:
                pass
        self._last_voice_text = text
        self._add_chat_bubble("nova", text, "voice → typed")

    def _on_hands_free_toggled(self, on: bool) -> None:
        on = bool(on)
        self.agent.config.set("voice", "hands_free", value=on)
        if not on and self._voice is None and not self._voice_starting:
            # Explicit control: user turned always-listening off
            # before it started — do not auto-start behind them.
            self._auto_voice_cancelled = True
            if self._auto_voice_timer is not None:
                self._auto_voice_timer.stop()
        if self._voice is not None and not self._voice_starting:
            try:
                self._voice.set_mode("hands_free" if on else "ptt")
                if not on:
                    self._voice.set_ptt_pressed(self._ptt_held)
            except Exception:
                pass

    def _interrupt_voice(self) -> None:
        """Barge-in only — stops Nova speaking, session stays open."""
        if self._voice is None:
            return
        try:
            self._voice.interrupt()
        except Exception:
            pass
        self._set_state("interrupted")

    def _ptt_start(self) -> None:
        """PTT pill pressed (true press-and-hold): gate the mic ON.
        Starts a PTT session first if none is active."""
        self._ptt_held = True
        self.ptt.setText("●  PTT — boliye")
        if self._voice is None and not self._voice_starting:
            if self.hands_free_btn.isChecked():
                self.hands_free_btn.setChecked(False)
            self._start_voice(mode="ptt", ptt_pressed=True)
            return
        if self._voice_starting:
            self._pending_ptt_pressed = True
            return
        if self._voice is not None:
            try:
                if getattr(self._voice, "mode", "ptt") != "ptt":
                    self._voice.set_mode("ptt")
                    if self.hands_free_btn.isChecked():
                        self.hands_free_btn.setChecked(False)
                self._voice.set_ptt_pressed(True)
            except Exception:
                pass

    def _ptt_stop(self) -> None:
        """PTT pill released: gate the mic OFF (session stays open)."""
        self._ptt_held = False
        self._pending_ptt_pressed = False
        self.ptt.setText("●  PTT")
        if self._voice is not None and not self._voice_starting:
            try:
                self._voice.set_ptt_pressed(False)
            except Exception:
                pass

    def _terminate_voice(self) -> None:
        """Stop the session and return to SYSTEM READY. Controller
        stop runs on a worker thread; widgets are only touched
        here, on the Qt thread."""
        self._voice_gen += 1
        self._auto_voice_cancelled = True
        self._reconnect_timer.stop()
        if self._auto_voice_timer is not None:
            self._auto_voice_timer.stop()
        if self._voice is not None or self._voice_starting:
            # User stopped the session themselves: no greeting
            # ambush on a later manual start this login.
            self._greeting_pending = False
        controller = self._voice
        self._voice = None
        self._live = None
        self._voice_starting = False
        self._pending_ptt_pressed = False
        self._pending_voice_texts = []
        self._ptt_held = False
        self._ptt_key_on = False
        self._live_bubbles = {}
        self._level_queue = []
        self.mic_btn.setText("Start voice")
        self.ptt.setText("●  PTT")
        if controller is not None:
            def stop() -> None:
                try:
                    controller.stop()
                except Exception:
                    pass
            threading.Thread(target=stop, daemon=True,
                             name="nova-voice-stop").start()
        self._set_state("idle")

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt naming
        # Day 18 Background Presence: X hides Nova to the tray
        # (voice keeps running, 'Hey Nova' brings it back) —
        # unless the user really quit from the tray menu, tray
        # is unavailable, or the feature was switched off.
        if not self._quitting and self._tray is not None:
            try:
                from ..plugins import front_activation as _fa
                if _fa.tray_on_close(self.agent.session_memory()):
                    event.ignore()
                    self.hide()
                    if not self._tray_hint_shown:
                        self._tray_hint_shown = True
                        self._tray.showMessage(
                            "Nova background mein hai",
                            "'Hey Nova' bolein, main samne aa "
                            "jaungi. Poori band karne ke liye tray "
                            "icon -> Quit Nova.")
                    return
            except Exception:
                pass
        # Stop voice cleanly on close (bounded wait so the mic /
        # session really close before the process goes away).
        if self._auto_voice_timer is not None:
            self._auto_voice_timer.stop()
        controller = self._voice
        self._voice_gen += 1
        self._voice = None
        self._live = None
        self._voice_starting = False
        if controller is not None:
            def stop() -> None:
                try:
                    controller.stop()
                except Exception:
                    pass
            t = threading.Thread(target=stop, daemon=True,
                                 name="nova-voice-stop")
            t.start()
            t.join(timeout=2.0)
        super().closeEvent(event)


def _build_update_dialog(info, parent=None):
    """Fresh-open update dialog: sirf do button — Update / Skip.
    Screenshot script bhi yahi asal dialog render karti hai."""
    from .. import updater
    box = QMessageBox(parent)
    box.setWindowTitle("Nova update — naya version tayyar hai")
    box.setIcon(QMessageBox.Icon.Information)
    text = (updater.notify_text(info) +
            "\n\nUpdate abhi lag jayega, phir restart ka "
            "poochha jayega. Skip karne par ye version "
            "dobara nahi dikhega — is se naya version "
            "aayega to tab dikhega.")
    if info.notes:
        # Notes text mein hi — button sirf do rahen ge: Update/Skip.
        text += "\n\n" + info.notes.strip()[:400]
    box.setText(text)
    update_btn = box.addButton("Update",
                               QMessageBox.ButtonRole.AcceptRole)
    skip_btn = box.addButton("Skip",
                             QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(update_btn)
    box.setEscapeButton(skip_btn)
    return box, update_btn, skip_btn


class _UpdateChecker(QObject):
    """Auto-update, sirf fresh open par (Muhammad order 2026-12-22):

    - Check process launch par ek hi dafa background mein hota hai.
    - Prompt sirf dashboard/session shuru hone se pehle dikhta hai
      (prompt_before_session). Chalti hui session mein popup kabhi
      nahi aata — check ka result late aaye to wo is session ke
      liye ruk jata hai aur agle fresh open par dikhta hai.
    - Button sirf Update / Skip. Skip version config
      (updates.skipped_version) mein save ho jata hai aur dobara
      nahi dikhta; us se naya version dikhega.
    - Check fail/offline ho to khamoshi, Nova normal chalta hai."""

    _done = pyqtSignal(object)      # result dict / error str

    def __init__(self, parent=None, config=None):
        super().__init__(parent)
        from .. import updater
        self._config = config
        skipped = ""
        try:
            if config is not None:
                skipped = config.get("updates", "skipped_version",
                                     default="") or ""
        except Exception:
            skipped = ""
        self._gate = updater.FreshOpenUpdateGate(
            skipped_version=str(skipped))

    def start(self) -> None:
        """Fresh open ka ek hi check — dobara kabhi nahi."""
        if not self._gate.begin_check():
            return

        def _work():
            try:
                from .. import updater
                info = updater.check_for_update()
            except Exception:
                info = None
            # Sirf rakho, dikhao mat: prompt session se pehle aayega,
            # late result gate par ruk jayega (running session safe).
            self._gate.offer(info)
        threading.Thread(target=_work, daemon=True,
                         name="nova-update-check").start()

    def prompt_before_session(self) -> None:
        """Dashboard banne se theek pehle bulaya jata hai. Yahi woh
        ek lamha hai jahan update prompt aa sakta hai; is ke baad
        session started hai aur koi popup nahi aayega."""
        info = self._gate.take_prompt()
        if info is None:
            return
        box, update_btn, _skip_btn = _build_update_dialog(info)
        box.exec()
        if box.clickedButton() is not update_btn:
            # Skip (ya Esc): version yaad kar lo, dobara mat dikhao.
            self._remember_skip(info)
            return
        result = self._apply_with_progress(info)
        if not isinstance(result, str):
            self._clear_skip()
        self._finished(result)

    def _remember_skip(self, info) -> None:
        version = self._gate.skip(info)
        try:
            if self._config is not None:
                self._config.set("updates", "skipped_version",
                                 value=version)
        except Exception:
            pass  # save na ho to bhi is session mein prompt nahi

    def _clear_skip(self) -> None:
        try:
            if self._config is not None:
                self._config.set("updates", "skipped_version",
                                 value="")
        except Exception:
            pass

    def _apply_with_progress(self, info):
        """Update download+apply background thread mein, progress
        dialog ke saath; dashboard is ke baad hi khulta hai taake
        aadha update chalti session ke neeche na lage."""
        from .. import updater
        progress = QProgressDialog(
            f"Nova {info.version} download / install ho raha hai…\n"
            "Tumhari settings, memory aur API key mehfooz hain.",
            None, 0, 0)
        progress.setWindowTitle("Nova update")
        progress.setCancelButton(None)
        progress.setWindowModality(Qt.WindowModality.ApplicationModal)
        progress.setMinimumDuration(0)
        progress.show()

        holder: dict = {}
        loop = QEventLoop()

        def _on_done(result) -> None:
            holder["result"] = result
            loop.quit()

        self._done.connect(_on_done)

        def _apply():
            try:
                result = updater.download_and_apply(
                    info, updater.install_dir())
                self._done.emit(result)
            except Exception as exc:  # rollback updater ke andar hai
                self._done.emit(f"Update nahi ho saka: {exc}")
        threading.Thread(target=_apply, daemon=True,
                         name="nova-update-apply").start()
        loop.exec()
        progress.close()
        try:
            self._done.disconnect(_on_done)
        except Exception:
            pass
        return holder.get("result", "Update nahi ho saka.")

    def _finished(self, result) -> None:
        if isinstance(result, str):
            QMessageBox.warning(None, "Nova update", result +
                                "\nPurana version waisa ka waisa hai.")
            return
        box = QMessageBox()
        box.setWindowTitle("Nova updated")
        box.setIcon(QMessageBox.Icon.Information)
        box.setText(f"Nova {result.get('version', '')} lag gaya hai. "
                    "Tumhari settings aur data mehfooz hain.\n"
                    "Naya version chalane ke liye Nova restart karna "
                    "hoga — abhi restart karun?")
        restart_btn = box.addButton("Restart now",
                                    QMessageBox.ButtonRole.AcceptRole)
        box.addButton("Later", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() is restart_btn:
            import os
            import sys
            os.execv(sys.executable,
                     [sys.executable] + sys.argv)


def run_gui() -> int:
    """Entry point: python -m nova.gui.window (or run.py).

    Auth FIRST: only the auth window is visible while sign-up /
    log-in / API-key steps run. The dashboard is created (and only
    then) when the auth window emits `done`."""
    import sys
    app = QApplication(sys.argv)
    load_fonts(app)
    agent = Agent()
    auth = AuthWindow(agent)
    holder: dict = {}

    def _launch_dashboard() -> None:
        # Fresh-open update prompt: dashboard/session shuru hone se
        # pehle, screen par. Is ke baad running session mein update
        # popup kabhi nahi aayega (late check result ruk jata hai).
        checker = holder.get("update_checker")
        if checker is not None:
            try:
                checker.prompt_before_session()
            except Exception:
                pass  # update kabhi Nova ko rok nahi sakta
        window = MainWindow(agent=agent, authenticated=True)
        window.show()
        holder["window"] = window

    auth.done.connect(_launch_dashboard)
    # Auto-update check sirf fresh open (process launch) par, ek
    # dafa, background mein — auth ke saath saath. Settings mein
    # updates.auto_check band ho to check nahi hota.
    try:
        if agent.config.get("updates", "auto_check", default=True):
            checker = _UpdateChecker(app, config=agent.config)
            holder["update_checker"] = checker
            checker.start()
    except Exception:
        pass  # update check kabhi Nova ko rok nahi sakta
    auth.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(run_gui())
