"""Nova — front widgets: VoiceOrb and GlobeWidget.

VoiceOrb — ChatGPT-voice-mode style circle, agency cyan theme:
concentric animated rings, orbiting dot, glowing core with waveform
bars while speaking, slow pulse while listening. States: idle /
listening / thinking / speaking (set_state), audio level drives the
bars (set_audio_level).

GlobeWidget — the real rotating Earth from the NASA Blue Marble
equirectangular texture (assets/earth-texture.jpg), ported from
globe/globe-canvas.js: orthographic projection, 10°/s rotation
(≈36 s/turn), −12° tilt, atmosphere glow, drop shadow, transparent
background (the globe floats on the panel). Research dots
(set_dots([{lat, lon}])) project through the current rotation + tilt
and pulse on the front hemisphere only.

Frames are pre-rendered in a worker thread with Pillow (36 frames, one
every 10°) — pure-Python per-pixel sampling is too slow to run every
paint. Without Pillow, the widget draws a stylised sphere (gradient +
meridians) so the front still works.
"""

from __future__ import annotations

import math
import threading
from pathlib import Path

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import (QBrush, QColor, QFont, QLinearGradient, QPainter,
                         QPen, QPixmap, QRadialGradient)
from PyQt6.QtWidgets import QFrame, QPushButton, QWidget

from .theme import CYAN, NAVY, NAVY_2, display_font

# ── VoiceOrb ───────────────────────────────────────────────────────────────

class VoiceOrb(QWidget):
    """Animated voice orb: rings + orbiting dot + waveform core."""

    def __init__(self, parent=None, size: int = 220):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self._state = "idle"
        self._level = 0.0
        self._phase = 0.0
        # Five bars, like the original Stonic reference orb
        # (redesign-v2.html): the centre bar is tallest, the outer
        # bars shorter. Heights are driven ONLY by the real audio
        # level — no random motion, ever.
        self._bars = [0.2] * 5
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(50)

    def set_state(self, state: str) -> None:
        if state in ("idle", "listening", "thinking", "speaking"):
            self._state = state

    def set_audio_level(self, level: float) -> None:
        self._level = max(0.0, min(1.0, float(level)))

    def _tick(self) -> None:
        self._phase += 0.12
        # Bar profile: centre tallest. Deterministic — the same
        # state + level + tick count always gives the same bars.
        profile = (0.55, 0.8, 1.0, 0.8, 0.55)
        if self._state == "speaking":
            self._bars = [
                max(0.12, min(1.0,
                               0.18 + 0.82 * self._level * profile[i]
                               + 0.06 * math.sin(self._phase * 2.0 + i * 0.9)))
                for i in range(5)]
        elif self._state == "listening":
            self._bars = [0.28 + 0.12 * math.sin(self._phase + i * 0.7)
                          for i in range(5)]
        elif self._state == "thinking":
            self._bars = [0.20 + 0.07 * math.sin(self._phase * 0.6 + i)
                          for i in range(5)]
        else:  # idle — calm breathing, bars almost still
            self._bars = [0.16 + 0.04 * math.sin(self._phase * 0.5 + i * 0.8)
                          for i in range(5)]
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        cx = cy = self.width() / 2
        base_r = self.width() * 0.30
        pulse = 1.0 + 0.05 * math.sin(self._phase)
        if self._state == "listening":
            pulse = 1.0 + 0.08 * math.sin(self._phase * 0.8)
        elif self._state == "speaking":
            pulse = 1.0 + 0.06 * self._level
        # Outer rings.
        for i, (frac, alpha) in enumerate(((1.55, 0.10), (1.35, 0.18),
                                           (1.15, 0.30))):
            r = base_r * frac * (1.0 + 0.03 * math.sin(self._phase + i * 1.3))
            p.setPen(QPen(QColor(CYAN), 1))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setOpacity(alpha)
            p.drawEllipse(int(cx - r), int(cy - r), int(2 * r), int(2 * r))
        p.setOpacity(1.0)
        # Orbiting dot.
        ang = self._phase * 0.9
        ox = cx + math.cos(ang) * base_r * 1.35
        oy = cy + math.sin(ang) * base_r * 1.35
        p.setBrush(QBrush(QColor(CYAN)))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(int(ox - 4), int(oy - 4), 8, 8)
        # Glowing core.
        glow = QRadialGradient(cx, cy, base_r * pulse)
        glow.setColorAt(0.0, QColor(0, 200, 240, 220))
        glow.setColorAt(0.55, QColor(0, 140, 190, 160))
        glow.setColorAt(1.0, QColor(11, 30, 48, 0))
        p.setBrush(QBrush(glow))
        p.drawEllipse(int(cx - base_r * pulse), int(cy - base_r * pulse),
                      int(2 * base_r * pulse), int(2 * base_r * pulse))
        # ── Voice core: five waveform bars, ChatGPT-voice style ──────
        # The original Stonic reference (redesign-v2.html) has NO
        # person here — just the glowing orb with five bars in its
        # core, driven by the REAL audio level (set_audio_level, fed
        # from the TTS envelope and the Live audio chunks). A person
        # was drawn here by the Dec-5 front reset; Muhammad ordered
        # it removed (2026-12-06): person ki jagah ChatGPT jaisa
        # animation ho, usi design/style mein. Idle = bars almost
        # still + slow breathing; speaking = bars follow the level.
        n = len(self._bars)
        bar_w = 5
        gap = 4
        total = n * (bar_w + gap) - gap
        x0 = cx - total / 2
        max_h = base_r * pulse * 1.05
        p.setBrush(QBrush(QColor(250, 248, 244, 235)))
        for i, b in enumerate(self._bars):
            h = max(3.0, b * max_h)
            x = x0 + i * (bar_w + gap)
            p.drawRoundedRect(int(x), int(cy - h / 2), bar_w, int(h), 2, 2)


# ── GlobeWidget ────────────────────────────────────────────────────────────

class GlobeWidget(QWidget):
    """Rotating Earth globe (transparent background, research dots)."""

    def __init__(self, parent=None, size: int = 180):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self._frames: list[QPixmap] = []
        self._frame_idx = 0
        self._rotation_deg = -100.0
        self._dots: list[dict] = []
        self._ready = False
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._advance)
        self._timer.start(100)  # 10°/s -> one frame (10°) per 100 ms
        threading.Thread(target=self._prerender, daemon=True,
                         name="nova-globe-render").start()

    def set_dots(self, dots: list[dict]) -> None:
        """Research dots: [{lat, lon}] — count = number of new reports."""
        self._dots = list(dots or [])
        self.update()

    def set_rotation(self, deg: float) -> None:
        self._rotation_deg = float(deg) % 360.0
        self._frame_idx = int(self._rotation_deg // 10) % 36
        self.update()

    def _advance(self) -> None:
        self._rotation_deg = (self._rotation_deg + 1.0) % 360.0
        self._frame_idx = int(self._rotation_deg // 10) % 36
        self.update()

    def _prerender(self) -> None:
        """Pre-render 36 frames (every 10°) with Pillow. Falls back to
        the stylised sphere when Pillow or the texture is missing."""
        try:
            from pathlib import Path
            from PIL import Image
            tex_path = (Path(__file__).resolve().parent.parent.parent
                        / "assets" / "earth-texture.jpg")
            img = Image.open(tex_path).convert("RGB").resize((1024, 512))
            tex = img.tobytes()
            tw, th = 1024, 512
        except Exception:
            return
        size = self.width()
        radius = int(size * 0.44)
        cx = cy = size // 2
        tilt = math.radians(-12)
        cos_t, sin_t = math.cos(tilt), math.sin(tilt)
        frames = []
        for step in range(36):
            rot = math.radians(step * 10 - 100)
            frame = Image.new("RGBA", (size, size), (0, 0, 0, 0))
            px = frame.load()
            for y in range(size):
                dy = (y - cy) / radius
                if dy * dy > 1:
                    continue
                for x in range(size):
                    dx = (x - cx) / radius
                    d2 = dx * dx + dy * dy
                    if d2 > 1:
                        continue
                    dz = math.sqrt(1 - d2)
                    ny = dy * cos_t + dz * sin_t
                    nz = dz * cos_t - dy * sin_t
                    lat = math.asin(max(-1.0, min(1.0, ny)))
                    lon = math.atan2(dx, nz) + rot
                    u = (lon / (2 * math.pi)) % 1.0
                    v = 0.5 - lat / math.pi
                    tx = int(u * tw) % tw
                    ty = min(th - 1, max(0, int(v * th)))
                    ti = (ty * tw + tx) * 3
                    diff = dx * -0.42 + ny * -0.48 + nz * 0.78
                    bright = 0.62 + 0.38 * max(0.0, diff)
                    limb = 0.72 + 0.28 * dz
                    f = bright * limb * 1.32
                    px[x, y] = (min(255, int(tex[ti] * f) + 5),
                                min(255, int(tex[ti + 1] * f) + 5),
                                min(255, int(tex[ti + 2] * f) + 5), 255)
            frames.append(frame)
        # NOTE: QPixmap must be created on the GUI thread. The worker only
        # renders PIL frames; conversion happens lazily in paintEvent.
        self._pil_frames = frames
        self._pixmap_cache: dict[int, QPixmap] = {}
        self._ready = True
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        size = self.width()
        cx = cy = size / 2
        radius = size * 0.44
        # Atmosphere glow.
        glow = QRadialGradient(cx, cy, radius * 1.28)
        glow.setColorAt(0.0, QColor(56, 150, 255, 60))
        glow.setColorAt(0.55, QColor(56, 150, 255, 18))
        glow.setColorAt(1.0, QColor(56, 150, 255, 0))
        p.setBrush(QBrush(glow))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(int(cx - radius * 1.28), int(cy - radius * 1.28),
                      int(2 * radius * 1.28), int(2 * radius * 1.28))
        if self._ready and getattr(self, "_pil_frames", None):
            # Convert the current frame to a QPixmap on the GUI thread
            # (cached per frame index).
            pix = self._pixmap_cache.get(self._frame_idx)
            if pix is None:
                from PyQt6.QtGui import QImage
                frame = self._pil_frames[self._frame_idx]
                data = frame.tobytes("raw", "RGBA")
                qimg = QImage(data, size, size,
                              QImage.Format.Format_RGBA8888)
                pix = QPixmap.fromImage(qimg.copy())
                self._pixmap_cache[self._frame_idx] = pix
            p.drawPixmap(0, 0, pix)
        else:
            # Stylised fallback sphere (no Pillow / texture not ready yet).
            grad = QRadialGradient(cx - radius * 0.3, cy - radius * 0.3,
                                   radius * 1.2)
            grad.setColorAt(0.0, QColor(38, 90, 130))
            grad.setColorAt(1.0, QColor(11, 30, 48))
            p.setBrush(QBrush(grad))
            p.drawEllipse(int(cx - radius), int(cy - radius),
                          int(2 * radius), int(2 * radius))
            p.setPen(QPen(QColor(0, 200, 240, 120), 1))
            for k in range(-2, 3):
                p.drawArc(int(cx - radius + abs(k) * radius * 0.25),
                          int(cy - radius), int(2 * (radius - abs(k) * radius * 0.25)),
                          int(2 * radius), 0, 180 * 16)
        # Research dots (front hemisphere only).
        if self._dots:
            import time as _time
            rot = math.radians(self._rotation_deg)
            tilt = math.radians(-12)
            ct, st = math.cos(tilt), math.sin(tilt)
            now = _time.time()
            for i, d in enumerate(self._dots):
                lat_r = math.radians(d.get("lat", 0))
                lon_r = math.radians(d.get("lon", 0)) - rot
                ny = math.sin(lat_r)
                nz = math.cos(lat_r) * math.cos(lon_r)
                dx = math.cos(lat_r) * math.sin(lon_r)
                dy = ny * ct - nz * st
                dz = ny * st + nz * ct
                if dz <= 0.02:
                    continue
                sx = cx + dx * radius
                sy = cy + dy * radius
                pulse = 0.62 + 0.38 * math.sin(now * 2.2 + i * 1.7)
                p.setBrush(QBrush(QColor(0, 200, 240, int(55 * pulse))))
                p.drawEllipse(int(sx - radius * 0.07), int(sy - radius * 0.07),
                              int(radius * 0.14), int(radius * 0.14))
                p.setBrush(QBrush(QColor(0, 200, 240,
                                         int(140 + 115 * pulse))))
                p.drawEllipse(int(sx - 5), int(sy - 5), 10, 10)
                p.setBrush(QBrush(QColor(250, 248, 244,
                                         int(178 + 77 * pulse))))
                p.drawEllipse(int(sx - 2), int(sy - 2), 4, 4)


# ── ToggleSwitch (Stonic Awareness pill switch, front v7) ───────────────
# The mockup's Awareness control is a real iOS-style pill toggle
# (cyan track + white knob when ON, grey track when OFF) — not a text
# button. A QWidget (not a QPushButton): it paints the track + knob
# itself, keeps the isChecked()/setChecked()/toggled API the window
# and the tests already use, and only emits `toggled` on a real click
# (setChecked never emits — the Settings checkbox path must not
# bounce back through the toggle).

class ToggleSwitch(QWidget):
    """Pill toggle switch: cyan track + white knob when ON."""

    toggled = pyqtSignal(bool)

    def __init__(self, parent=None, checked: bool = True):
        super().__init__(parent)
        self.setFixedSize(34, 19)
        self._checked = bool(checked)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def isChecked(self) -> bool:
        return self._checked

    def setChecked(self, checked: bool) -> None:
        # Qt semantics: programmatic change emits toggled too, so
        # Awareness on/off works from code, not only mouse clicks.
        checked = bool(checked)
        if checked != self._checked:
            self._checked = checked
            self.update()
            self.toggled.emit(self._checked)

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt naming
        self.setChecked(not self._checked)
        super().mousePressEvent(event)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        track = QColor("#22D3EE") if self._checked else QColor("#2A3648")
        p.setBrush(QBrush(track))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(0, 0, w, h, h / 2, h / 2)
        knob_r = (h - 4) / 2
        kx = w - 2 - knob_r if self._checked else 2 + knob_r
        p.setBrush(QBrush(QColor("#FFFFFF")))
        p.drawEllipse(int(kx - knob_r), int(h / 2 - knob_r),
                      int(2 * knob_r), int(2 * knob_r))


# ── RailButton (Stonic rail pill, front v7) ───────────────────────────────
# The mockup's rail buttons are NOT rectangles: they are angled pills
# — gradient fill (colour 20% -> 5%), a 2px coloured left border, a
# pointed right edge (clip-path polygon, tip 16px), a 26px rounded
# icon box with the glyph, the name in bold with letter-spacing, and
# a 7px coloured dot at the right. Qt stylesheets cannot paint a
# pointed edge, so this QPushButton subclass paints itself.
#
# Modes (picked by MainWindow._fit_rail_buttons so the text never
# clips at narrow rails): "full" = icon box + name, "compact" =
# glyph + name as text, "name" = name only. .text() always stays
# the plain " glyph  NAME" (or the name) so the fit tests keep
# working; paintEvent draws from the stored fields.

class RailButton(QPushButton):
    """Angled rail pill with a pointed right edge (mockup v7)."""

    _TIP = 16

    def __init__(self, name: str, glyph: str, color: str, parent=None):
        super().__init__(parent)
        self._name = name
        self._glyph = glyph
        self._color = QColor(color)
        self._mode = "full"
        self.setFixedHeight(62)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet("background: transparent; border: none;")
        super().setText(name)

    def set_mode(self, mode: str, px: int) -> None:
        """Pick the display mode + font size (see _fit_rail_buttons)."""
        self._mode = mode if mode in ("full", "compact", "name") else "name"
        font = display_font(px, 700)
        font.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 112)
        self.setFont(font)
        # Text is always the plain name — the icon is painted
        # (professional line icon), never a glyph in the text.
        super().setText(self._name)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        tip = self._TIP
        from PyQt6.QtGui import QPolygonF
        from PyQt6.QtCore import QPointF
        poly = QPolygonF([
            QPointF(0, 0), QPointF(w - tip, 0), QPointF(w, h / 2),
            QPointF(w - tip, h), QPointF(0, h),
        ])
        grad = QLinearGradient(0, 0, w, 0)
        c = self._color
        grad.setColorAt(0.0, QColor(c.red(), c.green(), c.blue(), 51))
        grad.setColorAt(1.0, QColor(c.red(), c.green(), c.blue(), 13))
        p.setBrush(QBrush(grad))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawPolygon(poly)
        # 2px coloured left border.
        p.setPen(QPen(self._color, 2))
        p.drawLine(1, 0, 1, h)
        # Dot at the right (just left of the tip point).
        p.setBrush(QBrush(self._color))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(int(w - 20 - 3), int(h / 2 - 3), 7, 7)
        p.setFont(self.font())
        if self._mode == "full":
            # Icon box (26px, rounded 7) with a professional line
            # icon inside (2026-12-23 — no dingbat glyphs).
            iy = (h - 26) / 2
            p.setBrush(QBrush(QColor(c.red(), c.green(), c.blue(), 46)))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(14, int(iy), 26, 26, 7, 7)
            from .icons import draw_icon
            _icon_name = {"MEMORY": "memory", "SKILLS": "skills",
                          "CHARACTER": "character",
                          "SETTING": "settings"}.get(self._name,
                                                     "settings")
            draw_icon(p, _icon_name,
                      QRectF(18, iy + 4, 18, 18),
                      self._color.name(), width=1.9)
            p.setPen(QPen(QColor("#FFFFFF")))
            p.drawText(QRectF(51, 0, max(0, w - 51 - 28), h),
                       Qt.AlignmentFlag.AlignLeft
                       | Qt.AlignmentFlag.AlignVCenter, self._name)
        else:
            from .icons import draw_icon
            _icon_name = {"MEMORY": "memory", "SKILLS": "skills",
                          "CHARACTER": "character",
                          "SETTING": "settings"}.get(self._name,
                                                     "settings")
            draw_icon(p, _icon_name, QRectF(10, h / 2 - 8, 16, 16),
                      self._color.name(), width=1.9)
            p.setPen(QPen(QColor("#FFFFFF")))
            p.drawText(QRectF(32, 0, max(0, w - 32 - 28), h),
                       Qt.AlignmentFlag.AlignLeft
                       | Qt.AlignmentFlag.AlignVCenter, self.text())


# ── ChamferPanel ─────────────────────────────────────────────────────────
# Stonic's panels have CHAMFERED (cut) corners, thin cyan-ish borders
# and a slightly transparent dark fill — not big round corners.
# Qt stylesheets cannot paint a cut corner, so this QFrame paints
# its own 8-point polygon (4 corners cut by `cut` px) in paintEvent.
# Children are unaffected (the panel's own stylesheet is transparent,
# so nothing cascades onto labels inside it — the old unscoped
# `background/border/border-radius` rules painted a box around EVERY
# label in the panel, which is why the date, headings and pick titles
# all rendered inside their own little boxes).

class ChamferPanel(QFrame):
    """Dark panel with chamfered (cut) corners and a thin border.

    `corners` picks which corners are cut (default all four); the
    figure panel (front v7) cuts only top-left + bottom-right, like
    the mockup's polygon(16px 0, 100% 0, 100% calc(100% - 16px),
    calc(100% - 16px) 100%, 0 100%, 0 16px)."""

    def __init__(self, parent=None, cut: int = 12,
                 fill: str = "#0A0F16",
                 border: str = "#1A2432", border_width: int = 1,
                 corners: frozenset | None = None):
        super().__init__(parent)
        self._cut = cut
        self._fill = QColor(fill)
        self._border = QColor(border)
        self._border_width = border_width
        self._corners = corners if corners is not None else \
            frozenset({"tl", "tr", "br", "bl"})
        self.setStyleSheet("background: transparent; border: none;")

    def _polygon(self):
        from PyQt6.QtGui import QPolygonF
        from PyQt6.QtCore import QPointF
        w, h = self.width(), self.height()
        c = min(self._cut, w // 4, h // 4)
        cut = self._corners
        pts = [QPointF(c if "tl" in cut else 0, 0),
               QPointF(w - (c if "tr" in cut else 0), 0)]
        if "tr" in cut:
            pts.append(QPointF(w, c))
        pts.append(QPointF(w, h - (c if "br" in cut else 0)))
        if "br" in cut:
            pts.append(QPointF(w - c, h))
        pts.append(QPointF(c if "bl" in cut else 0, h))
        if "bl" in cut:
            pts.append(QPointF(0, h - c))
        if "tl" in cut:
            pts.append(QPointF(0, c))
        return QPolygonF(pts)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        poly = self._polygon()
        p.setBrush(QBrush(self._fill))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawPolygon(poly)
        if self._border_width > 0:
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(self._border, self._border_width))
            p.drawPolygon(poly)


# ── DottedGlobeWidget (YOUR WORLD) — REALISTIC Earth ───────────────────────
# 2026-12-23, Muhammad's order: "globe professional realistic full
# animation". The old cyan dot-matrix globe is replaced by a real
# textured Earth: the bundled NASA Blue Marble equirectangular
# texture (assets/earth-texture.jpg) is orthographically projected
# every frame with a PIL mesh warp (C-speed, ~5ms at 280px), so the
# planet rotates SMOOTHLY at ~30fps with correct continent shapes,
# ocean/land colour, polar caps, a -12° axial tilt, day-side
# shading + terminator falloff, specular highlight, atmosphere rim
# glow, a faint graticule, twinkling stars behind, the pulsing
# Pakistan home marker and research dots on the front hemisphere.
# Class name + API (set_size/set_dots/set_rotation/rotation_deg/
# _project/land_dot_count) are kept so the window and older tests
# keep working; land_dot_* now describe the faint graticule dots
# drawn over the texture. Without Pillow/texture it falls back to
# the shaded dotted sphere (never a blank box).

class DottedGlobeWidget(QWidget):
    """Realistic rotating Earth (YOUR WORLD panel)."""

    LAND_STEP_DEG = 3
    OCEAN_STEP_DEG = 6
    DENSE_STEP_DEG = 1.5
    LAND_RADIUS_FRAC = 0.011
    OCEAN_RADIUS_FRAC = 0.007
    # Initial rotation: centre longitude +20°E (Africa/Europe/Asia
    # facing the viewer, Pakistan marker visible on the right).
    INITIAL_ROTATION_DEG = -20.0
    # Smooth full animation: 0.16° every 33ms ≈ 4.8°/s, one full
    # turn in ~75s — calm and planet-like, never a jumpy slideshow.
    STEP_DEG = 0.16
    TICK_MS = 33
    TILT_DEG = -12.0

    _dense_land_cells: list[tuple[float, float]] | None = None
    _texture = None            # PIL Image 1024x512, loaded once
    _texture_tried = False

    def __init__(self, parent=None, size: int = 230):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self._rotation_deg = self.INITIAL_ROTATION_DEG
        self._dots: list[dict] = []
        self._phase = 0.0
        self._mesh = None
        self._mesh_size = 0
        self._shade_pix: QPixmap | None = None
        self._shade_size = 0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._advance)
        self._timer.start(self.TICK_MS)

    # -- public API (unchanged) -------------------------------------------
    def set_size(self, size: int) -> None:
        """Responsive resize (kept square)."""
        if size != self.width():
            self._mesh = None
            self._shade_pix = None
        self.setFixedSize(size, size)
        self.update()

    def set_dots(self, dots: list[dict]) -> None:
        self._dots = list(dots or [])
        self.update()

    def set_rotation(self, deg: float) -> None:
        self._rotation_deg = float(deg) % 360.0
        self.update()

    @property
    def rotation_deg(self) -> float:
        return self._rotation_deg

    @property
    def center_lon_deg(self) -> float:
        """Longitude facing the viewer right now."""
        return (-self._rotation_deg) % 360.0

    def _advance(self) -> None:
        self._rotation_deg = (self._rotation_deg
                              + self.STEP_DEG) % 360.0
        self._phase += 0.05
        self.update()

    def _project(self, lat_deg: float, lon_deg: float,
                 radius: float) -> tuple[float, float, float] | None:
        """Orthographic projection with -12° tilt. Returns
        (x, y, depth) in widget coords, or None behind the limb.
        Screen y grows DOWN, so north (positive lat) is up."""
        rot = math.radians(self._rotation_deg)
        tilt = math.radians(self.TILT_DEG)
        ct, st = math.cos(tilt), math.sin(tilt)
        lat = math.radians(lat_deg)
        lon = math.radians(lon_deg) + rot
        ny = math.sin(lat)
        nz = math.cos(lat) * math.cos(lon)
        dx = math.cos(lat) * math.sin(lon)
        # Rotate around the x-axis by the axial tilt.
        dy_up = ny * ct - nz * st
        dz = ny * st + nz * ct
        if dz <= 0.0:
            return None
        cx = cy = self.width() / 2
        return (cx + dx * radius, cy - dy_up * radius, dz)

    @classmethod
    def dense_land_cells(cls) -> list[tuple[float, float]]:
        if cls._dense_land_cells is None:
            from .landmask import LAT_MAX, LAT_MIN, is_land
            cells: list[tuple[float, float]] = []
            lat = LAT_MAX
            while lat >= LAT_MIN:
                lon = -180.0
                while lon < 180.0:
                    if is_land(lat, lon):
                        cells.append((lat, lon))
                    lon += cls.DENSE_STEP_DEG
                lat -= cls.DENSE_STEP_DEG
            cls._dense_land_cells = cells
        return cls._dense_land_cells

    def land_dot_radius_px(self, dz: float) -> float:
        radius = self.width() * 0.44
        dpr = max(1.0, float(self.devicePixelRatioF()))
        return radius * self.LAND_RADIUS_FRAC * (0.55 + 0.75 * dz) / dpr

    def land_dot_count(self) -> int:
        radius = self.width() * 0.44
        return sum(1 for lat, lon in self.dense_land_cells()
                   if self._project(lat, lon, radius) is not None)

    # -- realistic texture rendering --------------------------------------
    @classmethod
    def _load_texture(cls):
        if cls._texture_tried:
            return cls._texture
        cls._texture_tried = True
        try:
            from PIL import Image
            path = (Path(__file__).resolve().parent.parent.parent
                    / "assets" / "earth-texture.jpg")
            cls._texture = Image.open(path).convert("RGB").resize(
                (1024, 512), Image.LANCZOS)
        except Exception:
            cls._texture = None
        return cls._texture

    def _build_mesh(self, size: int):
        """PIL mesh: output disc grid -> equirect window coords.

        The source window is 180° wide (512px) x full height; only
        the window's left edge moves as the planet rotates, so the
        mesh itself is built once per widget size."""
        radius = size * 0.44
        cx = cy = size / 2
        tilt = math.radians(self.TILT_DEG)
        ct, st = math.cos(tilt), math.sin(tilt)
        cells = []
        n = 40
        x0, x1 = int(cx - radius), int(cx + radius)
        y0, y1 = int(cy - radius), int(cy + radius)
        for iy in range(n):
            for ix in range(n):
                tx0 = x0 + (x1 - x0) * ix // n
                tx1 = x0 + (x1 - x0) * (ix + 1) // n
                ty0 = y0 + (y1 - y0) * iy // n
                ty1 = y0 + (y1 - y0) * (iy + 1) // n
                quad = []
                for px, py in ((tx0, ty0), (tx0, ty1),
                               (tx1, ty1), (tx1, ty0)):
                    dx = (px - cx) / radius
                    dy = (py - cy) / radius      # down-positive
                    d2 = dx * dx + dy * dy
                    if d2 >= 0.998:
                        s = math.sqrt(0.998 / d2)
                        dx, dy, d2 = dx * s, dy * s, 0.998
                    dz = math.sqrt(max(0.0, 1.0 - d2))
                    ny = -dy * ct - dz * st      # north-up
                    nz = dz * ct - dy * st
                    lat = math.asin(max(-1.0, min(1.0, ny)))
                    lon_off = math.degrees(math.atan2(dx, nz))
                    quad += [(lon_off + 90.0) / 180.0 * 512.0,
                             (0.5 - lat / math.pi) * 512.0]
                cells.append(((tx0, ty0, tx1, ty1), tuple(quad)))
        return cells

    def _earth_pixmap(self, size: int) -> QPixmap | None:
        tex = self._load_texture()
        if tex is None:
            return None
        try:
            from PIL import Image
            from PyQt6.QtGui import QImage
            if self._mesh is None or self._mesh_size != size:
                self._mesh = self._build_mesh(size)
                self._mesh_size = size
            center_lon = -self._rotation_deg
            left = int(((center_lon - 90.0 + 180.0) % 360.0)
                       / 360.0 * 1024)
            win = Image.new("RGB", (512, 512))
            first = min(512, 1024 - left)
            win.paste(tex.crop((left, 0, left + first, 512)), (0, 0))
            if first < 512:
                win.paste(tex.crop((0, 0, 512 - first, 512)),
                          (first, 0))
            frame = win.transform((size, size), Image.MESH,
                                  self._mesh, Image.BILINEAR)
            qimg = QImage(frame.tobytes("raw", "RGB"), size, size,
                          size * 3, QImage.Format.Format_RGB888)
            return QPixmap.fromImage(qimg.copy())
        except Exception:
            return None

    def _shading_pixmap(self, size: int) -> QPixmap:
        """Day-side light, terminator + limb darkening, specular
        sheen — painted once per size, composited every frame."""
        if self._shade_pix is not None and self._shade_size == size:
            return self._shade_pix
        pix = QPixmap(size, size)
        pix.fill(Qt.GlobalColor.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        cx = cy = size / 2
        radius = size * 0.44
        # Clip to the disc so shading never spills outside.
        from PyQt6.QtGui import QPainterPath as _PP
        clip = _PP()
        clip.addEllipse(QRectF(cx - radius, cy - radius,
                               2 * radius, 2 * radius))
        p.setClipPath(clip)
        # Sun from upper-left: bright there, night falloff lower-right.
        light = QRadialGradient(cx - radius * 0.55,
                                cy - radius * 0.55, radius * 2.1)
        light.setColorAt(0.0, QColor(255, 255, 255, 46))
        light.setColorAt(0.45, QColor(255, 255, 255, 0))
        light.setColorAt(0.78, QColor(2, 6, 18, 66))
        light.setColorAt(1.0, QColor(1, 3, 12, 168))
        p.setBrush(QBrush(light))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(QRectF(cx - radius, cy - radius,
                             2 * radius, 2 * radius))
        # Specular ocean sheen.
        spec = QRadialGradient(cx - radius * 0.42,
                               cy - radius * 0.48, radius * 0.55)
        spec.setColorAt(0.0, QColor(190, 230, 255, 52))
        spec.setColorAt(1.0, QColor(190, 230, 255, 0))
        p.setBrush(QBrush(spec))
        p.drawEllipse(QRectF(cx - radius, cy - radius,
                             2 * radius, 2 * radius))
        p.setClipping(False)
        # Atmosphere rim: crisp cyan edge + outer glow ring.
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(96, 200, 255, 150), 1.4))
        p.drawEllipse(QRectF(cx - radius, cy - radius,
                             2 * radius, 2 * radius))
        p.setPen(QPen(QColor(56, 160, 255, 46), 5))
        p.drawEllipse(QRectF(cx - radius - 2.5, cy - radius - 2.5,
                             2 * radius + 5, 2 * radius + 5))
        p.end()
        self._shade_pix = pix
        self._shade_size = size
        return pix

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        size = self.width()
        cx = cy = size / 2
        radius = size * 0.44
        # Atmosphere glow behind the planet.
        glow = QRadialGradient(cx, cy, radius * 1.32)
        glow.setColorAt(0.0, QColor(56, 150, 255, 66))
        glow.setColorAt(0.62, QColor(56, 150, 255, 24))
        glow.setColorAt(1.0, QColor(56, 150, 255, 0))
        p.setBrush(QBrush(glow))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(QRectF(cx - radius * 1.32, cy - radius * 1.32,
                             2 * radius * 1.32, 2 * radius * 1.32))
        # Twinkling stars (deterministic golden-angle field).
        for i in range(42):
            a = i * 2.39996
            rr = radius * (1.06 + 0.30 * ((i * 37 % 100) / 100.0))
            sx, sy = cx + math.cos(a) * rr, cy + math.sin(a) * rr * 0.94
            if not (2 <= sx <= size - 2 and 2 <= sy <= size - 2):
                continue
            tw = 0.5 + 0.5 * math.sin(self._phase * 2.0 + i * 1.7)
            p.setBrush(QBrush(QColor(190, 225, 255,
                                     int(36 + 110 * tw))))
            r = 0.7 + 0.7 * tw
            p.drawEllipse(QRectF(sx - r, sy - r, 2 * r, 2 * r))
        # The planet itself.
        earth = self._earth_pixmap(size)
        if earth is not None:
            from PyQt6.QtGui import QPainterPath as _PP
            clip = _PP()
            clip.addEllipse(QRectF(cx - radius, cy - radius,
                                   2 * radius, 2 * radius))
            p.save()
            p.setClipPath(clip)
            p.drawPixmap(0, 0, earth)
            p.restore()
            p.drawPixmap(0, 0, self._shading_pixmap(size))
        else:
            # Fallback (no Pillow/texture): shaded sphere, honest.
            shade = QRadialGradient(cx - radius * 0.35,
                                    cy - radius * 0.35, radius * 1.15)
            shade.setColorAt(0.0, QColor(38, 90, 130))
            shade.setColorAt(1.0, QColor(8, 18, 32))
            p.setBrush(QBrush(shade))
            p.drawEllipse(QRectF(cx - radius, cy - radius,
                                 2 * radius, 2 * radius))
        # Faint graticule every 30° — professional chart feel.
        p.setBrush(Qt.BrushStyle.NoBrush)
        for lat_d in (-60, -30, 0, 30, 60):
            pts = [self._project(lat_d, lon_d, radius)
                   for lon_d in range(-180, 181, 4)]
            self._draw_polyline(p, pts, QColor(140, 220, 255, 34))
        for lon_d in range(-180, 180, 30):
            pts = [self._project(lat_d, lon_d, radius)
                   for lat_d in range(-84, 85, 4)]
            self._draw_polyline(p, pts, QColor(140, 220, 255, 26))
        # Pakistan home marker (lat 25, lon 67), pulsing.
        mk = self._project(25, 67, radius)
        if mk is not None:
            mx, my, _mz = mk
            pulse = 0.62 + 0.38 * math.sin(self._phase * 3.2)
            mg = QRadialGradient(mx, my, 24)
            mg.setColorAt(0.0, QColor(180, 240, 255,
                                      int(200 * pulse) + 40))
            mg.setColorAt(0.35, QColor(53, 211, 238, 110))
            mg.setColorAt(1.0, QColor(53, 211, 238, 0))
            p.setBrush(QBrush(mg))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(QRectF(mx - 24, my - 24, 48, 48))
            p.setBrush(QBrush(QColor(240, 252, 255)))
            p.drawEllipse(QRectF(mx - 3.5, my - 3.5, 7, 7))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(160, 235, 255,
                                  int(120 + 100 * pulse)), 1.4))
            ring = 7 + 5 * pulse
            p.drawEllipse(QRectF(mx - ring, my - ring,
                                 2 * ring, 2 * ring))
        # Research dots (front hemisphere only, pulsing).
        for i, d in enumerate(self._dots):
            proj = self._project(d.get("lat", 0), d.get("lon", 0),
                                 radius)
            if proj is None:
                continue
            sx, sy, _dz = proj
            pulse = 0.62 + 0.38 * math.sin(self._phase * 3.0 + i * 1.7)
            p.setBrush(QBrush(QColor(34, 211, 238, int(60 * pulse))))
            p.setPen(Qt.PenStyle.NoPen)
            rr = radius * 0.07
            p.drawEllipse(QRectF(sx - rr, sy - rr, 2 * rr, 2 * rr))
            p.setBrush(QBrush(QColor(255, 255, 255,
                                     int(150 + 105 * pulse))))
            p.drawEllipse(QRectF(sx - 3, sy - 3, 6, 6))

    @staticmethod
    def _draw_polyline(p, pts, color) -> None:
        p.setPen(QPen(color, 1))
        prev = None
        for pt in pts:
            if pt is None:
                prev = None
                continue
            if prev is not None:
                p.drawLine(QPointF(prev[0], prev[1]),
                           QPointF(pt[0], pt[1]))
            prev = pt


# ── EtherealFigure (Stonic centre — approved generated character) ─────────
# v4 (2026-12-07, Muhammad approved the front-v4 mockup): the centre
# figure is NO LONGER code-drawn ribbons. It is the approved AI-
# generated character image (assets/character.png, converted from the
# front-v4 mockup's webp): a smoky bust, face right-of-centre and
# half-hidden in smoke, ribbons of light flowing left, on a black
# background. The PNG carries the screen-blend conversion baked in:
# black -> transparent alpha (luminance mask), plus a radial feather
# at the edges, so the black background vanishes and there is NO box
# edge — the figure floats on the dark panel exactly like the mockup
# (object-fit cover, object-position 64% 32%).
#
# MOVEMENT (unchanged rule): the pose NEVER changes — the image is
# static, so the shimmer is a glow pulse + a 1.00-1.02 breathing
# scale of the whole image (done by resizing the destination rect,
# never a painter transform) + a slow opacity breath. Speaking =
# the REAL audio level (RMS per 100 ms) raises brightness/glow.
# Idle = calm breathing only. Fully deterministic — same level +
# tick count always gives the same frame (no random module
# anywhere). This image is Nova's OWN generated character asset,
# not a Stonic image or asset copy.

CHARACTER_PNG = (Path(__file__).resolve().parent.parent.parent
                 / "assets" / "character.png")


class EtherealFigure(QWidget):
    """Smoky generated-character bust, animated by the real audio level."""

    # Face anchor inside the source image (fraction of image size),
    # measured on the approved character.png: the pale oval face
    # spans x 0.55-0.72, y 0.25-0.45, so its centre is (0.64, 0.35).
    _FACE_FX = 0.64
    _FACE_FY = 0.35
    # Face bounding box inside the source image (fractions), measured
    # on character.png — used by face_box() and the framing tests so
    # the WHOLE face (not just its centre) must stay inside the
    # widget at every panel size.
    _FACE_BOX = (0.55, 0.25, 0.72, 0.45)
    # Cover-crop anchor, matching the mockup's object-position 64% 32%.
    _ANCHOR_X = 0.64
    _ANCHOR_Y = 0.32
    # Cover-crop zoom (front v7): 1.00x — the mockup draws the image
    # cover (object-fit: cover), filling the whole panel edge to
    # edge; the v5 0.85x left dark gaps at the panel sides on wide
    # panels. At 1.00x the face box still sits fully inside at every
    # panel size (TestFigureFaceFraming) — face top ~13-19%, bottom
    # ~60-70%, face x 55-72% — the mockup's framing.
    _ZOOM = 1.0

    def __init__(self, parent=None, size: int = 340):
        super().__init__(parent)
        self.setMinimumSize(size, size)
        self._state = "idle"
        self._level = 0.0
        self._phase = 0.0
        self._glow = 0.70
        self._wisp_amp = 0.30
        self._scale = 1.01
        # v7: idle ~0.98, and the pixmap itself is brightened 1.3x
        # at load (the mockup's filter: brightness(1.3)
        # contrast(1.06)) — the figure reads bright + glowing
        # against the dark panel, like the mockup.
        self._opacity = 0.98
        self._pixmap = self._load_pixmap()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(50)

    @staticmethod
    def _load_pixmap() -> QPixmap:
        """character.png brightened like the mockup's CSS filter
        (brightness(1.3) contrast(1.06)), done once at load with
        Pillow. Only the RGB channels change — the baked alpha
        (black -> transparent) is untouched, so the figure still
        floats with no box edge. Falls back to the plain pixmap
        without Pillow. Lives on the class so the figure-source
        tests can see that ONLY this approved asset is loaded."""
        try:
            from PIL import Image, ImageEnhance
            from PyQt6.QtGui import QImage
            img = Image.open(str(CHARACTER_PNG)).convert("RGBA")
            img = ImageEnhance.Brightness(img).enhance(1.3)
            img = ImageEnhance.Contrast(img).enhance(1.06)
            qimg = QImage(img.tobytes("raw", "RGBA"), img.width,
                          img.height, QImage.Format.Format_RGBA8888)
            pix = QPixmap.fromImage(qimg.copy())
            if not pix.isNull():
                return pix
        except Exception:
            pass
        return QPixmap(str(CHARACTER_PNG))

    def set_state(self, state: str) -> None:
        if state in ("idle", "listening", "thinking", "speaking"):
            self._state = state

    def set_audio_level(self, level: float) -> None:
        self._level = max(0.0, min(1.0, float(level)))

    def _tick(self) -> None:
        self._phase += 0.09
        breathe = math.sin(self._phase * 0.5)
        if self._state == "speaking":
            self._glow = 0.68 + 0.35 * self._level + 0.04 * breathe
            self._wisp_amp = 0.35 + 0.65 * self._level
            self._opacity = 0.98 + 0.02 * self._level
            self._scale = 1.01 + 0.01 * breathe + 0.005 * self._level
        elif self._state == "listening":
            self._glow = 0.70 + 0.08 * math.sin(self._phase * 0.8)
            self._wisp_amp = 0.38 + 0.08 * math.sin(self._phase * 0.8)
            self._opacity = 0.98 + 0.02 * breathe
            self._scale = 1.01 + 0.008 * breathe
        elif self._state == "thinking":
            self._glow = 0.66 + 0.06 * math.sin(self._phase * 0.6)
            self._wisp_amp = 0.34 + 0.06 * math.sin(self._phase * 0.6)
            self._opacity = 0.97 + 0.02 * breathe
            self._scale = 1.01 + 0.008 * breathe
        else:  # idle — calm breathing only
            self._glow = 0.70 + 0.05 * breathe
            self._wisp_amp = 0.30 + 0.05 * breathe
            self._opacity = 0.98 + 0.02 * breathe
            self._scale = 1.01 + 0.01 * breathe
        # The breathing scale is 1.00-1.02 by contract — clamp it.
        self._scale = max(1.0, min(1.02, self._scale))
        self.update()

    def _dest_rect(self) -> QRectF:
        """Cover-crop destination rect of the image in widget coords
        (base cover scale x the v5 _ZOOM, so the bust fills the
        wide panel like the mockup)."""
        w, h = self.width(), self.height()
        iw, ih = self._pixmap.width(), self._pixmap.height()
        scale = max(w / iw, h / ih) * self._scale * self._ZOOM
        dw, dh = iw * scale, ih * scale
        return QRectF((w - dw) * self._ANCHOR_X,
                      (h - dh) * self._ANCHOR_Y, dw, dh)

    def face_point(self) -> tuple[float, float]:
        """Widget coords of the face centre inside the drawn image."""
        r = self._dest_rect()
        return (r.x() + self._FACE_FX * r.width(),
                r.y() + self._FACE_FY * r.height())

    def face_box(self) -> tuple[float, float, float, float]:
        """Widget coords of the whole face oval (left, top, right,
        bottom) inside the drawn image — the framing contract: this
        box must stay fully inside the widget, with a clear margin
        above it, at every panel size."""
        r = self._dest_rect()
        x0, y0, x1, y1 = self._FACE_BOX
        return (r.x() + x0 * r.width(), r.y() + y0 * r.height(),
                r.x() + x1 * r.width(), r.y() + y1 * r.height())

    def figure_bounds(self) -> tuple[float, float, float, float]:
        """Widget-space bounding box of the VISIBLE figure (the image
        dest rect clipped to the widget — cover-crop may extend past
        the edges, but only the visible part counts)."""
        r = self._dest_rect()
        x0 = max(0.0, r.x())
        y0 = max(0.0, r.y())
        x1 = min(float(self.width()), r.x() + r.width())
        y1 = min(float(self.height()), r.y() + r.height())
        return (x0, y0, x1, y1)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        w, h = self.width(), self.height()
        ph = self._phase

        # No grid: the front-v7 mockup's figure panel is a smooth
        # dark gradient with only the glow behind the figure (the
        # faint grid was a v4 Stonic guess — the mockup shows none).

        if self._pixmap.isNull():
            return
        rect = self._dest_rect()
        fx, fy = self.face_point()

        # Halo glow behind the head (grows with the audio level;
        # subtly pulses even at idle — the breathing hologram).
        glow_r = rect.width() * 0.17 * (0.9 + 0.35 * self._glow)
        glow = QRadialGradient(fx, fy, glow_r)
        glow.setColorAt(0.0, QColor(34, 211, 238, int(150 * self._glow)))
        glow.setColorAt(0.55, QColor(34, 211, 238, int(58 * self._glow)))
        glow.setColorAt(1.0, QColor(34, 211, 238, 0))
        p.setBrush(QBrush(glow))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(int(fx - glow_r), int(fy - glow_r),
                      int(2 * glow_r), int(2 * glow_r))

        # The character itself: pre-multiplied-alpha PNG (black
        # background already transparent), drawn cover-crop at the
        # mockup's anchor, breathing 1.00-1.02 via the dest rect.
        # Opacity breathes slowly at idle and rises with the real
        # audio level while speaking — the pose never changes.
        p.setOpacity(max(0.0, min(1.0, self._opacity)))
        p.drawPixmap(rect, self._pixmap, QRectF(self._pixmap.rect()))
        p.setOpacity(1.0)

        # Particle dots: deterministic golden-angle spread, twinkling
        # with sin(phase + i) — the only moving specks; the figure
        # itself stays put.
        for i in range(36):
            a = i * 2.39996
            rr = (0.35 + 0.65 * ((i * 37 % 100) / 100.0)) \
                * rect.width() * 0.40
            px = fx + math.cos(a) * rr * 1.05
            py = fy + math.sin(a) * rr * 0.95 - 8
            tw = 0.5 + 0.5 * math.sin(ph * 1.4 + i * 0.9)
            alpha = int(20 + 90 * tw * (0.5 + 0.5 * self._glow))
            r = 1.0 + 1.2 * tw
            p.setBrush(QBrush(QColor(180, 235, 245, alpha)))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(int(px - r), int(py - r), int(2 * r), int(2 * r))


# ── IsometricHubWidget (Visual Hub graphic, drawn in code) ─────────────────
# Three stacked isometric planes, like the reference: TOP plane with
# a 3D bar chart (real boxes: top face + two side faces), MIDDLE
# plane with a line chart + two small panels, BOTTOM plane with a
# dot grid. Cyan wireframe, drawn with polygons, no image.

class IsometricHubWidget(QWidget):
    """Isometric wireframe graphic for the Visual Hub."""

    # The three stacked layers (top bars / middle chart / bottom grid).
    LAYERS = 3
    LAYER_Z = (52, 0, -52)

    # Bar chart on the top plane: (x, y, height).
    BARS = ((-60, -40, 18), (-28, -40, 30), (4, -40, 24), (36, -40, 42))

    def __init__(self, parent=None):
        super().__init__(parent)
        # v5: shorter (was 220x220) — the hub ran out of room at
        # 1080px on Windows fonts; the graphic is decoration, the
        # four suggestion lines are the content that must fit.
        self.setMinimumSize(220, 180)
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(120)

    def _tick(self) -> None:
        self._phase += 0.12
        self.update()

    def _iso(self, cx: float, cy: float, x: float, y: float, z: float,
             s: float) -> tuple[float, float]:
        """Isometric projection: x right-down, y left-down, z up."""
        return (cx + (x - y) * 0.866 * s, cy + (x + y) * 0.5 * s - z * s)

    def _diamond(self, p, cx, cy, hw, hd, z, s, fill, pen):
        from PyQt6.QtGui import QPolygonF
        from PyQt6.QtCore import QPointF
        pts = [self._iso(cx, cy, -hw, -hd, z, s),
               self._iso(cx, cy, hw, -hd, z, s),
               self._iso(cx, cy, hw, hd, z, s),
               self._iso(cx, cy, -hw, hd, z, s)]
        poly = QPolygonF([QPointF(a, b) for a, b in pts])
        p.setBrush(QBrush(fill))
        p.setPen(pen)
        p.drawPolygon(poly)
        return pts

    def _box(self, p, cx, cy, bx, by, bw, bd, bh, z, s) -> None:
        """A 3D bar: top diamond + left + right faces, wireframe."""
        from PyQt6.QtGui import QPolygonF
        from PyQt6.QtCore import QPointF
        top = [self._iso(cx, cy, bx, by, z + bh, s),
               self._iso(cx, cy, bx + bw, by, z + bh, s),
               self._iso(cx, cy, bx + bw, by + bd, z + bh, s),
               self._iso(cx, cy, bx, by + bd, z + bh, s)]
        base = [self._iso(cx, cy, bx, by, z, s),
                self._iso(cx, cy, bx + bw, by, z, s),
                self._iso(cx, cy, bx + bw, by + bd, z, s),
                self._iso(cx, cy, bx, by + bd, z, s)]
        faces = [
            # Right face (bx+bw edge).
            ([top[1], top[2], base[2], base[1]],
             QColor(34, 211, 238, 34)),
            # Left face (by+bd edge).
            ([top[2], top[3], base[3], base[2]],
             QColor(34, 211, 238, 18)),
            # Top face.
            (top, QColor(34, 211, 238, 88)),
        ]
        pen = QPen(QColor(34, 211, 238, 215), 1.2)
        for pts, fill in faces:
            poly = QPolygonF([QPointF(a, b) for a, b in pts])
            p.setBrush(QBrush(fill))
            p.setPen(pen)
            p.drawPolygon(poly)
        # Bright dot on the bar's top corner.
        p.setBrush(QBrush(QColor(34, 211, 238, 230)))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(int(top[2][0] - 3), int(top[2][1] - 3), 6, 6)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        cx, cy = w / 2, h * 0.52
        s = min(w, h) / 300.0
        pulse = 0.5 + 0.5 * math.sin(self._phase)
        pen = QPen(QColor(34, 211, 238, 190), 1.2)
        faint = QPen(QColor(34, 211, 238, 110), 1.0)
        # Bottom plane: dotted grid.
        self._diamond(p, cx, cy, 95, 95, self.LAYER_Z[2], s,
                      QColor(34, 211, 238, 10), faint)
        for gx in range(-80, 81, 20):
            for gy in range(-80, 81, 20):
                x, y = self._iso(cx, cy, gx, gy, self.LAYER_Z[2], s)
                p.setBrush(QBrush(QColor(34, 211, 238,
                                         int(50 + 60 * pulse))))
                p.setPen(Qt.PenStyle.NoPen)
                p.drawEllipse(int(x - 1.5), int(y - 1.5), 3, 3)
        # Middle plane: line chart + two small panels.
        self._diamond(p, cx, cy, 95, 95, self.LAYER_Z[1], s,
                      QColor(34, 211, 238, 16), pen)
        # Small panels (rectangles on the plane).
        for px0, py0, pw, pd in ((-78, 18, 52, 34), (30, 30, 48, 30)):
            corners = [self._iso(cx, cy, px0, py0, 0, s),
                       self._iso(cx, cy, px0 + pw, py0, 0, s),
                       self._iso(cx, cy, px0 + pw, py0 + pd, 0, s),
                       self._iso(cx, cy, px0, py0 + pd, 0, s)]
            from PyQt6.QtGui import QPolygonF
            from PyQt6.QtCore import QPointF
            poly = QPolygonF([QPointF(a, b) for a, b in corners])
            p.setBrush(QBrush(QColor(34, 211, 238, 26)))
            p.setPen(QPen(QColor(34, 211, 238, 170), 1.0))
            p.drawPolygon(poly)
        line_pts = [(-70, -30), (-35, -45), (0, -10),
                    (35, -35), (70, -5)]
        prev = None
        for lx, ly in line_pts:
            x, y = self._iso(cx, cy, lx, ly, 0, s)
            if prev is not None:
                p.setPen(QPen(QColor(34, 211, 238, 220), 1.6))
                p.drawLine(int(prev[0]), int(prev[1]), int(x), int(y))
            p.setBrush(QBrush(QColor(34, 211, 238, 230)))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(int(x - 3), int(y - 3), 6, 6)
            prev = (x, y)
        # Top plane: 3D bar chart (4 boxes of rising height).
        self._diamond(p, cx, cy, 95, 95, self.LAYER_Z[0], s,
                      QColor(34, 211, 238, 22), pen)
        for bx, by, bh in self.BARS:
            self._box(p, cx, cy, bx, by, 22, 22, bh,
                      self.LAYER_Z[0], s)
        # Corner ticks on the top plane.
        for tx, ty in ((-95, -95), (95, -95), (95, 95), (-95, 95)):
            x, y = self._iso(cx, cy, tx, ty, self.LAYER_Z[0], s)
            p.setPen(QPen(QColor(34, 211, 238, 220), 1.6))
            p.drawLine(int(x - 6), int(y), int(x + 6), int(y))
            p.drawLine(int(x), int(y - 6), int(x), int(y + 6))


# ── HubSuggestionButton (Visual Hub row, front v7) ───────────────────────
# The mockup's hub rows are "01  Draw a SpaceX Starship blueprint"
# with the number in cyan and the text in light grey. QPushButton
# does NOT render rich-text HTML here (it shows the raw tags), so
# this subclass keeps PLAIN text ("01   ...") for .text()/sizeHint
# and paints the two runs itself: cyan number, grey text, bottom
# border. No HTML anywhere near a button again.

class HubSuggestionButton(QPushButton):
    """Visual Hub suggestion row: cyan number + text, painted."""

    def __init__(self, number: str, text: str, parent=None):
        super().__init__(parent)
        self._number = number
        self._text = text
        super().setText(f"{number}  {text}")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet("background: transparent; border: none;")

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        p.setPen(QPen(QColor("#1A2432"), 1))
        p.drawLine(0, h - 1, w, h - 1)
        p.setFont(self.font())
        fm = p.fontMetrics()
        num_w = fm.horizontalAdvance(self._number)
        p.setPen(QPen(QColor("#22D3EE")))
        p.drawText(QRectF(2, 0, num_w, h),
                   Qt.AlignmentFlag.AlignLeft
                   | Qt.AlignmentFlag.AlignVCenter, self._number)
        p.setPen(QPen(QColor("#d1d5db")))
        p.drawText(QRectF(2 + num_w + 12, 0, max(0, w - num_w - 14), h),
                   Qt.AlignmentFlag.AlignLeft
                   | Qt.AlignmentFlag.AlignVCenter, self._text)


# ── ConnectorStrip (rail -> figure coloured lines) ─────────────────────────
# Paints one angled polyline per rail button, from the button's right
# edge to the figure panel's left edge, in the rail item's colour.
# Geometry is read live from the buttons/panel (mapTo), so the lines
# stay attached even if the layout shifts.

class ConnectorStrip(QWidget):
    """Coloured angled connector lines between the rail and the figure."""

    def __init__(self, parent=None, rail_buttons=None, target=None,
                 colors=None):
        super().__init__(parent)
        self.setFixedWidth(56)
        self.rail_buttons = rail_buttons or {}
        self.target = target
        self.colors = colors or {}
        self._order = ["MEMORY", "SKILLS", "CHARACTER", "SETTING"]

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.target is None or not self.isVisible():
            return
        # NOTE: QWidget.mapTo(other) needs `other` to be an ANCESTOR
        # of the caller — siblings cannot mapTo each other (Qt prints
        # "parent must be in parent hierarchy"). Use the global
        # coordinate route instead: mapToGlobal + mapFromGlobal.
        from PyQt6.QtCore import QPoint
        try:
            _t = self.mapFromGlobal(self.target.mapToGlobal(
                QPoint(self.target.width() // 2,
                       self.target.height() // 2)))
            tcy = _t.y()
        except Exception:
            return
        n = len(self._order)
        for i, name in enumerate(self._order):
            btn = self.rail_buttons.get(name)
            if btn is None or not btn.isVisible():
                continue
            if self.window() is None or btn.window() is not self.window():
                continue
            try:
                y1 = self.mapFromGlobal(
                    btn.mapToGlobal(QPoint(0, btn.height() // 2))).y()
            except Exception:
                continue
            # Fan the target ends out around the panel centre.
            spread = (i - (n - 1) / 2) * 52
            y2 = tcy + spread
            y1 = int(max(4, min(self.height() - 4, y1)))
            y2 = int(max(4, min(self.height() - 4, y2)))
            color = QColor(self.colors.get(name, "#22D3EE"))
            pen = QPen(color, 2)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            w = self.width()
            p.drawLine(0, y1, int(w * 0.32), y1)
            p.drawLine(int(w * 0.32), y1, int(w * 0.68), y2)
            p.drawLine(int(w * 0.68), y2, w, y2)
            p.setBrush(QBrush(color))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(0, y1 - 3, 6, 6)
            # Dot at the figure-panel end too (the mockup has one
            # at both ends of every wire).
            p.drawEllipse(w - 6, y2 - 3, 6, 6)


# ── RobotIconWidget (right panel, drawn in code) ───────────────────────────

class RobotIconWidget(QWidget):
    """Small robot head icon (SYSTEM READY panel), drawn in code."""

    def __init__(self, parent=None, size: int = 64):
        super().__init__(parent)
        self.setFixedSize(size, size)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = h = self.width()
        cx, cy = w / 2, h / 2 + 4
        # Halo circle.
        p.setPen(QPen(QColor(34, 211, 238, 90), 1))
        p.setBrush(QBrush(QColor(34, 211, 238, 12)))
        p.drawEllipse(2, 2, w - 4, h - 4)
        # Antenna.
        p.setPen(QPen(QColor(34, 211, 238, 220), 2))
        p.drawLine(int(cx), int(cy - 16), int(cx), int(cy - 24))
        p.setBrush(QBrush(QColor(34, 211, 238, 230)))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(int(cx - 3), int(cy - 28), 6, 6)
        # Head.
        p.setPen(QPen(QColor(34, 211, 238, 220), 2))
        p.setBrush(QBrush(QColor(14, 22, 32, 255)))
        p.drawRoundedRect(int(cx - 16), int(cy - 16), 32, 26, 8, 8)
        # Ears.
        p.drawRoundedRect(int(cx - 21), int(cy - 8), 5, 10, 2, 2)
        p.drawRoundedRect(int(cx + 16), int(cy - 8), 5, 10, 2, 2)
        # Eyes.
        p.setBrush(QBrush(QColor(34, 211, 238, 240)))
        p.drawEllipse(int(cx - 9), int(cy - 8), 5, 5)
        p.drawEllipse(int(cx + 4), int(cy - 8), 5, 5)
        # Mouth grille.
        p.setPen(QPen(QColor(138, 148, 166, 200), 1.5))
        for dx in (-6, 0, 6):
            p.drawLine(int(cx + dx), int(cy + 4), int(cx + dx), int(cy + 8))


# ── TraceNodesWidget (Day 22, Kalmex visual andaaz, own code) ─────────────

class TraceNodesWidget(QWidget):
    """Step-by-step trace board: dark visualization, glowing
    nodes, connecting line, red fail state. Steps asal trace se
    aate hain — jo qadam hua wohi dikhta hai."""

    ROW_H = 44

    def __init__(self, row: dict, parent=None):
        super().__init__(parent)
        self._row = row or {}
        self._steps = self._row.get("steps", [])
        self.setMinimumHeight(64 + self.ROW_H * max(1, len(self._steps)))
        self.setMinimumWidth(320)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        # Dark visualization panel.
        p.setPen(QPen(QColor(34, 211, 238, 90), 1))
        p.setBrush(QBrush(QColor(8, 14, 22, 235)))
        p.drawRoundedRect(QRectF(0.5, 0.5, w - 1, h - 1), 12, 12)
        # Header.
        p.setPen(QColor(255, 255, 255))
        p.setFont(display_font(12))
        title = f"Trace {self._row.get('id', '')} — jawab kaise bana"
        p.drawText(QRectF(16, 10, w - 32, 22),
                   Qt.AlignmentFlag.AlignLeft, title)
        p.setPen(QColor(156, 163, 175))
        p.setFont(display_font(9))
        sub = (f"\"{self._row.get('question', '')[:70]}\" · "
               f"{self._row.get('duration_ms', 0)}ms · "
               f"{self._row.get('outcome', '')}"
               + (" · fallback hua"
                  if self._row.get("fallback_used") else ""))
        p.drawText(QRectF(16, 32, w - 32, 18),
                   Qt.AlignmentFlag.AlignLeft, sub)
        # Connecting line + glowing nodes.
        x = 30
        y0 = 64 + self.ROW_H // 2
        if len(self._steps) > 1:
            p.setPen(QPen(QColor(34, 211, 238, 110), 2))
            p.drawLine(x, y0, x,
                       y0 + self.ROW_H * (len(self._steps) - 1))
        for i, s in enumerate(self._steps):
            cy = y0 + i * self.ROW_H
            failed = s.get("status") == "failed"
            running = s.get("status") == "running"
            core = (QColor(239, 68, 68) if failed else
                    QColor(250, 204, 21) if running else
                    QColor(34, 211, 238))
            # Glow halo, then core node.
            for r, alpha in ((16, 40), (11, 80)):
                glow = QColor(core)
                glow.setAlpha(alpha)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QBrush(glow))
                p.drawEllipse(QPointF(x, cy), r, r)
            p.setBrush(QBrush(core))
            p.drawEllipse(QPointF(x, cy), 6, 6)
            p.setBrush(QBrush(QColor(255, 255, 255, 220)))
            p.drawEllipse(QPointF(x, cy), 2.2, 2.2)
            # Label + detail/model + timing.
            p.setPen(QColor(239, 68, 68) if failed
                     else QColor(255, 255, 255))
            p.setFont(display_font(11))
            label = s.get("label", "")
            p.drawText(QRectF(x + 24, cy - 16, w - x - 90, 20),
                       Qt.AlignmentFlag.AlignLeft, label)
            detail = s.get("detail", "")
            if s.get("model"):
                detail = (f"[{s['model']}] " + detail).strip()
            if detail:
                p.setPen(QColor(156, 163, 175))
                p.setFont(display_font(9))
                p.drawText(QRectF(x + 24, cy + 2, w - x - 90, 18),
                           Qt.AlignmentFlag.AlignLeft, detail[:80])
            p.setPen(QColor(156, 163, 175))
            p.setFont(display_font(9))
            p.drawText(QRectF(w - 76, cy - 9, 60, 18),
                       Qt.AlignmentFlag.AlignRight,
                       f"{s.get('at_ms', 0)}ms")
        p.end()

# ── TeamCardsWidget (Day 24, 7-agent team board, own code) ──────────────────

class TeamCardsWidget(QWidget):
    """Saat agents cards: naam, role, halat, akhri draft.
    CEO faisla pending ho to approval gate saaf dikhta hai."""

    CARD_H = 58

    def __init__(self, data: dict, parent=None):
        super().__init__(parent)
        self._cards = (data or {}).get("cards", [])
        self._pending = bool((data or {}).get("decision_pending"))
        self.setMinimumHeight(64 + self.CARD_H * max(1, len(self._cards))
                              + (30 if self._pending else 8))
        self.setMinimumWidth(300)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        p.setPen(QPen(QColor(34, 211, 238, 90), 1))
        p.setBrush(QBrush(QColor(8, 14, 22, 235)))
        p.drawRoundedRect(QRectF(0.5, 0.5, w - 1, h - 1), 12, 12)
        p.setPen(QColor(255, 255, 255))
        p.setFont(display_font(12))
        p.drawText(QRectF(16, 10, w - 32, 22),
                   Qt.AlignmentFlag.AlignLeft,
                   "7-Agent Team — boss Muhammad, AI sirf draft")
        colors = {"faisla_chahiye": QColor(245, 158, 11),
                  "working": QColor(56, 189, 248),
                  "done": QColor(52, 211, 153),
                  "intezar": QColor(156, 163, 175)}
        labels = {"faisla_chahiye": "FAISLA CHAHIYE",
                  "working": "KAAM KAR RAHA", "done": "DONE",
                  "intezar": "INTEZAR"}
        y = 44
        for c in self._cards:
            col = colors.get(c.get("state"), colors["intezar"])
            p.setPen(QPen(QColor(255, 255, 255, 28), 1))
            p.setBrush(QBrush(QColor(255, 255, 255, 10)))
            p.drawRoundedRect(QRectF(12, y, w - 24, self.CARD_H - 8),
                              8, 8)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QBrush(col))
            p.drawEllipse(QPointF(28, y + 16), 5, 5)
            p.setPen(QColor(255, 255, 255))
            p.setFont(display_font(11))
            p.drawText(QRectF(42, y + 4, w - 175, 20),
                       Qt.AlignmentFlag.AlignLeft,
                       f"{c.get('name','')} — "
                       f"{str(c.get('role',''))[:24]}")
            p.setPen(col)
            p.setFont(display_font(9))
            p.drawText(QRectF(w - 150, y + 6, 132, 18),
                       Qt.AlignmentFlag.AlignRight,
                       labels.get(c.get("state"), ""))
            p.setPen(QColor(156, 163, 175))
            p.setFont(display_font(9))
            p.drawText(QRectF(42, y + 26, w - 60, 18),
                       Qt.AlignmentFlag.AlignLeft,
                       str(c.get("summary", ""))[:78])
            y += self.CARD_H
        if self._pending:
            p.setPen(QColor(245, 158, 11))
            p.setFont(display_font(10))
            p.drawText(QRectF(16, y + 2, w - 32, 22),
                       Qt.AlignmentFlag.AlignLeft,
                       "Approval gate: 'team approve' / 'team reject'"
                       " — baghair faisle kuch aage nahi")
        p.end()


class HomeDashboardWidget(QWidget):
    """Home screen board (Day 25): greeting, urgent strip,
    focus, agenda aur background activity ek nazar mein."""

    def __init__(self, data: dict, parent=None):
        super().__init__(parent)
        self._d = data or {}
        rows = (len(self._d.get("focus", []))
                + len(self._d.get("agenda", []))
                + len(self._d.get("activity", [])))
        self.setMinimumHeight(150 + 20 * max(3, rows)
                              + (24 if self._d.get(
                                  "team_decision_pending") else 0))
        self.setMinimumWidth(320)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        d = self._d
        p.setPen(QPen(QColor(34, 211, 238, 90), 1))
        p.setBrush(QBrush(QColor(8, 14, 22, 235)))
        p.drawRoundedRect(QRectF(0.5, 0.5, w - 1, h - 1), 12, 12)
        p.setPen(QColor(255, 255, 255))
        p.setFont(display_font(15))
        p.drawText(QRectF(16, 10, w - 32, 26),
                   Qt.AlignmentFlag.AlignLeft,
                   f"{d.get('greeting', 'Salaam')} — Nova Home")
        p.setPen(QColor(156, 163, 175))
        p.setFont(display_font(10))
        p.drawText(QRectF(16, 38, w - 32, 18),
                   Qt.AlignmentFlag.AlignLeft,
                   str(d.get("date_line", "")))
        y = 62
        urgent = int(d.get("urgent", 0) or 0)
        col = (QColor(248, 113, 113) if urgent
               else QColor(52, 211, 153))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(col))
        p.drawEllipse(QPointF(22, y + 8), 5, 5)
        p.setPen(col)
        p.setFont(display_font(11))
        p.drawText(QRectF(34, y, w - 50, 20),
                   Qt.AlignmentFlag.AlignLeft,
                   (f"Urgent {urgent} — pehle ye dekhein"
                    if urgent else "Urgent kuch nahi — din saaf"))
        y += 26
        if d.get("team_decision_pending"):
            p.setPen(QColor(245, 158, 11))
            p.setFont(display_font(10))
            p.drawText(QRectF(16, y, w - 32, 18),
                       Qt.AlignmentFlag.AlignLeft,
                       "Team faisla pending — 'team dikhao'")
            y += 22

        def section(title, lines):
            nonlocal y
            p.setPen(QColor(34, 211, 238))
            p.setFont(display_font(10))
            p.drawText(QRectF(16, y, w - 32, 18),
                       Qt.AlignmentFlag.AlignLeft, title)
            y += 19
            p.setPen(QColor(229, 231, 235))
            p.setFont(display_font(10))
            if not lines:
                p.setPen(QColor(156, 163, 175))
                p.drawText(QRectF(28, y, w - 44, 18),
                           Qt.AlignmentFlag.AlignLeft, "khaali hai")
                y += 19
            for line in lines:
                p.drawText(QRectF(28, y, w - 44, 18),
                           Qt.AlignmentFlag.AlignLeft,
                           str(line)[:82])
                y += 19
            y += 5

        section("AAJ KA FOCUS",
                [f"{i}. {f.get('title')} — {f.get('why')}"
                 for i, f in enumerate(d.get("focus", []), 1)])
        section("AGENDA",
                [f"{a.get('when')} — {a.get('title')}"
                 for a in d.get("agenda", [])])
        section("BACKGROUND MEIN CHAL RAHA HAI",
                [f"{a.get('label')} — {a.get('detail')}"
                 for a in d.get("activity", [])])
        p.end()
