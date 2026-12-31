"""Wave Flow background widget (Day 7, Muhammad's 2026-12-17 order).

Paints slow navy/cyan fluid waves BEHIND the dashboard: a low-res
field image (nova.wave_flow maths, scaled up smooth = radial-blur
feel) plus translucent ribbon bands. Panels stay opaque on top, so
no text is ever cut, overlapped or made hard to read.

Motion reacts to Nova's state (idle slow/dim, listening alive,
thinking swirling, speaking fastest). Reduced motion: env
NOVA_REDUCED_MOTION=1 or 'wave flow off' — one static frame, no
timer. ~20 fps on a 160x90 field: cheap on any laptop.

Muhammad's 2026-12-21 order: ONLY these background animation
layers sit at 25% opacity over the solid near-black base, so the
waves show halka halka. The dashboard/UI above is a separate
widget tree and stays full-bright, completely unchanged.
"""

from __future__ import annotations

import os
import time

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QColor, QImage, QPainter, QPainterPath, QPixmap
from PyQt6.QtWidgets import QWidget

from ..wave_flow import color_at, field_value, params_for, ribbon_points

_FIELD_W, _FIELD_H = 160, 90

# Solid main background (Stonic BG #050508) — always full strength.
_BASE_COLOR = QColor(5, 5, 8)
# Animation layers only (field + ribbons + vignette): 25% opacity.
BACKGROUND_LAYER_OPACITY = 0.25


class WaveFlowBackground(QWidget):
    """Animated wave background; sits under every dashboard widget."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._state = "idle"
        self._phase = 2.4  # start mid-flow, never a flat first frame
        self._last_tick = time.monotonic()
        self._motion = os.environ.get("NOVA_REDUCED_MOTION", "") != "1"
        self._timer = QTimer(self)
        self._timer.setInterval(50)  # 20 fps, slow + smooth
        self._timer.timeout.connect(self._tick)
        if self._motion:
            self._timer.start()

    # -- controls ----------------------------------------------------
    def set_state(self, state: str) -> None:
        self._state = (state or "idle").lower()
        self.update()

    def set_motion(self, on: bool) -> None:
        self._motion = bool(on)
        self._last_tick = time.monotonic()
        if self._motion and not self._timer.isActive():
            self._timer.start()
        elif not self._motion:
            self._timer.stop()
        self.update()

    def motion_on(self) -> bool:
        return self._motion

    def set_phase(self, phase: float) -> None:
        """Deterministic frame (screenshots/tests)."""
        self._phase = float(phase)
        self.update()

    # -- painting ------------------------------------------------------
    def _tick(self) -> None:
        now = time.monotonic()
        dt = min(0.25, now - self._last_tick)
        self._last_tick = now
        self._phase += dt * params_for(self._state)["speed"]
        self.update()

    def _field_pixmap(self) -> QPixmap:
        img = QImage(_FIELD_W, _FIELD_H, QImage.Format.Format_RGB32)
        t, state = self._phase, self._state
        for j in range(_FIELD_H):
            y = j / (_FIELD_H - 1)
            for i in range(_FIELD_W):
                v = field_value(i / (_FIELD_W - 1), y, t, state)
                r, g, b = color_at(v, state)
                img.setPixel(i, j, (r << 16) | (g << 8) | b)
        return QPixmap.fromImage(img)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt naming
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        if w <= 0 or h <= 0:
            return
        # 1) Solid near-black main background, full strength.
        painter.fillRect(self.rect(), _BASE_COLOR)
        # 2) Animation layers only at 25% opacity over that base.
        #    Dashboard widgets paint separately above this widget,
        #    so their brightness/opacity is not affected at all.
        painter.setOpacity(BACKGROUND_LAYER_OPACITY)
        painter.drawPixmap(self.rect(), self._field_pixmap())
        # Translucent ribbon bands over the field (the lehren).
        bands = ((0.30, 46.0, 0.0, 26), (0.52, 58.0, 2.1, 20),
                 (0.74, 42.0, 4.2, 30))
        for frac, amp, phase, alpha in bands:
            pts = ribbon_points(w, h * frac, self._phase, phase=phase,
                                amplitude=amp, state=self._state)
            path = QPainterPath()
            path.moveTo(pts[0][0], pts[0][1])
            for x, y in pts[1:]:
                path.lineTo(x, y)
            path.lineTo(w, h)
            path.lineTo(0, h)
            path.closeSubpath()
            painter.fillPath(path, QColor(34, 211, 238, alpha))
        # Vignette: edges fall back to Stonic near-black.
        painter.fillRect(self.rect(), QColor(5, 5, 8, 70))
        painter.setOpacity(1.0)
        painter.end()
