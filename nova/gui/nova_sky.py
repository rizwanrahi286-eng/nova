"""Nova Sky overlay (2026-12-22 rebuild, Muhammad's order).

Skydive-style layout in Nova's own code/theme: the main window
steps aside, a glass pill floats top-centre (orb + Nova Sky +
live status + waveform), chat bubbles stack on the right, an
amber approval card pauses send/delete/pay, a glowing edge
frames the whole screen, and an annotated cursor ring shows
exactly where Nova is about to click.

States: listening (cyan) / working (cyan, faster) / approval
(amber) / done (green). Fully responsive: every size derives
from the screen geometry, so 1366x768 and 1920x1080 both fit.
Esc or the pill's close button exits and restores the dashboard.
"""

from __future__ import annotations

import math
import time
from pathlib import Path

from PyQt6.QtCore import (QEasingCurve, QPointF, QPropertyAnimation,
                          QRectF, Qt, QTimer, pyqtSignal)
from PyQt6.QtGui import (QColor, QFont, QIcon, QLinearGradient,
                         QPainter, QPainterPath, QPen, QPixmap,
                         QRadialGradient)

# Official Nova Sky logo — option 12 "Split N", chosen by
# Muhammad 2026-12-22. Light gradient variant for the dark pill.
_SKY_LOGO_PATH = (Path(__file__).resolve().parent.parent.parent
                  / "assets" / "nova-sky-logo-light-tight.png")
_SKY_ICON_PATH = (Path(__file__).resolve().parent.parent.parent
                  / "assets" / "nova-sky-app-icon.png")
from PyQt6.QtWidgets import (QApplication, QFrame, QHBoxLayout,
                             QLabel, QLineEdit, QPushButton,
                             QVBoxLayout, QWidget)

CYAN = QColor("#22D3EE")
CYAN_DEEP = QColor("#0891B2")
NAVY = QColor(8, 18, 32)
AMBER = QColor("#F59E0B")
GREEN = QColor("#2FBF71")
WHITE = QColor("#FFFFFF")
MUTED = QColor("#A5B4C4")

_STATE = {
    "listening": (CYAN, "Listening — bolo, main sun rahi hoon"),
    "working": (CYAN, "Working — screen par kaam kar rahi hoon"),
    "approval": (AMBER, "Approval chahiye — pehle tumhari ijazat"),
    "done": (GREEN, "Done — kaam ho gaya"),
}


def _font(size: int, weight: int = 400) -> QFont:
    from .theme import display_font
    f = display_font(size, weight)
    f.setPixelSize(size)
    return f


class _Bubble(QFrame):
    def __init__(self, who: str, text: str, width: int):
        super().__init__()
        self.setFixedWidth(width)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 10, 14, 10)
        lay.setSpacing(3)
        name = QLabel("Tum" if who == "user" else "Nova Sky")
        name.setFont(_font(11, 700))
        name.setStyleSheet(
            f"color:{'#7DD3FC' if who == 'user' else '#22D3EE'};"
            "background:transparent;")
        body = QLabel(text)
        body.setFont(_font(14, 500))
        body.setWordWrap(True)
        body.setStyleSheet("color:#F8FAFC;background:transparent;")
        lay.addWidget(name)
        lay.addWidget(body)
        tint = ("rgba(14,116,144,0.82)" if who == "user"
                else "rgba(10,20,36,0.88)")
        edge = ("rgba(56,189,248,0.55)" if who == "user"
                else "rgba(34,211,238,0.35)")
        self.setObjectName("skyBubble")
        self.setStyleSheet(
            f"QFrame#skyBubble{{background:{tint};"
            f"border:1px solid {edge};border-radius:16px;}}"
            "QLabel{border:none;background:transparent;}")


class NovaSkyOverlay(QWidget):
    """Full-screen transparent Sky layer over the real desktop."""

    command_submitted = pyqtSignal(str)
    approval_decided = pyqtSignal(bool)
    closed = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating,
                          False)
        self.setWindowTitle("Nova Sky")
        if _SKY_ICON_PATH.exists():
            self.setWindowIcon(QIcon(str(_SKY_ICON_PATH)))
        self._logo_pix = (QPixmap(str(_SKY_LOGO_PATH))
                          if _SKY_LOGO_PATH.exists() else None)
        screen = QApplication.primaryScreen()
        geo = screen.availableGeometry() if screen else None
        if geo:
            self.setGeometry(geo)
        self._state = "listening"
        self._status_text = _STATE["listening"][1]
        self._t0 = time.monotonic()
        self._cursor = QPointF(self.width() * 0.5, self.height() * 0.55)
        self._cursor_label = ""
        self._cursor_visible = False
        self._approval_cb = None
        self._build()
        self._tick = QTimer(self)
        self._tick.timeout.connect(self.update)
        self._tick.start(33)  # ~30fps smooth, light

    # -- layout ---------------------------------------------------
    def _scale(self) -> float:
        return max(0.72, min(1.15, self.width() / 1600.0))

    def _build(self) -> None:
        s = self._scale()
        # Bubbles column, right side.
        self._bubbles = QWidget(self)
        self._bubble_lay = QVBoxLayout(self._bubbles)
        self._bubble_lay.setContentsMargins(0, 0, 0, 0)
        self._bubble_lay.setSpacing(int(10 * s))
        self._bubble_lay.addStretch()
        # Approval card (hidden until needed).
        self._approval = QFrame(self)
        self._approval.setObjectName("skyApproval")
        self._approval.setStyleSheet(
            "QFrame#skyApproval{background:rgba(32,22,6,0.94);"
            "border:1.5px solid rgba(245,158,11,0.8);"
            "border-radius:18px;}"
            "QLabel{border:none;background:transparent;}")
        alay = QVBoxLayout(self._approval)
        alay.setContentsMargins(18, 14, 18, 14)
        alay.setSpacing(10)
        ahead = QLabel("Approval chahiye")
        ahead.setFont(_font(int(15 * s) + 2, 700))
        ahead.setStyleSheet("color:#FBBF24;background:transparent;")
        self._approval_text = QLabel("")
        self._approval_text.setFont(_font(int(14 * s) + 1, 500))
        self._approval_text.setWordWrap(True)
        self._approval_text.setStyleSheet(
            "color:#FEF3C7;background:transparent;")
        btns = QHBoxLayout()
        btns.setSpacing(10)
        self._approve_btn = QPushButton("Approve karo")
        self._cancel_btn = QPushButton("Cancel")
        for b, bg, fg in (
                (self._approve_btn, "#F59E0B", "#1A1206"),
                (self._cancel_btn, "transparent", "#FDE68A")):
            b.setFont(_font(int(14 * s) + 1, 700))
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setStyleSheet(
                f"QPushButton{{background:{bg};color:{fg};"
                "border:1px solid rgba(245,158,11,0.8);"
                "border-radius:999px;padding:9px 22px;}"
                "QPushButton:hover{background:#FBBF24;color:#1A1206;}")
        self._approve_btn.clicked.connect(
            lambda: self._decide(True))
        self._cancel_btn.clicked.connect(
            lambda: self._decide(False))
        btns.addStretch()
        btns.addWidget(self._cancel_btn)
        btns.addWidget(self._approve_btn)
        alay.addWidget(ahead)
        alay.addWidget(self._approval_text)
        alay.addLayout(btns)
        self._approval.hide()
        # Command input under the pill.
        self._input = QLineEdit(self)
        self._input.setPlaceholderText(
            "Nova Sky ko kaam bolo…  (masalan: brave kholo)")
        self._input.setFont(_font(int(14 * s) + 1, 500))
        self._input.setStyleSheet(
            "QLineEdit{background:rgba(8,18,32,0.88);color:#F8FAFC;"
            "border:1px solid rgba(34,211,238,0.45);"
            "border-radius:18px;padding:8px 20px;}"
            "QLineEdit:focus{border:1.5px solid #22D3EE;}")
        self._input.returnPressed.connect(self._submit)
        # Close button on the pill (painted pill, real button).
        self._close_btn = QPushButton(self)
        from .icons import icon as _icon
        self._close_btn.setIcon(_icon("close", "#E2E8F0", 15))
        self._close_btn.setToolTip("Close Nova Sky")
        self._close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._close_btn.setStyleSheet(
            "QPushButton{background:rgba(255,255,255,0.10);"
            "color:#E2E8F0;border:none;border-radius:15px;"
            "font-size:14px;}"
            "QPushButton:hover{background:rgba(217,69,69,0.85);}")
        self._close_btn.clicked.connect(self.close_sky)
        # Agent Motion panel (v0.18.0): inspectable run, left side.
        from .agent_motion import AgentRunPanel
        self._run_panel = AgentRunPanel(self)
        self._run = None
        self._relayout()

    def _relayout(self) -> None:
        s = self._scale()
        w, h = self.width(), self.height()
        pill_w = int(min(600 * s, w * 0.92))
        pill_x = (w - pill_w) // 2
        self._pill = QRectF(pill_x, 16 * s, pill_w, 66 * s)
        self._close_btn.setGeometry(
            int(self._pill.right() - 44 * s),
            int(self._pill.top() + 18 * s), int(30 * s), int(30 * s))
        in_w = int(min(560 * s, w * 0.9))
        self._input.setGeometry((w - in_w) // 2,
                                int(self._pill.bottom() + 12 * s),
                                in_w, int(44 * s))
        bw = int(min(370 * s, w * 0.36))
        self._bubble_w = bw
        self._bubbles.setGeometry(w - bw - int(26 * s),
                                  int(150 * s), bw,
                                  int(h - 320 * s))
        rw = int(min(370 * s, w * 0.36))
        self._run_panel.setGeometry(int(26 * s), int(150 * s), rw,
                                    int(min(h - 320 * s, 225 * s)))
        aw = int(min(480 * s, w * 0.9))
        self._approval.setGeometry((w - aw) // 2,
                                   int(h - 210 * s), aw,
                                   int(150 * s))

    def resizeEvent(self, event):  # noqa: N802
        super().resizeEvent(event)
        self._relayout()

    # -- public API -------------------------------------------------
    def set_state(self, state: str, text: str = "") -> None:
        if state in _STATE:
            self._state = state
            self._status_text = text or _STATE[state][1]
        self.update()

    def add_bubble(self, who: str, text: str) -> None:
        bubble = _Bubble(who, text, self._bubble_w)
        self._bubble_lay.insertWidget(
            self._bubble_lay.count() - 1, bubble)
        # Keep only the latest 4 so the screen never crowds.
        while self._bubble_lay.count() > 5:
            item = self._bubble_lay.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self.update()

    # -- Agent Motion run (v0.18.0) --------------------------------
    def start_agent_run(self, task: str) -> None:
        """Show the real run: plan, tool call, approval, result."""
        from ..agent_motion import AgentRun
        from .agent_motion import pop_in
        title = (task or "Nova Sky kaam").strip()
        if len(title) > 72:
            title = title[:69] + "…"
        self._run = AgentRun.plan(
            title, ["Kaam samajhna", "Tool / agent chalana",
                    "Jawab dena"])
        self._run.start_next()
        self._run.complete_step(True)
        self._run.add_tool("agent.handle_text", "Nova Sky command")
        self._run_panel.show_run(self._run)
        pop_in(self._run_panel)

    def finish_agent_run(self, ok: bool = True) -> None:
        if self._run is not None:
            self._run.finish(ok)
            self._run_panel.refresh()

    @property
    def agent_run(self):
        return self._run

    def show_approval(self, text: str, callback=None) -> None:
        self._approval_cb = callback
        self._approval_text.setText(text)
        self._approval.show()
        self._approval.raise_()
        if self._run is not None:
            self._run.request_approval(text)
            self._run_panel.refresh()
        self.set_state("approval")

    def move_cursor(self, x: float, y: float, label: str = "") -> None:
        self._cursor = QPointF(x, y)
        self._cursor_label = label
        self._cursor_visible = True
        self.update()

    def hide_cursor(self) -> None:
        self._cursor_visible = False
        self.update()

    def close_sky(self) -> None:
        self._tick.stop()
        self.hide()
        self.closed.emit()

    def keyPressEvent(self, event):  # noqa: N802
        if event.key() == Qt.Key.Key_Escape:
            self.close_sky()
        super().keyPressEvent(event)

    # -- internals --------------------------------------------------
    def _submit(self) -> None:
        text = self._input.text().strip()
        if not text:
            return
        self._input.clear()
        self.add_bubble("user", text)
        self.set_state("working")
        self.command_submitted.emit(text)

    def _decide(self, ok: bool) -> None:
        self._approval.hide()
        if self._run is not None:
            self._run.resolve_approval(ok)
            self._run_panel.refresh()
        self.set_state("working" if ok else "listening",
                       "Approve ho gaya — kar rahi hoon" if ok
                       else "Cancel kar diya — kuch nahi bheja")
        if self._approval_cb:
            cb, self._approval_cb = self._approval_cb, None
            cb(ok)
        self.approval_decided.emit(ok)

    # -- painting ---------------------------------------------------
    def paintEvent(self, event):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        s = self._scale()
        colour = _STATE[self._state][0]
        t = time.monotonic() - self._t0
        pulse = 0.72 + 0.28 * math.sin(
            t * (4.2 if self._state == "working" else 2.0))
        # Edge glow: layered strokes, strongest at the rim.
        for i, (inset, alpha, lw) in enumerate((
                (1, 235, 3.0), (5, 120, 7.0), (12, 55, 13.0),
                (22, 24, 22.0))):
            c = QColor(colour)
            c.setAlpha(int(alpha * pulse))
            p.setPen(QPen(c, lw * s))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(
                QRectF(inset, inset, w - 2 * inset, h - 2 * inset),
                26 * s, 26 * s)
        self._paint_pill(p, colour, t, s)
        if self._cursor_visible:
            self._paint_cursor(p, colour, t, s)
        p.end()

    def _paint_pill(self, p, colour, t, s) -> None:
        r = self._pill
        # Soft shadow + glass body.
        for dy, alpha in ((7, 60), (3, 90)):
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(0, 0, 0, alpha))
            p.drawRoundedRect(r.translated(0, dy * s),
                              r.height() / 2, r.height() / 2)
        grad = QLinearGradient(r.topLeft(), r.bottomLeft())
        grad.setColorAt(0, QColor(16, 34, 54, 238))
        grad.setColorAt(1, QColor(7, 16, 30, 242))
        p.setBrush(grad)
        edge = QColor(colour)
        edge.setAlpha(190)
        p.setPen(QPen(edge, 1.4 * s))
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        # Official logo (Split N) in a soft glowing disc.
        cx = r.left() + 38 * s
        cy = r.center().y()
        orb_r = 21 * s * (1 + 0.05 * math.sin(t * 2.4))
        og = QRadialGradient(QPointF(cx, cy), orb_r * 1.6)
        glow = QColor(colour)
        glow.setAlpha(90)
        og.setColorAt(0, glow)
        og.setColorAt(1, QColor(0, 0, 0, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(og)
        p.drawEllipse(QPointF(cx, cy), orb_r * 1.35, orb_r * 1.35)
        p.setBrush(QColor(10, 24, 44, 235))
        ring = QColor(colour)
        ring.setAlpha(160)
        p.setPen(QPen(ring, 1.2 * s))
        p.drawEllipse(QPointF(cx, cy), orb_r, orb_r)
        if self._logo_pix is not None and not self._logo_pix.isNull():
            side = orb_r * 1.62
            p.drawPixmap(QRectF(cx - side / 2, cy - side / 2,
                                side, side),
                         self._logo_pix,
                         QRectF(self._logo_pix.rect()))
        # Title + status.
        tx = r.left() + 72 * s
        p.setPen(WHITE)
        p.setFont(_font(int(19 * s) + 2, 700))
        p.drawText(QRectF(tx, r.top() + 8 * s, 220 * s, 26 * s),
                   Qt.AlignmentFlag.AlignLeft
                   | Qt.AlignmentFlag.AlignVCenter, "Nova Sky")
        p.setPen(MUTED)
        p.setFont(_font(int(12.5 * s) + 1, 500))
        p.drawText(QRectF(tx, r.top() + 36 * s,
                          r.width() - 205 * s, 22 * s),
                   Qt.AlignmentFlag.AlignLeft
                   | Qt.AlignmentFlag.AlignVCenter,
                   self._status_text)
        # Waveform bars, right of the text.
        bars_x = r.right() - 118 * s
        speed = 9.0 if self._state == "working" else 5.0
        amp = 1.0 if self._state in ("listening", "working") else 0.35
        p.setPen(Qt.PenStyle.NoPen)
        for i in range(5):
            bh = (7 + 13 * amp * abs(
                math.sin(t * speed + i * 1.15))) * s
            c = QColor(colour)
            c.setAlpha(235)
            p.setBrush(c)
            bx = bars_x + i * 11 * s
            p.drawRoundedRect(
                QRectF(bx, cy - bh / 2, 5.5 * s, bh), 3 * s, 3 * s)

    def _paint_cursor(self, p, colour, t, s) -> None:
        c = self._cursor
        ring = (26 + 5 * math.sin(t * 4.0)) * s
        glow = QColor(colour)
        glow.setAlpha(70)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(glow)
        p.drawEllipse(c, ring * 1.5, ring * 1.5)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(colour, 2.4 * s))
        p.drawEllipse(c, ring, ring)
        p.setPen(QPen(QColor(255, 255, 255, 230), 1.2 * s))
        p.drawEllipse(c, ring * 0.62, ring * 0.62)
        # Arrow pointer at the centre.
        arrow = QPainterPath()
        ax, ay = c.x(), c.y()
        arrow.moveTo(ax, ay)
        arrow.lineTo(ax + 17 * s, ay + 12 * s)
        arrow.lineTo(ax + 9.5 * s, ay + 13.5 * s)
        arrow.lineTo(ax + 12.5 * s, ay + 21 * s)
        arrow.lineTo(ax + 8 * s, ay + 23 * s)
        arrow.lineTo(ax + 5 * s, ay + 15.5 * s)
        arrow.lineTo(ax, ay + 20 * s)
        arrow.closeSubpath()
        p.setPen(QPen(QColor(8, 18, 32), 1.4 * s))
        p.setBrush(WHITE)
        p.drawPath(arrow)
        if self._cursor_label:
            p.setFont(_font(int(13 * s) + 1, 600))
            tw = p.fontMetrics().horizontalAdvance(
                self._cursor_label) + 26 * s
            chip = QRectF(c.x() + 30 * s, c.y() - 14 * s,
                          tw, 30 * s)
            p.setPen(QPen(QColor(colour), 1.2 * s))
            p.setBrush(QColor(8, 18, 32, 232))
            p.drawRoundedRect(chip, 15 * s, 15 * s)
            p.setPen(WHITE)
            p.drawText(chip, Qt.AlignmentFlag.AlignCenter,
                       self._cursor_label)
