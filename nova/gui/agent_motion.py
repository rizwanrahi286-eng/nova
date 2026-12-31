"""Agent Motion widgets for Nova Sky (v0.18.0, own code).

Clean-room PyQt equivalents of the ideas in the 2026-12-24 reel
(affectUI agent runs/tool calls/approvals, Libraries.dev thinking
orbs + border beam, Transitions.dev crafted motion). No React
library code is used; Nova's theme (navy/cyan, Split-N) stays.

Placement rules come from nova.agent_motion: no effect under a
2s wait, orb from 2s, border beam over 3s, never two effects on
neighbouring elements, reduced motion = instant.
"""

from __future__ import annotations

import math
import time

from PyQt6.QtCore import (QEasingCurve, QPointF, QPropertyAnimation,
                          QRectF, Qt, QTimer)
from PyQt6.QtGui import QColor, QFont, QPainter, QPen
from PyQt6.QtWidgets import (QFrame, QHBoxLayout, QLabel,
                             QVBoxLayout, QWidget)

from ..agent_motion import AgentRun, effect_for_wait

CYAN = QColor("#22D3EE")
AMBER = QColor("#F59E0B")
GREEN = QColor("#2FBF71")
RED = QColor("#F87171")
MUTED = QColor("#A5B4C4")

_ORB_COLOUR = {
    "listening": CYAN, "thinking": CYAN, "searching": CYAN,
    "writing": CYAN, "working": CYAN, "approval": AMBER,
    "done": GREEN, "error": RED,
}
_ORB_SPEED = {  # radians/sec of the dot orbit
    "listening": 1.6, "thinking": 3.2, "searching": 4.4,
    "writing": 2.6, "working": 3.8, "approval": 0.9,
    "done": 0.0, "error": 0.0,
}


def _font(size: int, weight: int = 500) -> QFont:
    from .theme import display_font
    f = display_font(size, weight)
    f.setPixelSize(size)
    return f


class ThinkingOrb(QWidget):
    """Dot orb that shows what the agent is doing right now."""

    def __init__(self, size: int = 34, parent=None):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self._state = "listening"
        self._t0 = time.monotonic()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.update)
        self._timer.start(33)

    def set_state(self, state: str) -> None:
        if state in _ORB_COLOUR:
            self._state = state
            self.update()

    @property
    def state(self) -> str:
        return self._state

    def paintEvent(self, event):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        colour = _ORB_COLOUR[self._state]
        cx, cy = self.width() / 2, self.height() / 2
        r = min(cx, cy) - 4
        t = time.monotonic() - self._t0
        speed = _ORB_SPEED[self._state]
        # Core glow.
        core = QColor(colour)
        core.setAlpha(70 if speed else 110)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(core)
        p.drawEllipse(QPointF(cx, cy), r * 0.52, r * 0.52)
        p.setBrush(colour)
        p.drawEllipse(QPointF(cx, cy), r * 0.20, r * 0.20)
        # Orbiting dots; done = still ring, error = still red ring.
        for i in range(8):
            ang = t * speed + i * math.tau / 8
            wobble = 0.82 + 0.18 * math.sin(t * 2.4 + i)
            x = cx + math.cos(ang) * r * wobble
            y = cy + math.sin(ang) * r * wobble
            dot = QColor(colour)
            dot.setAlpha(90 + int(140 * (0.5 + 0.5 * math.sin(ang))))
            p.setBrush(dot)
            d = r * 0.11
            p.drawEllipse(QPointF(x, y), d, d)
        p.end()


class BorderBeamFrame(QFrame):
    """Card whose border carries a travelling beam while working.

    The beam only appears once the wait has earned it (>3s via
    set_wait), so short tasks stay calm.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._beam_on = False
        self._colour = CYAN
        self._t0 = time.monotonic()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.update)
        self._timer.start(33)
        self.setStyleSheet(
            "QFrame{background:rgba(8,18,32,0.90);"
            "border:1px solid rgba(34,211,238,0.35);"
            "border-radius:18px;}"
            "QLabel{border:none;background:transparent;}")

    def set_wait(self, seconds: float, colour: QColor = CYAN) -> None:
        self._beam_on = effect_for_wait(seconds) == "orb+beam"
        self._colour = colour

    def set_beam(self, on: bool, colour: QColor = CYAN) -> None:
        self._beam_on = bool(on)
        self._colour = colour

    @property
    def beam_on(self) -> bool:
        return self._beam_on

    def paintEvent(self, event):  # noqa: N802
        super().paintEvent(event)
        if not self._beam_on:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(1.5, 1.5, self.width() - 3, self.height() - 3)
        # Perimeter point travelling clockwise.
        per = 2 * (rect.width() + rect.height())
        dist = ((time.monotonic() - self._t0) * 260) % per
        for tail in range(14):
            d = (dist - tail * 9) % per
            x, y = self._perimeter_point(rect, d)
            c = QColor(self._colour)
            c.setAlpha(max(0, 230 - tail * 16))
            p.setPen(QPen(c, 2.6))
            p.drawPoint(QPointF(x, y))
        p.end()

    @staticmethod
    def _perimeter_point(rect: QRectF, d: float):
        w, h = rect.width(), rect.height()
        if d < w:
            return rect.left() + d, rect.top()
        d -= w
        if d < h:
            return rect.right(), rect.top() + d
        d -= h
        if d < w:
            return rect.right() - d, rect.bottom()
        d -= w
        return rect.left(), rect.bottom() - d


class ToolCallCard(QLabel):
    """One tool call in one readable line (affectUI idea)."""

    def __init__(self, tool, parent=None):
        super().__init__(parent)
        self.tool = tool
        self.setFont(_font(12, 500))
        self.setWordWrap(True)
        self.refresh()

    def refresh(self) -> None:
        self.setText(self.tool.one_line())
        colour = {"running": "#7DD3FC", "done": "#86EFAC",
                  "error": "#FCA5A5", "approval": "#FBBF24"}[
                      self.tool.status]
        self.setStyleSheet(f"color:{colour};background:transparent;")


class AgentRunPanel(BorderBeamFrame):
    """Inspectable run: orb + title, plan steps, tool calls,
    approval pause. Shows real state fed by Nova Sky; it never
    invents progress."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.run: AgentRun | None = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(7)
        head = QHBoxLayout()
        head.setSpacing(10)
        self.orb = ThinkingOrb(34)
        head.addWidget(self.orb)
        titles = QVBoxLayout()
        titles.setSpacing(1)
        self._title = QLabel("Agent run")
        self._title.setFont(_font(14, 700))
        self._title.setStyleSheet("color:#F8FAFC;")
        self._title.setWordWrap(True)
        self._status = QLabel("")
        self._status.setFont(_font(11, 500))
        self._status.setStyleSheet("color:#A5B4C4;")
        titles.addWidget(self._title)
        titles.addWidget(self._status)
        head.addLayout(titles, 1)
        lay.addLayout(head)
        self._steps_lay = QVBoxLayout()
        self._steps_lay.setSpacing(4)
        lay.addLayout(self._steps_lay)
        self._approval = QLabel("")
        self._approval.setFont(_font(12, 700))
        self._approval.setWordWrap(True)
        self._approval.setStyleSheet(
            "color:#FBBF24;background:rgba(245,158,11,0.12);"
            "border:1px solid rgba(245,158,11,0.55);"
            "border-radius:10px;padding:7px 10px;")
        self._approval.hide()
        lay.addWidget(self._approval)
        lay.addStretch(1)
        self._tick = QTimer(self)
        self._tick.timeout.connect(self._refresh_live)
        self.hide()

    # -- feeding real state ---------------------------------------
    def show_run(self, run: AgentRun) -> None:
        self.run = run
        self.show()
        self.raise_()
        self.refresh()

    def refresh(self) -> None:
        if self.run is None:
            return
        run = self.run
        self._title.setText(run.title)
        self.orb.set_state(run.orb_state)
        self._status.setText(
            f"{run.orb_state} · {run.seconds:.0f}s")
        # Rebuild step/tool rows (runs are small; honesty > cache).
        while self._steps_lay.count():
            item = self._steps_lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        marks = {"pending": "○", "running": "◐", "approval": "!",
                 "done": "✓", "error": "✕", "skipped": "–"}
        colours = {"pending": "#A5B4C4", "running": "#F8FAFC",
                   "approval": "#FBBF24", "done": "#86EFAC",
                   "error": "#FCA5A5", "skipped": "#64748B"}
        for step in run.steps:
            row = QLabel(f"{marks[step.status]}  {step.title}")
            row.setFont(_font(13, 700 if step.status == "running"
                              else 500))
            row.setWordWrap(True)
            row.setStyleSheet(
                f"color:{colours[step.status]};background:transparent;")
            self._steps_lay.addWidget(row)
            for tool in step.tools:
                card = ToolCallCard(tool)
                card.setContentsMargins(22, 0, 0, 0)
                self._steps_lay.addWidget(card)
        if run.approval_text:
            self._approval.setText(f"Approval: {run.approval_text}")
            self._approval.show()
        else:
            self._approval.hide()
        self.set_wait(run.seconds if run.finished is None else 0,
                      AMBER if run.orb_state == "approval" else CYAN)
        if run.finished is None and not self._tick.isActive():
            self._tick.start(500)
        if run.finished is not None:
            self._tick.stop()

    def _refresh_live(self) -> None:
        if self.run is not None and self.run.finished is None:
            self.refresh()


def pop_in(widget: QWidget, reduced_motion: bool = False) -> None:
    """Crafted panel-reveal: slide+fade in, instant if reduced."""
    if reduced_motion:
        widget.show()
        return
    widget.show()
    start = widget.geometry()
    widget.move(max(0, start.x() - 16), start.y())
    anim = QPropertyAnimation(widget, b"pos", widget)
    anim.setDuration(260)
    anim.setStartValue(widget.pos())
    anim.setEndValue(start.topLeft())
    anim.setEasingCurve(QEasingCurve.Type.OutCubic)
    anim.start(QPropertyAnimation.DeletionPolicy.DeleteWhenStopped)
    widget._pop_anim = anim  # keep alive until finished
