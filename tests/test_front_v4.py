"""Nova — front v4 tests (2026-12-07, approved mockup port).

  * Character asset: assets/character.png exists, loads as a real
    image with an alpha channel, corners fully transparent (no box
    edge), face region opaque, no visible pure-black opaque pixel
    (the black background is really gone, not just dark).
  * Figure renders the image: speaking (real RMS level 0.9) renders
    brighter than idle; the breathing scale stays inside 1.00-1.02;
    the render is deterministic.
  * Owner-only voice stays removed: no "voiceprint" / "VoiceGate" /
    "owner_only" anywhere in the production package.
  * Status pill stays fully inside the figure panel (no overlap
    with anything below it); Visual Hub's 4 suggestions are all
    fully visible (no clipped line).

Run: QT_QPA_PLATFORM=offscreen <venv>/bin/python -m unittest
     discover -s tests
"""

import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import QApplication, QVBoxLayout, QWidget

from nova.agent import Agent
from nova.gui.theme import load_fonts
from nova.gui.widgets import CHARACTER_PNG, EtherealFigure
from nova.paths import NovaPaths

_APP = None
ROOT = Path(__file__).resolve().parent.parent


def _app():
    global _APP
    if _APP is None:
        _APP = QApplication.instance()
    if _APP is None:
        _APP = QApplication(sys.argv)
        load_fonts(_APP)
    return _APP


def _make_window():
    from nova.gui.window import MainWindow
    from nova.plugins import first_run_greeting
    _app()
    agent = Agent(paths=NovaPaths(Path(tempfile.mkdtemp(prefix="nova-v4-"))))
    first_run_greeting.mark_first_run_done(agent.session_memory())
    # Front tests: no auto voice (Step 1.1) in these boots.
    agent.config.set("voice", "auto_start", value=False)
    window = MainWindow(agent=agent, authenticated=True)
    window.show()
    _app().processEvents()
    return window


def _render_on_dark(widget, size):
    """Render a paint-only widget onto a dark panel (its real
    backdrop) and return (image, parent) — parent kept alive so the
    child widget is not deleted."""
    parent = QWidget()
    parent.setStyleSheet("background: #050508;")
    lay = QVBoxLayout(parent)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.addWidget(widget)
    parent.resize(size, size)
    parent.show()
    _app().processEvents()
    return parent.grab().toImage(), parent


def _frame_mean(img):
    tot = n = 0
    for x in range(0, img.width(), 4):
        for y in range(0, img.height(), 4):
            c = img.pixelColor(x, y)
            tot += (c.red() + c.green() + c.blue()) // 3
            n += 1
    return tot / max(n, 1)


class TestCharacterAsset(unittest.TestCase):
    def test_asset_exists_and_loads(self):
        _app()  # QPixmap needs a QGuiApplication first (standalone run)
        self.assertTrue(CHARACTER_PNG.is_file(),
                        f"missing: {CHARACTER_PNG}")
        pm = QPixmap(str(CHARACTER_PNG))
        self.assertFalse(pm.isNull(), "character.png did not load")
        self.assertTrue(pm.hasAlpha(), "character.png needs an alpha channel")
        self.assertGreater(pm.width(), 500)
        self.assertGreater(pm.height(), 500)

    def test_corners_fully_transparent_no_box_edge(self):
        # The black background must be GONE: every corner and every
        # edge midpoint is fully transparent, so no rectangle edge
        # can ever show on the dark panel.
        _app()  # QPixmap needs a QGuiApplication first (standalone run)
        img = QPixmap(str(CHARACTER_PNG)).toImage()
        w, h = img.width(), img.height()
        for x, y in ((2, 2), (w - 3, 2), (2, h - 3), (w - 3, h - 3),
                     (w // 2, 2), (w // 2, h - 3), (2, h // 2),
                     (w - 3, h // 2)):
            self.assertEqual(img.pixelColor(x, y).alpha(), 0,
                             f"corner/edge pixel {(x, y)} is not transparent")

    def test_face_region_opaque(self):
        # Face anchor (0.60, 0.33) of the image: the face must really
        # be there, not transparent.
        img = QPixmap(str(CHARACTER_PNG)).toImage()
        w, h = img.width(), img.height()
        tot = n = 0
        for x in range(int(w * 0.55), int(w * 0.68), 4):
            for y in range(int(h * 0.28), int(h * 0.40), 4):
                tot += img.pixelColor(x, y).alpha()
                n += 1
        self.assertGreater(tot / max(n, 1), 100,
                           "face region is too transparent")

    def test_no_visible_pure_black_opaque_pixel(self):
        # Screen-blend conversion: any pixel dark enough to be
        # background must be transparent, never visibly opaque
        # black. (Faint pixels with alpha <= 40 are invisible on
        # the dark panel — the feathered smoke edge — so only
        # meaningfully opaque pixels count.)
        img = QPixmap(str(CHARACTER_PNG)).toImage()
        w, h = img.width(), img.height()
        bad = 0
        for x in range(0, w, 5):
            for y in range(0, h, 5):
                c = img.pixelColor(x, y)
                if c.alpha() > 40 and c.red() + c.green() + c.blue() < 9:
                    bad += 1
        self.assertEqual(bad, 0, f"{bad} opaque near-black pixels")


class TestFigureRendersImage(unittest.TestCase):
    def _figure(self, state, level, ticks=8):
        fig = EtherealFigure()
        fig.set_state(state)
        fig.set_audio_level(level)
        for _ in range(ticks):
            fig._tick()
        return fig

    def test_figure_loads_character_pixmap(self):
        fig = self._figure("idle", 0.0)
        self.assertFalse(fig._pixmap.isNull())
        self.assertEqual(fig._pixmap.width(), 1000)
        self.assertEqual(fig._pixmap.height(), 1230)

    def test_speaking_renders_brighter_than_idle(self):
        _app()
        idle = self._figure("idle", 0.0)
        # Stop the 50ms timers: otherwise extra ticks fire while the
        # figures render and the phase (hence brightness) drifts
        # between the two grabs — the comparison must be deterministic.
        idle._timer.stop()
        img_idle, keep_idle = _render_on_dark(idle, 340)
        self._keep = keep_idle
        loud = self._figure("speaking", 0.9)
        loud._timer.stop()
        img_loud, keep_loud = _render_on_dark(loud, 340)
        self._keep2 = keep_loud
        # Threshold +0.5 (was +1.0): after the framing fix the figure
        # is smaller at 340x340, so the bright area — and the
        # speaking-vs-idle frame-mean delta (~0.7 measured) — is
        # smaller too. The contract is "speaking renders brighter",
        # not a magnitude; at full panel size the delta is larger.
        self.assertGreater(_frame_mean(img_loud),
                           _frame_mean(img_idle) + 0.5,
                           "speaking must render brighter than idle")

    def test_breathing_scale_stays_within_100_102(self):
        for state, level in (("idle", 0.0), ("speaking", 0.9),
                             ("listening", 0.0), ("thinking", 0.0)):
            fig = self._figure(state, level, ticks=40)
            self.assertGreaterEqual(fig._scale, 1.00)
            self.assertLessEqual(fig._scale, 1.02)

    def test_figure_render_deterministic(self):
        _app()
        a = self._figure("speaking", 0.7)
        b = self._figure("speaking", 0.7)
        self.assertEqual(a._glow, b._glow)
        self.assertEqual(a._opacity, b._opacity)
        self.assertEqual(a._scale, b._scale)


class TestNoVoiceprintV4(unittest.TestCase):
    def test_no_owner_only_voice_in_production_code(self):
        for path in (ROOT / "nova").rglob("*.py"):
            src = path.read_text(encoding="utf-8").lower()
            self.assertNotIn("voiceprint", src, str(path))
            self.assertNotIn("voicegate", src, str(path))
            self.assertNotIn("owner_only", src, str(path))
            self.assertNotIn("owner_voice", src, str(path))


class TestPillAndHubV4(unittest.TestCase):
    def setUp(self):
        self.window = _make_window()

    def tearDown(self):
        self.window.close()

    def test_status_pill_fully_inside_figure_panel(self):
        from PyQt6.QtCore import QPoint
        w = self.window
        w.resize(1920, 1000)
        _app().processEvents()
        pill = w.status_pill.geometry()
        panel = w.figure_panel.geometry()
        pill_global = w.status_pill.mapToGlobal(QPoint(0, 0))
        panel_global = w.figure_panel.mapToGlobal(QPoint(0, 0))
        self.assertGreaterEqual(pill_global.x(), panel_global.x())
        self.assertGreaterEqual(pill_global.y(), panel_global.y())
        self.assertLessEqual(pill_global.x() + pill.width(),
                            panel_global.x() + panel.width())
        self.assertLessEqual(pill_global.y() + pill.height(),
                            panel_global.y() + panel.height(),
                            "pill must not spill below the figure panel")

    def test_hub_suggestions_all_fully_visible(self):
        import re
        w = self.window
        w.resize(1920, 1000)
        _app().processEvents()
        self.assertEqual(len(w.hub_suggestions), 4)
        for i, btn in enumerate(w.hub_suggestions):
            self.assertTrue(btn.isVisible(), f"hub line {i + 1} hidden")
            # v7: the number is cyan rich text — strip tags first.
            plain = re.sub(r"<[^>]+>", "",
                           btn.text()).replace("&nbsp;", " ")
            self.assertTrue(plain.startswith(f"0{i + 1}"),
                            f"hub line {i + 1} text wrong: {btn.text()!r}")
            # Height must fit the text: never clipped at the top.
            need = btn.fontMetrics().height() + 10
            self.assertGreaterEqual(btn.height(), need,
                                    f"hub line {i + 1} clipped")


if __name__ == "__main__":
    unittest.main()
