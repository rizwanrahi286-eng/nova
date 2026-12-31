"""Nova front v5 — fixes against Muhammad's 2026-12-07 laptop
screenshot (1920x1080, Windows), compared with the approved
front-v4 mockup (front-v4.png, 1920x1000).

  1. Globe: on the laptop the continents were big blotchy blobs
     (South America one solid triangle); the mockup has fine dense
     dots. Dots are now smaller than the cell spacing, lighter,
     denser (1.5° sampling), device-independent (divided by the
     device pixel ratio), and the initial rotation faces the
     Atlantic / Africa-Europe-Asia like the mockup.
  2. Figure: on the laptop it was small and dim, low-left in a wide
     panel; the mockup is big, bright, face right-of-centre. Idle
     opacity ~0.95 (was ~0.80) and a 1.20x cover-crop zoom.
     FRAMING FIX (2026-12-07, same file): the 1.20x zoom made the
     face span ~55% of the panel height with its top at ~13% — the
     head was sliced at the panel top and the face read as half-cut
     at the top-right edge. Zoom was 0.85x, then 1.00x (front v7,
     the mockup's cover): face ~37% of panel height, top ~16%,
     bottom ~62% (the mockup's proportions), and
     face_box() + TestFigureFaceFraming enforce the whole face oval
     inside the widget at every panel size.
  3. Picks: the first card was the "Nova — your AI assistant"
     self-promo fallback; the mockup has 3 real article picks.
     The fallback picks ARE those 3 mockup picks now, live results
     can never be self-promo, and 3 cards always show.
  4. Visual Hub: lines 03 (half) and 04 (gone) were cut at 1080px
     height. Root cause: the old 800px height floor forced the
     window taller than a HiDPI screen, plus a tall hub. All four
     lines must be fully inside the window at 1920x1080 AND
     1920x1000.
  5. Hub header: the REPORT button is gone (mockup has only
     Visual Hub / Gesture); REPORT stays reachable from NOTES.

Run: QT_QPA_PLATFORM=offscreen <venv>/bin/python -m unittest
     tests.test_front_v5 -v
"""

import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PyQt6.QtWidgets import QApplication, QLabel

from nova.gui.widgets import DottedGlobeWidget, EtherealFigure

ROOT = Path(__file__).resolve().parent.parent

_APP = None


def _app():
    global _APP
    if _APP is None:
        _APP = QApplication(sys.argv)
    return _APP


def _make_window():
    from nova.agent import Agent
    from nova.gui.window import MainWindow
    from nova.paths import NovaPaths
    import tempfile
    _app()
    agent = Agent(paths=NovaPaths(Path(tempfile.mkdtemp())))
    agent.keystore.save_key("AIzaTestKey1234567890")
    # Front tests: no auto voice (Step 1.1) in these boots.
    agent.config.set("voice", "auto_start", value=False)
    window = MainWindow(agent=agent, authenticated=True)
    window.show()
    _app().processEvents()
    return window


class TestGlobeFineDots(unittest.TestCase):
    def test_initial_rotation_faces_atlantic(self):
        globe = DottedGlobeWidget(size=230)
        self.assertAlmostEqual(globe.rotation_deg,
                               DottedGlobeWidget.INITIAL_ROTATION_DEG)
        # Africa (lat 5, lon 20) must project near the disc centre,
        # not near the limb: the Atlantic / Africa-Europe-Asia view.
        proj = globe._project(5, 20, globe.width() * 0.44)
        self.assertIsNotNone(proj)
        cx = globe.width() / 2
        self.assertLess(abs(proj[0] - cx), globe.width() * 0.44 * 0.45,
                        "Africa must be near the centre at boot")
        # ... while the Americas sit at the limb / behind it
        # (90° away from the Atlantic centre) and Asia is visible
        # on the right.
        americas = globe._project(10, -70, globe.width() * 0.44)
        self.assertIsNone(americas)
        asia = globe._project(30, 90, globe.width() * 0.44)
        self.assertIsNotNone(asia)
        self.assertGreater(asia[0], cx)

    def test_dots_small_dense_and_light(self):
        _app()
        globe = DottedGlobeWidget(size=230)
        # Max dot radius at the disc centre: well under the 1.5°
        # cell spacing (~2.7px at size 230) — dots can never merge
        # into the solid blobs the laptop screenshot showed.
        self.assertLessEqual(globe.land_dot_radius_px(1.0), 1.6)
        self.assertLess(globe.land_dot_radius_px(1.0),
                        globe.land_dot_radius_px(0.0) * 4)
        # Dense: far more land dots on the front hemisphere than
        # the old 3° sampling (~150-400).
        globe.set_rotation(DottedGlobeWidget.INITIAL_ROTATION_DEG)
        self.assertGreater(globe.land_dot_count(), 800,
                           "globe must be dense with fine dots")
        # Rendered: the continents are DOTS, not a solid fill —
        # most globe pixels stay dark, unlike the laptop's blob.
        from PyQt6.QtWidgets import QVBoxLayout, QWidget
        parent = QWidget()
        parent.setStyleSheet("background: #050508;")
        lay = QVBoxLayout(parent)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(globe)
        parent.resize(230, 230)
        parent.show()
        _app().processEvents()
        self._parent = parent
        img = parent.grab().toImage()
        bright = total = 0
        for x in range(0, 230, 2):
            for y in range(0, 230, 2):
                c = img.pixelColor(x, y)
                total += 1
                if (c.red() + c.green() + c.blue()) // 3 > 100:
                    bright += 1
        # Realistic textured Earth (2026-12-23): continents and
        # oceans render as a real planet — plenty of bright land/
        # cloud pixels, but the dark space around it stays dark.
        self.assertGreater(bright, 600, "earth must be visible")
        self.assertLess(bright, total * 2 // 3,
                        f"globe fills the whole frame: {bright}/{total}")


class TestFigureBrightAndBig(unittest.TestCase):
    def _figure(self, state, level, ticks=8):
        _app()
        fig = EtherealFigure()
        fig.set_state(state)
        fig.set_audio_level(level)
        for _ in range(ticks):
            fig._tick()
        return fig

    def test_idle_opacity_is_bright(self):
        fig = self._figure("idle", 0.0)
        self.assertGreaterEqual(fig._opacity, 0.94,
                                "idle figure must be bright (~0.95)")

    def test_cover_zoom_fills_wide_panel(self):
        _app()
        fig = EtherealFigure(size=340)
        fig.resize(880, 400)  # the laptop's wide figure panel
        _app().processEvents()
        rect = fig._dest_rect()
        # The bust still fills most of the panel width (no small
        # figure lost in dark space), but the framing contract is
        # the FACE BOX, not the zoom: the whole face oval must sit
        # inside the widget with a clear margin above it.
        self.assertGreater(rect.width(), fig.width() * 0.8)
        x0, y0, x1, y1 = fig.face_box()
        self.assertGreaterEqual(y0, fig.height() * 0.10)
        self.assertLessEqual(y1, fig.height() * 0.75)
        self.assertGreaterEqual(x0, fig.width() * 0.40)
        self.assertLessEqual(x1, fig.width() * 0.85)
        # Face centre stays right-of-centre at the mockup anchor.
        fx, _fy = fig.face_point()
        self.assertGreater(fx, fig.width() * 0.5)
        self.assertLess(fx, fig.width() * 0.75)


class TestFigureFaceFraming(unittest.TestCase):
    """The whole face oval must be fully inside the figure widget,
    with a clear margin above it, at every panel size the responsive
    layout can produce — 1920x1080 (his laptop), 1366x768 (small
    laptop), 2560x1440 (big PC), and the short 880x400 panel."""

    # (panel width, panel height) pairs seen in the real layout.
    PANEL_SIZES = [(1010, 552), (645, 272), (1600, 904), (880, 400),
                   (810, 440), (680, 360)]

    def test_face_box_fully_inside_at_every_size(self):
        _app()
        for w, h in self.PANEL_SIZES:
            with self.subTest(panel=f"{w}x{h}"):
                fig = EtherealFigure(size=340)
                fig.setMinimumSize(1, 1)  # allow the exact short sizes
                fig.resize(w, h)
                _app().processEvents()
                x0, y0, x1, y1 = fig.face_box()
                self.assertGreaterEqual(
                    y0, h * 0.10,
                    f"face top cut at {w}x{h}: y0={y0:.0f} ({y0/h:.2f})")
                self.assertLessEqual(
                    y1, h * 0.75,
                    f"face bottom cut at {w}x{h}: y1={y1:.0f} ({y1/h:.2f})")
                self.assertGreaterEqual(
                    x0, w * 0.40,
                    f"face too far left at {w}x{h}")
                self.assertLessEqual(
                    x1, w * 0.85,
                    f"face right cut at {w}x{h}: x1={x1:.0f} ({x1/w:.2f})")
                fx, fy = fig.face_point()
                self.assertGreater(fx, w * 0.5)
                self.assertLess(fx, w * 0.75)
                self.assertGreater(fy, h * 0.25)
                self.assertLess(fy, h * 0.55)


class TestRealFallbackPicks(unittest.TestCase):
    def test_fallback_picks_are_the_mockup_articles(self):
        from nova.gui.window import FALLBACK_PICKS
        titles = [p["title"] for p in FALLBACK_PICKS]
        self.assertEqual(titles, ["Pakistan IT exports",
                                  "AI software margins",
                                  "Godzilla Minus Zero"])
        for pick in FALLBACK_PICKS:
            self.assertTrue(len(pick["summary"]) > 40)
            self.assertNotIn("Nova", pick["title"])

    def test_self_promo_never_a_pick(self):
        from nova.gui.window import MainWindow
        self.assertFalse(MainWindow._usable_pick(
            "Nova — your AI assistant",
            "Ask Nova to research, build, organise or remind."))
        window = _make_window()
        try:
            # One live pick + nothing else -> padded to 3 with the
            # real fallback picks, never blank, never self-promo.
            window._show_picks([{"title": "Live story",
                                 "summary": "A real live story."}])
            _app().processEvents()
            self.assertEqual(len(window.pick_cards), 3)
            texts = [w.text() for c in window.pick_cards
                     for w in c.findChildren(QLabel)]
            self.assertIn("Live story", texts)
            self.assertFalse(any("your AI assistant" in t
                                 for t in texts))
            # Empty fetch -> the three mockup picks.
            window._show_picks([])
            _app().processEvents()
            self.assertEqual(len(window.pick_cards), 3)
            texts = [w.text() for c in window.pick_cards
                     for w in c.findChildren(QLabel)]
            self.assertIn("Pakistan IT exports", texts)
            self.assertIn("Godzilla Minus Zero", texts)
        finally:
            window.close()

    def test_three_cards_at_boot(self):
        window = _make_window()
        try:
            # The fallback picks render immediately — the cards are
            # there before the live Bing fetch can possibly return.
            self.assertEqual(len(window.pick_cards), 3)
        finally:
            window.close()


class TestHubUnclippedBothSizes(unittest.TestCase):
    def test_four_lines_inside_window_1080_and_1000(self):
        window = _make_window()
        try:
            for w_px, h_px in ((1920, 1080), (1920, 1000)):
                window.resize(w_px, h_px)
                _app().processEvents()
                import time as _time
                _time.sleep(0.2)
                _app().processEvents()
                self.assertEqual(len(window.hub_suggestions), 4)
                for i, btn in enumerate(window.hub_suggestions):
                    self.assertTrue(btn.isVisible(),
                                    f"hub line {i + 1} hidden "
                                    f"at {w_px}x{h_px}")
                    br = btn.mapTo(window, btn.rect().bottomRight())
                    self.assertLessEqual(
                        br.y(), window.height() - 2,
                        f"hub line {i + 1} clipped at {w_px}x{h_px}")
                    self.assertGreaterEqual(btn.height(),
                                            btn.fontMetrics().height())
                # The whole hub panel sits inside the window too.
                hub_br = window.hub.mapTo(window,
                                          window.hub.rect().bottomRight())
                self.assertLessEqual(hub_br.y(), window.height() - 2,
                                     f"hub panel clipped at {w_px}x{h_px}")
                # ... and no centre scrollbar is showing at these
                # sizes: the content genuinely fits.
                self.assertFalse(
                    window._centre_scroll.verticalScrollBar().isVisible(),
                    f"centre scroll bar showing at {w_px}x{h_px}")
        finally:
            window.close()

    def test_window_never_taller_than_screen(self):
        window = _make_window()
        try:
            from PyQt6.QtWidgets import QApplication as _QApp
            avail = _QApp.primaryScreen().availableGeometry()
            self.assertLessEqual(window.height(), avail.height())
        finally:
            window.close()

    def test_no_report_button_in_hub_header(self):
        window = _make_window()
        try:
            hub_btns = [b.text() for b in
                        window.hub.findChildren(type(window.ptt))]
            self.assertNotIn("REPORT", hub_btns)
            self.assertTrue(any("Visual Hub" in b for b in hub_btns))
            self.assertTrue(any("Gesture" in b for b in hub_btns))
        finally:
            window.close()


class TestCentreColumnDark(unittest.TestCase):
    def test_no_white_band_behind_centre_column(self):
        # v5 regression: the centre QScrollArea's viewport painted
        # its default LIGHT colour, showing as a white band behind
        # the rail/figure/Terminate row and through the panels'
        # chamfered corners. The connector strip is transparent, so
        # its centre pixel is the viewport colour: it must be dark.
        window = _make_window()
        try:
            window.resize(1920, 1080)
            _app().processEvents()
            import time as _time
            _time.sleep(0.2)
            _app().processEvents()
            img = window.grab().toImage()
            strip = window.connector
            cx = strip.mapTo(window, strip.rect().center()).x()
            cy = strip.mapTo(window, strip.rect().center()).y()
            c = img.pixelColor(cx, cy)
            mean = (c.red() + c.green() + c.blue()) // 3
            self.assertLess(mean, 40,
                            f"centre column background is light ({mean})")
        finally:
            window.close()


if __name__ == "__main__":
    unittest.main()
