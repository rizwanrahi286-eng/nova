"""Nova — professional line icons, drawn in code (2026-12-23).

Muhammad's order: professional icons everywhere — no emoji, no
dingbat glyphs (✋ ⚙ ☎ 📎 🎙) that render differently (or as tofu
boxes) on every Windows font stack. Every icon here is an original
1.8px-stroke line drawing painted with QPainter at 3x supersample,
so it is crisp at any DPI and identical on every machine. The
shapes follow the familiar Lucide/Feather line-icon language
(24px grid, round caps/joins) without copying any icon font or
asset file into the repo.

Usage:
    btn.setIcon(icon("settings", "#9CA3AF", 18))
    draw_icon(painter, "memory", rect, "#22D3EE")   # custom paint
"""

from __future__ import annotations

import math

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import (QBrush, QColor, QIcon, QPainter, QPainterPath,
                         QPen, QPixmap)

# Icon names Nova uses. Keep this list honest: every name must have
# a painter below (tests assert that).
ICON_NAMES = (
    "feedback", "support", "explore", "floating", "awareness",
    "refresh", "globe", "settings", "visual", "gesture", "call",
    "plus", "history", "mic", "attach", "send", "arrow-up-right",
    "memory", "skills", "character", "chevron-down", "minus",
    "square", "close", "profile", "voice", "language", "privacy",
    "notifications", "engine", "email", "startup", "appearance",
    "check", "search", "edit", "camera", "wave", "arrow-left", "play", "alert",
)


def _pen(color: str, width: float) -> QPen:
    pen = QPen(QColor(color), width)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    return pen


def draw_icon(p: QPainter, name: str, rect: QRectF,
              color: str = "#9CA3AF", width: float = 1.8) -> None:
    """Paint one line icon inside `rect` (24-unit grid, scaled)."""
    s = min(rect.width(), rect.height()) / 24.0
    ox = rect.x() + (rect.width() - 24 * s) / 2
    oy = rect.y() + (rect.height() - 24 * s) / 2

    def pt(x: float, y: float) -> QPointF:
        return QPointF(ox + x * s, oy + y * s)

    def line(x1, y1, x2, y2):
        p.drawLine(pt(x1, y1), pt(x2, y2))

    def poly(points, close=False):
        path = QPainterPath(pt(*points[0]))
        for xy in points[1:]:
            path.lineTo(pt(*xy))
        if close:
            path.closeSubpath()
        p.drawPath(path)

    def circle(cx, cy, r, fill=False):
        p.setBrush(QBrush(QColor(color)) if fill
                   else Qt.BrushStyle.NoBrush)
        p.drawEllipse(QRectF(pt(cx - r, cy - r), pt(cx + r, cy + r)))
        p.setBrush(Qt.BrushStyle.NoBrush)

    def rrect(x, y, w, h, r):
        p.drawRoundedRect(QRectF(pt(x, y), pt(x + w, y + h)),
                          r * s, r * s)

    def arc(cx, cy, r, start_deg, span_deg):
        p.drawArc(QRectF(pt(cx - r, cy - r), pt(cx + r, cy + r)),
                  int(start_deg * 16), int(span_deg * 16))

    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(_pen(color, max(1.0, width * s)))
    p.setBrush(Qt.BrushStyle.NoBrush)

    if name == "feedback":            # message square + lines
        poly([(4, 4), (20, 4), (20, 16), (12, 16), (7, 20), (7, 16),
              (4, 16)], close=True)
        line(8, 8.5, 16, 8.5)
        line(8, 12, 13, 12)
    elif name == "support":           # life ring
        circle(12, 12, 8.5)
        circle(12, 12, 3.6)
        for a in (45, 135, 225, 315):
            rad = math.radians(a)
            line(12 + 3.6 * math.cos(rad), 12 + 3.6 * math.sin(rad),
                 12 + 8.5 * math.cos(rad), 12 + 8.5 * math.sin(rad))
    elif name == "explore":           # compass
        circle(12, 12, 8.5)
        poly([(15.5, 8.5), (13.2, 13.2), (8.5, 15.5), (10.8, 10.8)],
             close=True)
        circle(12, 12, 0.9, fill=True)
    elif name == "floating":          # layers
        poly([(12, 3.5), (20.5, 8), (12, 12.5), (3.5, 8)], close=True)
        poly([(4.5, 12.5), (12, 16.5), (19.5, 12.5)])
        poly([(4.5, 16.5), (12, 20.5), (19.5, 16.5)])
    elif name == "awareness":         # zap
        poly([(13, 2.5), (5, 13.5), (11, 13.5), (9.5, 21.5),
              (19, 10), (12.8, 10)], close=True)
    elif name == "refresh":           # rotate-cw
        arc(12, 12, 7.5, -60, 300)
        poly([(18.8, 3.8), (19.6, 8.6), (14.9, 7.6)])
    elif name == "globe":
        circle(12, 12, 8.5)
        line(3.5, 12, 20.5, 12)
        path = QPainterPath(pt(12, 3.5))
        path.cubicTo(pt(7, 7), pt(7, 17), pt(12, 20.5))
        path.cubicTo(pt(17, 17), pt(17, 7), pt(12, 3.5))
        p.drawPath(path)
    elif name == "settings":          # gear: toothed outline + hub
        teeth = []
        for i in range(8):
            a = math.radians(i * 45)
            for da, r in ((-0.30, 6.2), (-0.16, 8.8), (0.16, 8.8),
                          (0.30, 6.2)):
                teeth.append((12 + r * math.cos(a + da),
                              12 + r * math.sin(a + da)))
        poly(teeth, close=True)
        circle(12, 12, 3.1)
    elif name == "visual":            # layout dashboard
        rrect(3.5, 3.5, 17, 17, 2.5)
        line(3.5, 9.5, 20.5, 9.5)
        line(10, 9.5, 10, 20.5)
    elif name == "gesture":           # raised hand (palm + fingers)
        # Four fingers as rounded verticals, thumb, palm base.
        for x, top in ((8.2, 6.5), (11, 4.5), (13.8, 5.2), (16.4, 7.5)):
            line(x, top + 1.2, x, 13)
            arc(x, top + 1.2, 1.2, 0, 180)
        path = QPainterPath(pt(8.2, 12))
        path.cubicTo(pt(5.5, 10.5), pt(4.2, 12.5), pt(5.4, 15))
        path.lineTo(pt(7.6, 18.6))
        path.cubicTo(pt(8.4, 20.2), pt(10, 20.8), pt(12, 20.8))
        path.cubicTo(pt(15.5, 20.8), pt(17.6, 18.8), pt(17.6, 15.5))
        path.lineTo(pt(17.6, 12.5))
        p.drawPath(path)
    elif name == "call":              # phone handset
        path = QPainterPath(pt(6.5, 3.5))
        path.lineTo(pt(9.5, 3.5))
        path.lineTo(pt(11, 8.5))
        path.lineTo(pt(8.8, 10.2))
        path.cubicTo(pt(10, 13), pt(11.5, 14.5), pt(14.3, 15.7))
        path.lineTo(pt(15.8, 13.5))
        path.lineTo(pt(20.5, 15.2))
        path.lineTo(pt(20.5, 18.2))
        path.cubicTo(pt(20.5, 19.6), pt(19.3, 20.6), pt(17.9, 20.4))
        path.cubicTo(pt(10.5, 19.4), pt(5.1, 14), pt(4.1, 6.6))
        path.cubicTo(pt(3.9, 5.1), pt(5, 3.9), pt(6.5, 3.5))
        path.closeSubpath()
        p.drawPath(path)
    elif name == "plus":
        line(12, 5, 12, 19)
        line(5, 12, 19, 12)
    elif name == "history":           # clock + counter arrow
        arc(12, 12, 7.8, 40, 300)
        poly([(4.2, 5.5), (4.6, 10.2), (9.2, 9.2)])
        poly([(12, 8), (12, 12.5), (15.2, 14.2)])
    elif name == "mic":
        rrect(9, 3, 6, 11, 3)
        arc(12, 11, 6, 180, 180)
        line(12, 17, 12, 20.5)
        line(8.5, 20.5, 15.5, 20.5)
    elif name == "attach":            # paperclip
        path = QPainterPath(pt(16.5, 7))
        path.lineTo(pt(9.8, 13.7))
        path.cubicTo(pt(7.8, 15.7), pt(10.6, 18.5), pt(12.6, 16.5))
        path.lineTo(pt(18.8, 10.3))
        path.cubicTo(pt(21.4, 7.7), pt(17.6, 3.9), pt(15, 6.5))
        path.lineTo(pt(8.6, 12.9))
        p.drawPath(path)
    elif name == "send":              # arrow up in tray-less form
        line(12, 19, 12, 5.5)
        poly([(6, 11), (12, 5), (18, 11)])
    elif name == "arrow-up-right":
        line(6.5, 17.5, 17.5, 6.5)
        poly([(9, 6), (18, 6), (18, 15)])
    elif name == "memory":            # cpu / memory chip
        rrect(7, 7, 10, 10, 2)
        rrect(10.2, 10.2, 3.6, 3.6, 0.8)
        for t in (9.5, 12, 14.5):
            line(t, 3.5, t, 7)
            line(t, 17, t, 20.5)
            line(3.5, t, 7, t)
            line(17, t, 20.5, t)
    elif name == "skills":            # sparkles
        poly([(11, 4), (12.8, 9.2), (18, 11), (12.8, 12.8),
              (11, 18), (9.2, 12.8), (4, 11), (9.2, 9.2)], close=True)
        poly([(18.5, 15.5), (19.3, 17.7), (21.5, 18.5),
              (19.3, 19.3), (18.5, 21.5), (17.7, 19.3),
              (15.5, 18.5), (17.7, 17.7)], close=True)
    elif name == "character":         # user in circle
        circle(12, 12, 8.5)
        circle(12, 9.8, 2.7)
        path = QPainterPath(pt(6.8, 17.8))
        path.cubicTo(pt(7.6, 14.6), pt(16.4, 14.6), pt(17.2, 17.8))
        p.drawPath(path)
    elif name == "profile":
        circle(12, 8.2, 3.8)
        path = QPainterPath(pt(4.5, 20.5))
        path.cubicTo(pt(5.5, 15.5), pt(18.5, 15.5), pt(19.5, 20.5))
        p.drawPath(path)
    elif name == "chevron-down":
        poly([(6, 9.5), (12, 15.5), (18, 9.5)])
    elif name == "minus":
        line(6, 12, 18, 12)
    elif name == "square":
        rrect(6, 6, 12, 12, 1.5)
    elif name == "close":
        line(6.5, 6.5, 17.5, 17.5)
        line(17.5, 6.5, 6.5, 17.5)
    elif name == "voice":             # audio waveform
        for x, h in ((4.5, 5), (8, 10), (11.5, 15), (15, 9),
                     (18.5, 13)):
            line(x, 12 - h / 2, x, 12 + h / 2)
    elif name == "language":          # speech bubbles
        rrect(3.5, 4.5, 12.5, 9.5, 2.5)
        poly([(7, 14), (7, 17.5), (10.5, 14)])
        line(6.8, 8, 12.8, 8)
        line(6.8, 11, 10.8, 11)
        path = QPainterPath(pt(16, 14.5))
        path.lineTo(pt(20.5, 14.5))
        path.cubicTo(pt(20.5, 18), pt(18.5, 19.5), pt(15.5, 19.5))
        path.lineTo(pt(13, 19.5))
        p.drawPath(path)
    elif name == "privacy":           # shield + check
        path = QPainterPath(pt(12, 3.2))
        path.lineTo(pt(19, 5.6))
        path.cubicTo(pt(19, 12), pt(16.4, 17.4), pt(12, 20.8))
        path.cubicTo(pt(7.6, 17.4), pt(5, 12), pt(5, 5.6))
        path.closeSubpath()
        p.drawPath(path)
        poly([(9, 11.8), (11.2, 14), (15.2, 9.6)])
    elif name == "notifications":     # bell
        path = QPainterPath(pt(6, 16.5))
        path.cubicTo(pt(7.6, 15), pt(8, 13), pt(8, 10.5))
        path.cubicTo(pt(8, 6.8), pt(9.8, 4.6), pt(12, 4.6))
        path.cubicTo(pt(14.2, 4.6), pt(16, 6.8), pt(16, 10.5))
        path.cubicTo(pt(16, 13), pt(16.4, 15), pt(18, 16.5))
        path.closeSubpath()
        p.drawPath(path)
        arc(12, 16.8, 2.4, 180, 180)
    elif name == "engine":            # key
        circle(8.5, 15.5, 4.8)
        line(12, 12, 20, 4)
        line(16.5, 7.5, 19.5, 10.5)
        line(13.8, 10.2, 16.2, 12.6)
    elif name == "email":             # mail
        rrect(3.5, 5.5, 17, 13, 2.2)
        poly([(4.5, 7.5), (12, 13), (19.5, 7.5)])
    elif name == "startup":           # power
        arc(12, 13, 7.6, -55, 290)
        line(12, 3.2, 12, 11)
    elif name == "appearance":        # palette / contrast
        circle(12, 12, 8.5)
        p.setBrush(QBrush(QColor(color)))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawPie(QRectF(pt(3.5, 3.5), pt(20.5, 20.5)),
                  90 * 16, -180 * 16)
        p.setBrush(Qt.BrushStyle.NoBrush)
    elif name == "check":
        poly([(5, 12.5), (10, 17.5), (19, 6.5)])
    elif name == "search":
        circle(10.8, 10.8, 6.4)
        line(15.6, 15.6, 20.5, 20.5)
    elif name == "edit":              # pencil
        poly([(5, 19), (6.2, 14.8), (16.4, 4.6), (19.4, 7.6),
              (9.2, 17.8)], close=True)
        line(14.6, 6.4, 17.6, 9.4)
    elif name == "camera":
        rrect(3.5, 7.5, 17, 12.5, 2.2)
        poly([(8.5, 7.5), (10, 4.8), (14, 4.8), (15.5, 7.5)])
        circle(12, 13.6, 3.6)
    elif name == "arrow-left":
        line(19, 12, 5.5, 12)
        poly([(11, 6), (5, 12), (11, 18)])
    elif name == "play":
        poly([(7, 4.5), (19, 12), (7, 19.5)], close=True)
    elif name == "alert":
        poly([(12, 4), (21, 19.5), (3, 19.5)], close=True)
        line(12, 10, 12, 14.5)
        circle(12, 17.2, 0.9, fill=True)
    elif name == "wave":
        for x, h in ((4, 4), (7.5, 9), (11, 14), (14.5, 18),
                     (18, 8)):
            line(x, 12 - h / 2, x, 12 + h / 2)
    else:
        # Unknown name: honest empty box, never a fake glyph.
        rrect(5, 5, 14, 14, 2)
    p.restore()


def icon(name: str, color: str = "#9CA3AF", size: int = 18) -> QIcon:
    """QIcon for a button, rendered at 3x for HiDPI crispness."""
    scale = 3
    pix = QPixmap(size * scale, size * scale)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    draw_icon(p, name, QRectF(0, 0, size * scale, size * scale),
              color, width=1.8)
    p.end()
    ico = QIcon(pix)
    return ico
