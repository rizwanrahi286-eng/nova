"""Nova — first-run calibration experience (own clean-room code).

Animated full-window flow, Stonic rules: Inter everywhere, dark
#050508 + cyan #22D3EE. Left: living orb (QPainter — pulsing rings,
orbiting particles, glow). Right: six steps with fade/slide
transitions and a spoken-style line on every step:

    1 Welcome orb   2 PC scan (animated, live counts)
    3 Report + organize offer (preview, Approve/Skip)
    4 Name choice   5 Voice character cards   6 Dashboard reveal

Demo mode (demo=True / `python run.py calibrate --demo`) uses fake
scan data and never touches the disk — built for screenshots and
headless offscreen grabs. Real mode scans Downloads/Desktop
(read-only), previews organize moves, and only moves files after the
user taps Approve (undo manifest saved in the app data dir).
"""
from __future__ import annotations

import math
import random

from PyQt6.QtCore import (QEasingCurve, QPoint, QPropertyAnimation, QRectF,
                          Qt, QTimer)
from PyQt6.QtGui import QColor, QFont, QPainter, QPen, QRadialGradient
from PyQt6.QtWidgets import (QApplication, QFrame, QGraphicsOpacityEffect,
                             QHBoxLayout, QLabel, QLineEdit, QListWidget,
                             QMainWindow, QProgressBar, QPushButton,
                             QStackedLayout, QStackedWidget, QVBoxLayout,
                             QWidget)

from .. import calibration as cal
from .theme import (BG, GREY_TEXT, PANEL, PANEL_2, PANEL_BORDER,
                    STONIC_CYAN, WHITE, display_font, load_fonts)

STEP_KEYS = ["welcome", "scan", "report", "name", "voice", "reveal"]


def _font(size=14, weight=400):
    return display_font(size, weight)


def _label(text, size=14, weight=400, color=WHITE, wrap=True):
    lab = QLabel(text)
    lab.setFont(_font(size, weight))
    lab.setStyleSheet(f"color:{color}; background:transparent;")
    lab.setWordWrap(wrap)
    return lab


PRIMARY_QSS = f"""
QPushButton {{ background:{STONIC_CYAN}; color:#04202B; border:none;
  border-radius:12px; padding:14px 30px; font-family:Inter;
  font-size:16px; font-weight:700; }}
QPushButton:hover {{ background:#67E8F9; }}
QPushButton:disabled {{ background:#164E63; color:#9CA3AF; }}"""
GHOST_QSS = f"""
QPushButton {{ background:transparent; color:{WHITE};
  border:1px solid {PANEL_BORDER}; border-radius:12px;
  padding:14px 30px; font-family:Inter; font-size:16px; font-weight:600; }}
QPushButton:hover {{ border-color:{STONIC_CYAN}; color:{STONIC_CYAN}; }}"""
CARD_QSS = f"""
QPushButton {{ background:{PANEL}; border:1px solid {PANEL_BORDER};
  border-radius:16px; padding:0px; text-align:left; }}
QPushButton:hover {{ border-color:#155E75; }}
QPushButton:checked {{ background:{PANEL_2}; border:2px solid {STONIC_CYAN}; }}"""


class OrbCanvas(QWidget):
    """Pulsing orb + rings + orbiting particles, painted with QPainter."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.phase = 0.0
        self.intensity = 1.0        # grows on the reveal step
        self.scan_progress = -1.0   # >=0 draws the scan arc
        rng = random.Random(7)
        self.particles = [(rng.uniform(0, 6.283), rng.uniform(120, 330),
                           rng.uniform(0.15, 0.7), rng.uniform(1.2, 3.4))
                          for _ in range(90)]
        self.stars = [(rng.random(), rng.random(), rng.uniform(0.4, 1.6))
                      for _ in range(140)]
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(33)

    def _tick(self):
        self.phase += 0.033
        self.update()

    def freeze(self, phase=1.7):
        """Deterministic frame for screenshots."""
        self.timer.stop()
        self.phase = phase
        self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        p.fillRect(self.rect(), QColor(BG))
        # soft cyan ambience, left
        glow = QRadialGradient(w * 0.21, h * 0.5, h * 0.75)
        glow.setColorAt(0, QColor(34, 211, 238, 42))
        glow.setColorAt(1, QColor(5, 5, 8, 0))
        p.fillRect(self.rect(), glow)
        for sx, sy, r in self.stars:
            tw = 60 + int(50 * (0.5 + 0.5 * math.sin(self.phase * 2 + sx * 20)))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(180, 230, 250, tw))
            p.drawEllipse(QRectF(sx * w, sy * h, r, r))

        cx, cy = w * 0.21, h * 0.48
        base = min(w, h) * 0.155 * self.intensity
        pulse = 1 + 0.045 * math.sin(self.phase * 2.2)
        # pulsing rings
        for i in range(4):
            rr = base * (1.35 + i * 0.42) + 10 * math.sin(self.phase * 1.6 - i)
            alpha = max(0, 90 - i * 22)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(34, 211, 238, alpha), 1.4))
            p.drawEllipse(QRectF(cx - rr, cy - rr, rr * 2, rr * 2))
        # orbiting particles
        p.setPen(Qt.PenStyle.NoPen)
        for ang, dist, speed, size in self.particles:
            a = ang + self.phase * speed
            d = dist * (min(w, h) / 1080) * self.intensity
            x, y = cx + math.cos(a) * d, cy + math.sin(a) * d * 0.92
            alpha = int(70 + 120 * (0.5 + 0.5 * math.sin(a * 3 + self.phase)))
            p.setBrush(QColor(103, 232, 249, alpha))
            p.drawEllipse(QRectF(x - size, y - size, size * 2, size * 2))
        # scan arc
        if self.scan_progress >= 0:
            rr = base * 1.95
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(34, 211, 238, 40), 5))
            p.drawEllipse(QRectF(cx - rr, cy - rr, rr * 2, rr * 2))
            p.setPen(QPen(QColor(STONIC_CYAN), 5,
                          Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawArc(QRectF(cx - rr, cy - rr, rr * 2, rr * 2),
                      90 * 16, -int(360 * 16 * min(1.0, self.scan_progress)))
        # the orb itself
        r = base * pulse
        orb = QRadialGradient(cx - r * 0.35, cy - r * 0.4, r * 1.9)
        orb.setColorAt(0, QColor(224, 254, 255))
        orb.setColorAt(0.35, QColor(103, 232, 249))
        orb.setColorAt(0.75, QColor(8, 145, 178))
        orb.setColorAt(1, QColor(4, 47, 66))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(orb)
        p.drawEllipse(QRectF(cx - r, cy - r, r * 2, r * 2))
        # inner swirl arcs
        p.setBrush(Qt.BrushStyle.NoBrush)
        for i in range(3):
            rr = r * (0.55 + i * 0.18)
            start = int((self.phase * (40 + i * 25) + i * 120) * 16) % (360 * 16)
            p.setPen(QPen(QColor(255, 255, 255, 110 - i * 30), 2.2,
                          Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawArc(QRectF(cx - rr, cy - rr, rr * 2, rr * 2), start, 150 * 16)
        p.end()


class CalibrationWindow(QMainWindow):
    def __init__(self, demo=False, base=None, on_finish=None):
        super().__init__()
        self.demo = demo
        self.base = base
        self.on_finish = on_finish
        self.prefs = cal.load_prefs(base)
        self.scan = cal.demo_scan() if demo else None
        self.moves: list[cal.Move] = cal.demo_preview() if demo else []
        self.organize_result = None
        self.step = 0
        self._scan_pct = 0

        self.setWindowTitle("Nova — First-Run Calibration")
        self.resize(1440, 900)
        self.setMinimumSize(1024, 640)
        self.setStyleSheet(f"QMainWindow {{ background:{BG}; }}")

        central = QWidget()
        stack = QStackedLayout(central)
        stack.setStackingMode(QStackedLayout.StackingMode.StackAll)
        self.canvas = OrbCanvas()
        stack.addWidget(self.canvas)

        overlay = QWidget()
        overlay.setStyleSheet("background:transparent;")
        row = QHBoxLayout(overlay)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        left = QWidget()                      # orb shows through here
        left.setStyleSheet("background:transparent;")
        left_lay = QVBoxLayout(left)
        left_lay.addStretch(1)
        self.orb_status = _label("●  LISTENING", 13, 700, STONIC_CYAN)
        self.orb_status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.orb_name = _label(self.prefs["assistant_name"].upper(), 30, 700)
        self.orb_name.setAlignment(Qt.AlignmentFlag.AlignCenter)
        left_lay.addWidget(self.orb_name)
        left_lay.addWidget(self.orb_status)
        left_lay.addSpacing(56)
        row.addWidget(left, 42)

        right = QWidget()
        right.setStyleSheet("background:transparent;")
        right_lay = QVBoxLayout(right)
        right_lay.setContentsMargins(24, 40, 72, 44)
        self.dots = _label("", 15, 700, STONIC_CYAN)
        self.dots.setAlignment(Qt.AlignmentFlag.AlignRight)
        right_lay.addWidget(self.dots)
        self.pages = QStackedWidget()
        self.pages.setStyleSheet("background:transparent;")
        self._build_pages()
        right_lay.addWidget(self.pages, 1)
        row.addWidget(right, 58)
        stack.addWidget(overlay)
        stack.setCurrentWidget(overlay)  # StackAll: current = on top
        self.setCentralWidget(central)

        self.scan_timer = QTimer(self)
        self.scan_timer.timeout.connect(self._scan_tick)
        self._show_step(0, animate=False)

    # ── page scaffolding ────────────────────────────────────────────────
    def _page(self, step_idx, title, subtitle=""):
        page = QWidget()
        page.setStyleSheet("background:transparent;")
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 24, 0, 0)
        lay.setSpacing(14)
        lay.addWidget(_label(f"STEP {step_idx + 1} OF 6  ·  CALIBRATION",
                             12, 700, STONIC_CYAN))
        lay.addWidget(_label(title, 42, 700))
        if subtitle:
            lay.addWidget(_label(subtitle, 16, 400, GREY_TEXT))
        key = STEP_KEYS[step_idx]
        spoken = _label(f"“{cal.spoken_line(key, 'ur')}”", 17, 500, "#A5F3FC")
        spoken.setStyleSheet("color:#A5F3FC; background:transparent;"
                             "font-style:italic;")
        lay.addWidget(spoken)
        lay.addWidget(_label(cal.spoken_line(key, "en"), 13, 400, GREY_TEXT))
        lay.addSpacing(8)
        return page, lay

    def _buttons(self, lay, primary_text, primary_cb,
                 ghost_text=None, ghost_cb=None):
        lay.addStretch(1)
        row = QHBoxLayout()
        row.setSpacing(14)
        if ghost_text:
            ghost = QPushButton(ghost_text)
            ghost.setStyleSheet(GHOST_QSS)
            ghost.setCursor(Qt.CursorShape.PointingHandCursor)
            ghost.clicked.connect(ghost_cb)
            row.addWidget(ghost)
        row.addStretch(1)
        primary = QPushButton(primary_text)
        primary.setStyleSheet(PRIMARY_QSS)
        primary.setCursor(Qt.CursorShape.PointingHandCursor)
        primary.clicked.connect(primary_cb)
        row.addWidget(primary)
        lay.addLayout(row)
        return primary

    def _card(self, title, body, meta="", min_height=0):
        btn = QPushButton()
        btn.setCheckable(True)
        btn.setStyleSheet(CARD_QSS)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        lines = body.count("\n") + 1 + (1 if meta else 0)
        btn.setMinimumHeight(max(min_height, 64 + 24 * lines))
        lay = QVBoxLayout(btn)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(4)
        for text, size, weight, color in (
                (title, 19, 700, WHITE), (body, 14, 400, GREY_TEXT),
                (meta, 12, 600, STONIC_CYAN)):
            if text:
                lab = _label(text, size, weight, color)
                lab.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
                lay.addWidget(lab)
        return btn

    def _build_pages(self):
        # 1 — Welcome
        page, lay = self._page(0, "Hello, I'm awake.",
                               "Pehli mulaqaat — let's set me up together, "
                               "step by step. Nothing happens without your OK.")
        lay.addWidget(_label("Main aap ke PC ko samjhungi, apna naam aur awaaz "
                             "aap se poochungi — phir hum shuru karenge.",
                             15, 400, GREY_TEXT))
        self._buttons(lay, "Shuru karein  →", lambda: self.go_to_step(1))
        self.pages.addWidget(page)

        # 2 — Scan
        page, lay = self._page(1, "Let me look around…",
                               "Read-only scan — main kuch badal nahi rahi, "
                               "sirf dekh rahi hoon.")
        self.scan_bar = QProgressBar()
        self.scan_bar.setRange(0, 100)
        self.scan_bar.setTextVisible(False)
        self.scan_bar.setFixedHeight(10)
        self.scan_bar.setStyleSheet(
            f"QProgressBar{{background:{PANEL_2};border:none;border-radius:5px;}}"
            f"QProgressBar::chunk{{background:{STONIC_CYAN};border-radius:5px;}}")
        lay.addWidget(self.scan_bar)
        self.scan_counts = _label("Downloads: 0 files   ·   Desktop: 0 files"
                                  "   ·   Apps: 0", 17, 600)
        lay.addWidget(self.scan_counts)
        self.scan_detail = _label("Scanning Downloads…", 14, 400, GREY_TEXT)
        lay.addWidget(self.scan_detail)
        self.scan_next = self._buttons(lay, "Report dekhein  →",
                                       lambda: self.go_to_step(2))
        self.scan_next.setEnabled(False)
        self.pages.addWidget(page)

        # 3 — Report + organize
        page, lay = self._page(2, "Here's what I found.",
                               "Sab kuch jaisa hai waisa hi rahega — "
                               "jab tak aap khud Approve na karein.")
        self.report_cards = QHBoxLayout()
        self.report_cards.setSpacing(14)
        lay.addLayout(self.report_cards)
        lay.addWidget(_label("ORGANIZE PREVIEW — ye files in folders mein "
                             "jayengi (sirf Approve par):", 12, 700, STONIC_CYAN))
        self.preview_list = QListWidget()
        self.preview_list.setStyleSheet(
            f"QListWidget{{background:{PANEL};border:1px solid {PANEL_BORDER};"
            f"border-radius:14px;color:{WHITE};font-family:Inter;"
            f"font-size:14px;padding:10px;}}"
            f"QListWidget::item{{padding:6px 8px;}}"
            f"QScrollBar:vertical{{background:transparent;width:8px;}}"
            f"QScrollBar::handle:vertical{{background:#155E75;"
            f"border-radius:4px;min-height:30px;}}"
            f"QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical"
            f"{{height:0px;}}")
        self.preview_list.setMinimumHeight(300)
        self.preview_list.setMaximumHeight(320)
        lay.addWidget(self.preview_list)
        self.report_status = _label("", 14, 600, STONIC_CYAN)
        lay.addWidget(self.report_status)
        self._buttons(lay, "Approve — organize karein", self._approve_organize,
                      "Skip — rehne dein", lambda: self.go_to_step(3))
        self.pages.addWidget(page)

        # 4 — Name
        page, lay = self._page(3, "What will you call me?")
        self.name_cards = {}
        grid = QHBoxLayout()
        grid.setSpacing(14)
        for choice in cal.NAME_CHOICES:
            card = self._card(choice["name"],
                              f"{choice['tagline']}\n{choice['tagline_ur']}",
                              min_height=156)
            card.clicked.connect(
                lambda _=False, cid=choice["id"]: self._pick_name(cid))
            self.name_cards[choice["id"]] = card
            grid.addWidget(card, 1)
        lay.addLayout(grid)
        self.custom_name = QLineEdit()
        self.custom_name.setPlaceholderText(
            "…ya apna pasandeeda naam likhein (optional)")
        self.custom_name.setStyleSheet(
            f"QLineEdit{{background:{PANEL};border:1px solid {PANEL_BORDER};"
            f"border-radius:12px;color:{WHITE};padding:14px 18px;"
            f"font-family:Inter;font-size:15px;}}"
            f"QLineEdit:focus{{border-color:{STONIC_CYAN};}}")
        lay.addWidget(self.custom_name)
        self._buttons(lay, "Ye naam pakka  →", self._confirm_name,
                      "←  Wapas", lambda: self.go_to_step(2))
        self.pages.addWidget(page)

        # 5 — Voice
        page, lay = self._page(4, "Choose my voice.")
        self.voice_cards = {}
        for v in cal.VOICE_CHARACTERS:
            card = self._card(
                v["name"], f"{v['description']}\n{v['description_ur']}",
                f"Offline: Piper {v['piper_voice']}   ·   "
                f"Live: Gemini {v['gemini_live_voice']}")
            card.clicked.connect(
                lambda _=False, vid=v["id"]: self._pick_voice(vid))
            self.voice_cards[v["id"]] = card
            lay.addWidget(card)
        self._buttons(lay, "Ye awaaz pakki  →", lambda: self.go_to_step(5),
                      "←  Wapas", lambda: self.go_to_step(3))
        self.pages.addWidget(page)

        # 6 — Reveal
        page, lay = self._page(5, "I'm yours now.")
        self.reveal_summary = _label("", 17, 500)
        lay.addWidget(self.reveal_summary)
        lay.addWidget(_label("Dashboard khulne wala hai — chat, voice, tasks, "
                             "memory, sab tayyar hai.", 15, 400, GREY_TEXT))
        self._buttons(lay, "Enter Nova  ✦", self.finish)
        self.pages.addWidget(page)

        self._pick_name(self.prefs.get("name_id", "nova"))
        self._pick_voice(self.prefs.get("voice_character_id", "nova-female"))

    # ── choices ─────────────────────────────────────────────────────────
    def _pick_name(self, name_id):
        self.prefs["name_id"] = name_id
        for cid, card in self.name_cards.items():
            card.setChecked(cid == name_id)
        name = next(n["name"] for n in cal.NAME_CHOICES if n["id"] == name_id)
        self.prefs["assistant_name"] = name
        self.orb_name.setText(name.upper())

    def _confirm_name(self):
        custom = self.custom_name.text().strip()
        if custom:
            self.prefs["assistant_name"] = custom[:30]
            self.prefs["name_id"] = "custom"
            self.orb_name.setText(custom[:30].upper())
        self.go_to_step(4)

    def _pick_voice(self, voice_id):
        self.prefs["voice_character_id"] = voice_id
        for vid, card in self.voice_cards.items():
            card.setChecked(vid == voice_id)

    # ── scan + report ───────────────────────────────────────────────────
    def _ensure_scan(self):
        if self.scan is None:
            self.scan = cal.scan_pc()
            dirs = cal.default_scan_dirs()
            self.moves = []
            for folder in dirs.values():
                self.moves.extend(cal.organize_preview(folder))

    def _start_scan(self):
        self._ensure_scan()
        self._scan_pct = 0
        self.scan_next.setEnabled(False)
        self.scan_timer.start(45)

    def _scan_tick(self):
        self._scan_pct = min(100, self._scan_pct + 2)
        self._render_scan(self._scan_pct)
        if self._scan_pct >= 100:
            self.scan_timer.stop()
            self.scan_next.setEnabled(True)

    def _render_scan(self, pct):
        self._ensure_scan()
        self.scan_bar.setValue(pct)
        self.canvas.scan_progress = pct / 100
        folders = {f["name"]: f for f in self.scan["folders"]}
        dl = int(folders.get("Downloads", {}).get("total_files", 0) * pct / 100)
        dt = int(folders.get("Desktop", {}).get("total_files", 0) * pct / 100)
        apps = int(len(self.scan.get("apps", [])) * pct / 100)
        self.scan_counts.setText(
            f"Downloads: {dl} files   ·   Desktop: {dt} files"
            f"   ·   Apps: {apps}")
        self.scan_detail.setText(
            "Scanning Downloads…" if pct < 45 else
            "Scanning Desktop…" if pct < 80 else
            "Checking installed apps…" if pct < 100 else
            f"Ho gaya! {self.scan['total_files']} files milein — "
            "kuch bhi change nahi hua.")

    def _render_report(self):
        self._ensure_scan()
        while self.report_cards.count():
            item = self.report_cards.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        for f in self.scan["folders"]:
            cats = "  ·  ".join(f"{c} {n}" for c, n in
                                 sorted(f["categories"].items(),
                                        key=lambda kv: -kv[1])[:4])
            card = QFrame()
            card.setObjectName("reportCard")
            card.setStyleSheet(
                f"QFrame#reportCard{{background:{PANEL};"
                f"border:1px solid {PANEL_BORDER};border-radius:16px;}}")
            lay = QVBoxLayout(card)
            lay.setContentsMargins(20, 16, 20, 16)
            lay.setSpacing(5)
            lay.addWidget(_label(f["name"], 19, 700))
            lay.addWidget(_label(
                f"{f['total_files']} loose files · {f['total_folders']} folders"
                f" · {f['total_bytes'] / 1e6:.0f} MB", 14, 400, GREY_TEXT))
            lay.addWidget(_label(cats or "—", 13, 400, GREY_TEXT))
            lay.addWidget(_label(f"Mess score: {f['mess_score']}/100",
                                 14, 700, STONIC_CYAN))
            self.report_cards.addWidget(card, 1)
        self.preview_list.clear()
        for m in self.moves[:9]:
            self.preview_list.addItem(
                f"{m.source.split('/')[-1].split(chr(92))[-1]}"
                f"   →   {m.category}/")
        if len(self.moves) > 9:
            self.preview_list.addItem(
                f"…aur {len(self.moves) - 9} files isi tarah")
        if not self.moves:
            self.preview_list.addItem("Sab pehle se saaf hai — kuch move "
                                      "karne ki zaroorat nahi.")

    def _approve_organize(self):
        self.prefs["organize_approved"] = True
        if self.demo:
            self.report_status.setText(
                f"Demo: {len(self.moves)} files organize ho jatein — "
                "asal mein kuch move nahi hua.")
        else:
            manifest = cal.prefs_path(self.base).parent / "organize-undo.json"
            self.organize_result = cal.apply_organize(
                self.moves, approved=True, manifest_path=manifest)
            done = len(self.organize_result["moves"])
            self.report_status.setText(
                f"Ho gaya! {done} files apne folders mein chali gayein. "
                "Undo manifest save hai — kabhi bhi wapas ho sakta hai.")
        QTimer.singleShot(900, lambda: self.go_to_step(3))

    def _render_reveal(self):
        voice = next((v for v in cal.VOICE_CHARACTERS
                      if v["id"] == self.prefs.get("voice_character_id")),
                     cal.VOICE_CHARACTERS[0])
        organized = ("Downloads/Desktop organize kar diye gaye hain"
                     if self.prefs.get("organize_approved")
                     else "Files jaisi theen waisi hi hain — koi change nahi")
        self.reveal_summary.setText(
            f"Mera naam:  {self.prefs['assistant_name']}\n"
            f"Meri awaaz:  {voice['name']}  "
            f"(Piper {voice['piper_voice']} · Gemini {voice['gemini_live_voice']})\n"
            f"Aap ka PC:  {self.scan['total_files'] if self.scan else 0} files "
            f"scan hue · {organized}")

    # ── navigation / transitions ────────────────────────────────────────
    def go_to_step(self, index):
        self._show_step(index, animate=True)

    def _show_step(self, index, animate=True):
        self.step = index
        self.dots.setText("  ".join("●" if i == index else "○"
                                     for i in range(6)))
        self.orb_status.setText(
            "●  SPEAKING" if index in (0, 5) else
            "●  SCANNING" if index == 1 else "●  LISTENING")
        self.canvas.intensity = 1.18 if index == 5 else 1.0
        if index != 1:
            self.canvas.scan_progress = -1
            self.scan_timer.stop()
        if index == 1:
            self._start_scan()
        if index == 2:
            self._render_report()
        if index == 5:
            self._ensure_scan()
            self._render_reveal()

        page = self.pages.widget(index)
        if not animate:
            self.pages.setCurrentIndex(index)
            return
        # fade + slide: fade the stack out, swap, slide/fade back in
        effect = QGraphicsOpacityEffect(self.pages)
        self.pages.setGraphicsEffect(effect)
        fade_out = QPropertyAnimation(effect, b"opacity", self)
        fade_out.setDuration(160)
        fade_out.setStartValue(1.0)
        fade_out.setEndValue(0.12)
        fade_out.setEasingCurve(QEasingCurve.Type.InQuad)

        def swap():
            self.pages.setCurrentIndex(index)
            origin = self.pages.pos()
            self.pages.move(origin + QPoint(56, 0))
            slide = QPropertyAnimation(self.pages, b"pos", self)
            slide.setDuration(340)
            slide.setStartValue(origin + QPoint(56, 0))
            slide.setEndValue(origin)
            slide.setEasingCurve(QEasingCurve.Type.OutCubic)
            fade_in = QPropertyAnimation(effect, b"opacity", self)
            fade_in.setDuration(340)
            fade_in.setStartValue(0.12)
            fade_in.setEndValue(1.0)
            fade_in.setEasingCurve(QEasingCurve.Type.OutCubic)
            slide.start()
            fade_in.start()
            self._anims = (slide, fade_in)  # keep refs alive

        fade_out.finished.connect(swap)
        fade_out.start()
        self._anims = (fade_out,)

    def set_step_for_screenshot(self, index):
        """Deterministic state per step for offscreen grabs."""
        self._show_step(index, animate=False)
        if index == 1:
            self.scan_timer.stop()
            self._scan_pct = 68
            self._render_scan(68)
        if index == 2:
            self._render_report()
        self.pages.setGraphicsEffect(None)
        self.canvas.freeze()

    def finish(self):
        self.prefs["calibration_done"] = True
        self.prefs["scan_summary"] = {
            "total_files": self.scan["total_files"] if self.scan else 0,
            "mess_score": self.scan["mess_score"] if self.scan else 0,
            "apps_found": len(self.scan.get("apps", [])) if self.scan else 0}
        if not self.demo:
            cal.save_prefs(self.prefs, self.base)
        if self.on_finish:
            self.on_finish(self.prefs)
        self.close()


def run_calibration(demo=False) -> int:
    app = QApplication.instance() or QApplication([])
    load_fonts(app)
    app.setFont(_font(14))
    win = CalibrationWindow(demo=demo)
    win.showMaximized()
    return app.exec()
