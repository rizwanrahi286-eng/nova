"""Nova Sky v2 screenshot: real overlay over a desktop backdrop.

Run:
  LD_LIBRARY_PATH=$HOME/workspace/nova-v2/qtlibs \
  QT_QPA_PLATFORM=offscreen \
  ~/workspace/nova-v2/qt-shot-venv/bin/python \
      tests/shoot_nova_sky_v2.py
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, "/home/hatch/workspace/nova-v2/nova-clean")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QLinearGradient, QPainter
from PyQt6.QtWidgets import QApplication, QWidget

from nova.gui.nova_sky import NovaSkyOverlay

OUT = Path("/home/hatch/workspace/nova-v2")


class Desktop(QWidget):
    """A believable desktop behind the Sky layer (screenshot only)."""

    def paintEvent(self, event):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        g = QLinearGradient(0, 0, w, h)
        g.setColorAt(0, QColor("#0B2A4A"))
        g.setColorAt(0.55, QColor("#123E63"))
        g.setColorAt(1, QColor("#0A1E38"))
        p.fillRect(self.rect(), g)
        # Browser window card.
        win = QRectF(w * 0.07, h * 0.16, w * 0.58, h * 0.72)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 90))
        p.drawRoundedRect(win.translated(0, 10), 18, 18)
        p.setBrush(QColor("#F8FAFC"))
        p.drawRoundedRect(win, 18, 18)
        p.setBrush(QColor("#E2E8F0"))
        p.drawRoundedRect(QRectF(win.left(), win.top(),
                                 win.width(), 46), 18, 18)
        p.fillRect(QRectF(win.left(), win.top() + 28,
                          win.width(), 18), QColor("#E2E8F0"))
        for i, c in enumerate(("#F87171", "#FBBF24", "#34D399")):
            p.setBrush(QColor(c))
            p.drawEllipse(QRectF(win.left() + 16 + i * 24,
                                 win.top() + 15, 13, 13))
        p.setBrush(QColor("#FFFFFF"))
        p.drawRoundedRect(QRectF(win.left() + 110, win.top() + 10,
                                 win.width() - 150, 27), 13, 13)
        p.setPen(QColor("#334155"))
        f = QFont("Inter"); f.setPixelSize(14)
        p.setFont(f)
        p.drawText(QRectF(win.left() + 126, win.top() + 10,
                          win.width() - 170, 27),
                   Qt.AlignmentFlag.AlignVCenter, "weblitex.com")
        p.setPen(QColor("#0B1E30"))
        f = QFont("Inter"); f.setPixelSize(38)
        f.setWeight(QFont.Weight(800)); p.setFont(f)
        p.drawText(QRectF(win.left() + 44, win.top() + 96,
                          win.width() - 88, 100),
                   Qt.TextFlag.TextWordWrap,
                   "Websites that\nwin customers.")
        p.setPen(QColor("#64748B"))
        f = QFont("Inter"); f.setPixelSize(17); p.setFont(f)
        p.drawText(QRectF(win.left() + 44, win.top() + 210,
                          win.width() - 120, 60),
                   Qt.TextFlag.TextWordWrap,
                   "Weblitex Agency — business websites, online "
                   "stores and AI tools for Sindh.")
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#0891B2"))
        btn = QRectF(win.left() + 44, win.top() + 292, 210, 48)
        p.drawRoundedRect(btn, 24, 24)
        p.setPen(QColor("#FFFFFF"))
        f = QFont("Inter"); f.setPixelSize(16)
        f.setWeight(QFont.Weight(700)); p.setFont(f)
        p.drawText(btn, Qt.AlignmentFlag.AlignCenter,
                   "Start free audit")
        self._btn = btn
        # Taskbar.
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(6, 14, 26, 235))
        p.drawRect(QRectF(0, h - 52, w, 52))
        for i, c in enumerate(("#22D3EE", "#F59E0B", "#2FBF71",
                               "#818CF8", "#F472B6")):
            p.setBrush(QColor(c))
            p.drawRoundedRect(QRectF(w / 2 - 130 + i * 56,
                                     h - 42, 34, 34), 9, 9)
        p.end()


def shoot(name, w, h, setup):
    desk = Desktop()
    desk.resize(w, h)
    sky = NovaSkyOverlay(desk)
    sky.setGeometry(0, 0, w, h)
    desk.show()
    sky.show()
    app.processEvents()
    desk.repaint()
    setup(sky, desk)
    app.processEvents()
    from PIL import Image
    import io
    def _img(widget):
        buf = widget.grab().toImage()
        data = buf.bits().asstring(buf.sizeInBytes())
        return Image.frombytes("RGBA", (buf.width(), buf.height()),
                               data, "raw", "BGRA")
    base = _img(desk).convert("RGBA")
    over = _img(sky).convert("RGBA")
    base.alpha_composite(over)
    base.convert("RGB").save(str(OUT / name))
    print(name, w, h)
    sky.close_sky()
    desk.close()


app = QApplication([])


def working(sky, desk):
    sky.set_state("working", "Working — audit button par ja rahi hoon")
    sky.add_bubble("user", "Hey Nova, activate Sky — "
                           "weblitex.com kholo")
    sky.add_bubble("nova", "Brave mein weblitex.com khol diya. "
                           "Ab 'Start free audit' par click "
                           "karungi.")
    b = desk._btn
    sky.move_cursor(b.center().x(), b.center().y(),
                    "Yahan click karungi")


def approval(sky, desk):
    sky.add_bubble("user", "Client ko email bhej do")
    sky.show_approval(
        "Send: Perfect Coaching Academy ko free audit email "
        "bhejna hai. Bhejun?")
    sky.move_cursor(desk.width() * 0.36, desk.height() * 0.62,
                    "Send se pehle ijazat")


shoot("nova-sky-v2-working-20261222.png", 1600, 900, working)
shoot("nova-sky-v2-approval-20261222.png", 1600, 900, approval)
shoot("nova-sky-v2-1366-20261222.png", 1366, 768, working)
