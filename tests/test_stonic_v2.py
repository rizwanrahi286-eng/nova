"""Nova — Stonic front v2 tests (2026-12-06, pixel-level rebuild).

Covers the v2 front fixes against the Stonic screenshot:
  * Globe: REAL continents from the land bitmap (Africa / Europe /
    Asia / Australia are land, Pacific / Atlantic are ocean) and a
    dense front-hemisphere dot count — never the old random mask.
  * Figure: v4 approved generated character image (assets/
    character.png) — smoky bust, face right-of-centre half-hidden
    in smoke, ribbons left, black background transparent, no box
    edge; glow + shimmer follow the REAL audio level, pose never
    changes (no bobbing; breathing scale is 1.00-1.02 via the dest
    rect, never a painter transform), figure fully inside its
    widget.
  * Pick cards: no clipping (card height == sizeHint), graceful
    FALLBACK picks — an error string is never shown in a card.
  * Top bar: no Call button; call entry lives in VOICE / NOTES.
  * Slim voice controls: small Terminate + small PTT pill, no big bar.
  * Visual Hub: 3 stacked layers, 4 real 3D bars.
  * Right panel: intro text has no box/border; mic row is small and
    sits above the input; input is at the very bottom.
  * Panels: chamfered corners (ChamferPanel), thin borders.
  * Left panel: heading is one line; date + weather share one plain
    line; "Tap one to talk about it".
  * Fonts: body grey is #9CA3AF.
  * Auth/API: one Stonic style everywhere — dark card, dark fields,
    pill buttons, no gradient glow / shimmer / orbs / plane.
  * Responsive: 900px window shrinks the panels, hides the
    connector strip, never squeezes a field.
  * Owner-only voice stays gone: no "voiceprint" anywhere in the GUI.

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

from PyQt6.QtGui import QColor, QPixmap
from PyQt6.QtWidgets import QApplication, QLabel, QPushButton, QWidget

from nova.agent import Agent
from nova.gui.theme import GREY_TEXT, load_fonts
from nova.gui.widgets import (ChamferPanel, DottedGlobeWidget,
                              EtherealFigure, IsometricHubWidget)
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
    agent = Agent(paths=NovaPaths(Path(tempfile.mkdtemp(prefix="nova-v2-"))))
    first_run_greeting.mark_first_run_done(agent.session_memory())
    # Front tests: no auto voice (Step 1.1) in these boots.
    agent.config.set("voice", "auto_start", value=False)
    window = MainWindow(agent=agent, authenticated=True)
    window.show()
    _app().processEvents()
    return window


class TestLandmaskGlobe(unittest.TestCase):
    def test_continents_are_land_oceans_are_not(self):
        from nova.gui.landmask import is_land, land_cells
        self.assertGreater(len(land_cells()), 1000)
        for lat, lon in ((0, 20), (51, 0), (48, 10), (35, 105),
                         (20, 78), (35, 139), (-25, 133), (40, -100),
                         (-15, -52)):
            self.assertTrue(is_land(lat, lon), f"{lat},{lon} must be land")
        for lat, lon in ((0, -150), (0, -30), (30, -40), (-30, -120),
                         (-50, 90)):
            self.assertFalse(is_land(lat, lon),
                             f"{lat},{lon} must be ocean")

    def test_globe_is_dense_not_empty(self):
        _app()
        globe = DottedGlobeWidget(size=230)
        # Africa/Europe facing the viewer.
        globe.set_rotation(-100)
        self.assertGreater(globe.land_dot_count(), 150,
                           "globe must be dense with continent dots")
        # Slow rotation: ~8°/s, not the old 15°/s.
        before = globe.rotation_deg
        globe._advance()
        self.assertAlmostEqual((globe.rotation_deg - before) % 360, 0.8)


class TestFacelessFigure(unittest.TestCase):
    def _figure(self, state, level, ticks=8):
        fig = EtherealFigure()
        fig.set_state(state)
        fig.set_audio_level(level)
        for _ in range(ticks):
            fig._tick()
        return fig

    def test_no_facial_features_in_source(self):
        # v4: the figure is the APPROVED generated character image —
        # no facial feature is ever drawn in code. Only the one
        # approved asset may be loaded by the figure class.
        src = (ROOT / "nova" / "gui" / "widgets.py").read_text(
            encoding="utf-8")
        fig = src[src.index("class EtherealFigure"):]
        fig = fig[:fig.index("# ── IsometricHubWidget")]
        # Code only: comment lines state what is NOT drawn, so strip
        # them before checking for feature code.
        code = "\n".join(ln for ln in fig.splitlines()
                         if not ln.strip().startswith("#"))
        for banned in ("eye", "nose", "mouth", "brow", "profile"):
            self.assertNotIn(banned, code.lower(),
                             f"figure must not draw features, found {banned!r}")
        self.assertIn("CHARACTER_PNG", fig)
        self.assertIn('"character.png"', src)
        self.assertEqual(fig.count("QPixmap("), 1)

    def test_no_bars_no_bobbing(self):
        fig = self._figure("speaking", 0.9)
        self.assertFalse(hasattr(fig, "_bars"),
                         "speaking bars are gone — glow/shimmer only")
        src = (ROOT / "nova" / "gui" / "widgets.py").read_text(
            encoding="utf-8")
        fig_src = src[src.index("class EtherealFigure"):]
        fig_src = fig_src[:fig_src.index("# ── IsometricHubWidget")]
        # The pose never scales/bobs via a painter transform: no
        # scale transform in paint. (v4: the 1.00-1.02 breathing
        # scale is done by resizing the destination rect, not a
        # transform — the pose itself never moves.)
        self.assertNotIn("p.scale(", fig_src)
        self.assertNotIn("setScale", fig_src)

    def test_glow_and_shimmer_follow_real_level(self):
        loud = self._figure("speaking", 0.9)
        quiet = self._figure("speaking", 0.1)
        self.assertGreater(loud._glow, quiet._glow + 0.15)
        self.assertGreater(loud._wisp_amp, quiet._wisp_amp + 0.2)

    def test_figure_fits_inside_widget(self):
        _app()
        fig = EtherealFigure(size=340)
        fig.resize(440, 340)
        x0, y0, x1, y1 = fig.figure_bounds()
        self.assertGreaterEqual(x0, 0)
        self.assertGreaterEqual(y0, 0)
        self.assertLessEqual(x1, 440)
        self.assertLessEqual(y1, 340)


class TestPickCardsNoClip(unittest.TestCase):
    def setUp(self):
        self.window = _make_window()

    def tearDown(self):
        self.window.close()

    def test_long_titles_and_summaries_not_clipped(self):
        self.window._show_picks([
            {"title": "Google News - Artificial Intelligence breakthrough "
                      "announced today",
             "summary": "Read full articles, watch videos, and browse "
                        "thousands of titles on the latest AI research "
                        "and product launches from around the world."},
            {"title": "The Latest AI News and in-depth analysis",
             "summary": "Get the latest AI news and in-depth analysis "
                        "from the top sources, updated every hour."},
            {"title": "AI News | Latest updates from the field",
             "summary": "1 day ago · Explore the latest artificial "
                        "intelligence developments and what they mean."},
        ])
        _app().processEvents()
        self.assertEqual(len(self.window.pick_cards), 3)
        for card in self.window.pick_cards:
            # The layout never squeezes a card below its content.
            self.assertGreaterEqual(card.height(),
                                    card.sizeHint().height() - 2)
            labels = card.findChildren(QLabel)
            self.assertTrue(all(lab.height() > 0 for lab in labels))

    def test_fallback_picks_never_show_an_error(self):
        from nova.gui.window import FALLBACK_PICKS
        self.assertEqual(len(FALLBACK_PICKS), 3)
        for pick in FALLBACK_PICKS:
            self.assertTrue(pick["title"])
            self.assertTrue(pick["summary"])
            joined = (pick["title"] + pick["summary"]).lower()
            for bad in ("couldn't", "error", "failed", "unavailable",
                        "check the connection"):
                self.assertNotIn(bad, joined)
        # Empty fetch result -> fallback cards, never an error label.
        self.window._show_picks([])
        _app().processEvents()
        self.assertEqual(len(self.window.pick_cards), 3)
        texts = [w.text() for w in self.window.findChildren(QLabel)]
        self.assertFalse(any("couldn't load" in t.lower() for t in texts))


class TestSlimControlsAndPanels(unittest.TestCase):
    def setUp(self):
        self.window = _make_window()

    def tearDown(self):
        self.window.close()

    def test_no_big_terminate_ptt_bar(self):
        btns = [b.text() for b in self.window.findChildren(QPushButton)]
        self.assertNotIn("TERMINATE", btns)
        self.assertNotIn("PUSH-TO-TALK", btns)
        self.assertLessEqual(self.window.terminate_btn.height(), 32)
        self.assertLessEqual(self.window.ptt.height(), 32)
        self.assertTrue(self.window.status_pill.isVisible())

    def test_panels_are_chamfered(self):
        for panel in (self.window.left_panel, self.window.right_panel,
                      self.window.figure_panel, self.window.hub):
            self.assertIsInstance(panel, ChamferPanel,
                                  f"{panel} is not chamfered")
        # v7: the rail is NOT a panel — the mockup's rail pills float
        # straight on the background, so the rail is a plain widget.
        from PyQt6.QtWidgets import QWidget as _QWidget
        self.assertIsInstance(self.window.rail_frame, _QWidget)
        self.assertNotIsInstance(self.window.rail_frame, ChamferPanel)

    def test_left_panel_one_line_heading_and_plain_date(self):
        self.assertFalse(self.window.left_heading.wordWrap())
        self.assertEqual(self.window.left_heading.text(),
                         "Three things for you today")
        # The heading must FIT on one line inside the panel — 15px
        # bold measured 257px against a 246px viewport and clipped
        # the whole left column at the right edge.
        width = self.window.left_heading.fontMetrics().horizontalAdvance(
            self.window.left_heading.text())
        self.assertLessEqual(width, self.window.left_heading.width())
        labels = [w.text() for w in self.window.findChildren(QLabel)]
        self.assertTrue(any("Tap one to talk about it" in t
                            for t in labels))
        # Date/weather labels carry no box (no border in stylesheet).
        self.assertNotIn("border: 1px",
                         self.window.weather_line.styleSheet())

    def test_right_panel_intro_has_no_box_and_input_is_last(self):
        # Intro label: plain text, no border/box around it.
        intros = [w for w in self.window.findChildren(QLabel)
                  if "Aapka personal AI assistant" in w.text()]
        self.assertEqual(len(intros), 1)
        self.assertNotIn("border: 1px", intros[0].styleSheet())
        # Mic row is small and subtle.
        self.assertLessEqual(self.window.mic_btn.height(), 32)
        # The input bar is the last row of the right panel layout:
        # v7 wraps it in one QFrame bar (field + attach + send
        # inside), so the last item is that frame, whose layout
        # holds the input.
        panel_lay = self.window.right_panel.layout()
        last = panel_lay.itemAt(panel_lay.count() - 1)
        self.assertIsNotNone(last)
        if last.layout() is not None:
            widgets = [last.layout().itemAt(i).widget()
                       for i in range(last.layout().count())]
        else:
            last_widget = last.widget()
            self.assertIsNotNone(last_widget)
            inner = last_widget.layout()
            self.assertIsNotNone(inner)
            widgets = [inner.itemAt(i).widget()
                       for i in range(inner.count())]
        self.assertIn(self.window.input, widgets)

    def test_hub_has_three_layers_and_four_3d_bars(self):
        self.assertIsInstance(self.window.hub_graphic, IsometricHubWidget)
        self.assertEqual(IsometricHubWidget.LAYERS, 3)
        self.assertEqual(len(IsometricHubWidget.BARS), 4)
        self.assertEqual(len(IsometricHubWidget.LAYER_Z), 3)

    def test_body_grey_is_stonic_grey(self):
        self.assertEqual(GREY_TEXT, "#9CA3AF")


class TestAuthStonicStyle(unittest.TestCase):
    def test_auth_uses_one_stonic_style(self):
        import nova.gui.auth_window as aw
        self.assertFalse(hasattr(aw, "ShimmerBar"))
        # No gradient fills or glow effects anywhere in auth code.
        src = (ROOT / "nova" / "gui" / "auth_window.py").read_text(
            encoding="utf-8")
        self.assertNotIn("qlineargradient", src)
        self.assertNotIn("QRadialGradient", src)
        self.assertNotIn("QLinearGradient", src)
        self.assertNotIn("ShimmerBar", src)
        self.assertNotIn("_plane_track", src)
        self.assertNotIn("_start_plane", src)
        self.assertNotIn("QGraphicsDropShadowEffect", src)
        # Primary button: Stonic pill.
        _app()
        btn = aw.PrimaryButton("Test")
        self.assertIn("border-radius: 999px", btn.styleSheet())
        self.assertIn("22D3EE", btn.styleSheet())
        self.assertNotIn("qlineargradient", btn.styleSheet())


class TestResponsiveNarrow(unittest.TestCase):
    def setUp(self):
        self.window = _make_window()

    def tearDown(self):
        self.window.close()

    def test_900px_window_shrinks_cleanly(self):
        self.window.resize(900, 700)
        _app().processEvents()
        self.assertEqual(self.window.width(), 900)
        # v6: panel widths are PROPORTIONAL to the window (was the
        # v5 step table: 232/280/118). At 900px the floors apply:
        # left 220, right 278 (v7 mockup fractions), rail 112.
        self.assertEqual(self.window.left_panel.width(), 220)
        self.assertEqual(self.window.right_panel.width(), 278)
        self.assertEqual(self.window.rail_frame.width(), 112)
        self.assertFalse(self.window.connector.isVisible())
        # Nothing overflows: the figure still has room, and the
        # heading still fits on one line at 900px too.
        self.assertGreaterEqual(self.window.figure.width(), 180)
        width = self.window.left_heading.fontMetrics().horizontalAdvance(
            self.window.left_heading.text())
        self.assertLessEqual(width, self.window.left_heading.width())
        # Narrow rows hide their secondary bits instead of
        # squeezing: hub tabs + suggestions + right expand go away,
        # the hub keeps its graphic + question, the right panel
        # keeps VOICE/NOTES + call + new chat.
        self.assertFalse(self.window.hub_tabs.isVisible())
        self.assertFalse(self.window.hub_state.isVisible())
        self.assertTrue(all(not b.isVisible()
                            for b in self.window.hub_suggestions))
        self.assertFalse(self.window._right_expand.isVisible())
        # The hub stacks at narrow widths (graphic on top, text
        # below) instead of squeezing the text column to ~90px.
        self.assertTrue(self.window._hub_stacked)
        # The left column's content fits its viewport now (the tap
        # row used to force it 35px wider and clip the cards).
        from PyQt6.QtWidgets import QScrollArea
        for sa in self.window.left_panel.findChildren(QScrollArea):
            self.assertLessEqual(sa.widget().width(),
                                 sa.viewport().width() + 1)
        # Back to normal restores the full layout (v6: at 1280px
        # the right panel is only 260px, so the fullscreen button
        # stays hidden there — restore at 1920x1080 instead, where
        # the panel is 592px and everything returns; v7 left panel
        # is 360px at 1920).
        self.window.resize(1920, 1080)
        _app().processEvents()
        self.assertEqual(self.window.left_panel.width(), 360)
        self.assertTrue(self.window.connector.isVisible())
        self.assertTrue(self.window.hub_tabs.isVisible())
        self.assertTrue(all(b.isVisible()
                            for b in self.window.hub_suggestions))
        self.assertTrue(self.window._right_expand.isVisible())
        self.assertFalse(self.window._hub_stacked)


class TestNoVoiceprint(unittest.TestCase):
    def test_no_owner_only_voice_anywhere_in_gui(self):
        for path in (ROOT / "nova" / "gui").glob("*.py"):
            src = path.read_text(encoding="utf-8")
            self.assertNotIn("voiceprint", src.lower(), path.name)
            self.assertNotIn("owner_only", src.lower(), path.name)


class TestStonicV3(unittest.TestCase):
    """V3 fixes against Muhammad's 2026-12-07 laptop screenshot.

    * Figure: v4 — the approved generated character image replaces
      the code-drawn face/ribbons. The face is dim and ghostly by
      design (half-hidden in smoke), so the pixel tests check the
      face REGION is clearly brighter than the dark panel corner,
      the ribbon region is full of bright pixels, and speaking
      renders brighter than idle (real RMS level).
    * Status pill vs PTT hint: v2 hard-coded 330/280px panel heights
      squeezed the pill out of the figure panel (it overlapped the
      hint below) — panel heights are now content-derived.
    * Visual Hub suggestions: v2 buttons had no minimum height, so
      the layout squeezed them until the text clipped at the top —
      now each button's minimum comes from its font metrics.
    * Picks: Bing event-listing / site-section results (e.g.
      "OpenAI | Research & Deployment") are filtered out.
    * Globe: denser dots + 3D sphere shading.
    """

    def _render_on_dark(self, widget, size: int):
        """Render a paint-only widget onto a dark panel (its real
        backdrop in the window) and return the image. A bare
        offscreen widget has a light default background, which
        would fake every brightness reading — so the widget is put
        inside a dark parent and the PARENT is grabbed."""
        from PyQt6.QtWidgets import QVBoxLayout, QWidget
        parent = QWidget()
        parent.setStyleSheet("background: #050508;")
        lay = QVBoxLayout(parent)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(widget)
        parent.resize(size, size)
        parent.show()
        _app().processEvents()
        # Keep the parent alive on the test instance: if it is
        # garbage-collected, Qt deletes the child widget with it.
        self._dark_parent = parent
        return parent.grab().toImage()

    def test_face_is_filled_not_outline(self):
        _app()
        fig = EtherealFigure(size=340)
        fig.set_state("idle")
        for _ in range(8):
            fig._tick()
        img = self._render_on_dark(fig, 340)
        # Face centre comes from the image itself now (right-of-
        # centre, half-hidden in smoke — dim by design, but clearly
        # brighter than the dark panel behind it).
        fx, fy = fig.face_point()
        face = 0
        n = 0
        for x in range(int(fx) - 12, int(fx) + 12, 2):
            for y in range(int(fy) - 12, int(fy) + 12, 2):
                c = img.pixelColor(x, y)
                face += (c.red() + c.green() + c.blue()) // 3
                n += 1
        face //= max(n, 1)
        corner = img.pixelColor(15, 15)
        corner_mean = (corner.red() + corner.green()
                       + corner.blue()) // 3
        self.assertGreater(face, 20, "face region must be visible")
        self.assertGreater(face, corner_mean + 15,
                           "face must stand out from the dark panel")

    def test_ribbons_are_bright_not_grey(self):
        _app()
        fig = EtherealFigure(size=340)
        fig.set_state("idle")
        for _ in range(8):
            fig._tick()
        img = self._render_on_dark(fig, 340)
        w, h = img.width(), img.height()
        bright = 0
        for x in range(int(w * 0.08), int(w * 0.55), 3):
            for y in range(int(h * 0.12), int(h * 0.75), 3):
                c = img.pixelColor(x, y)
                if (c.red() + c.green() + c.blue()) // 3 > 60:
                    bright += 1
        # The ribbon region (left side) must be full of bright
        # pixels from the generated image, not a dark empty panel.
        self.assertGreater(bright, 120, f"only {bright} bright pixels")

    def test_panels_never_squeeze_below_content(self):
        window = _make_window()
        window.resize(1920, 1000)
        _app().processEvents()
        import time as _time
        _time.sleep(0.3)
        _app().processEvents()
        fig_lay = window.figure_panel.layout()
        self.assertGreaterEqual(
            window.figure_panel.height(),
            fig_lay.totalMinimumSize().height(),
            "figure panel squeezed below its content")
        hub_lay = window.hub.layout()
        self.assertGreaterEqual(
            window.hub.height(), hub_lay.totalMinimumSize().height(),
            "hub squeezed below its content")
        # The status pill stays inside the figure panel (it
        # overflowed the panel's bottom edge and overlapped the
        # PTT hint on Muhammad's screenshot).
        pill_rect = window.status_pill.rect()
        pill_tl = window.status_pill.mapTo(window, pill_rect.topLeft())
        pill_br = window.status_pill.mapTo(window, pill_rect.bottomRight())
        panel_rect = window.figure_panel.rect()
        panel_tl = window.figure_panel.mapTo(window,
                                             panel_rect.topLeft())
        panel_br = window.figure_panel.mapTo(window,
                                             panel_rect.bottomRight())
        self.assertGreaterEqual(pill_tl.y(), panel_tl.y())
        self.assertLessEqual(pill_br.y(), panel_br.y())
        # ... and the PTT hint sits below the panel, not under it.
        # v7: the PTT row is hidden in idle, so it has no laid-out
        # position to measure — show it (listening) first, then
        # re-measure the panel (it shrinks by the control row).
        window._set_state("listening")
        _app().processEvents()
        panel_br = window.figure_panel.mapTo(
            window, window.figure_panel.rect().bottomRight())
        hint_rect = window._ptt_hint.rect()
        hint_tl = window._ptt_hint.mapTo(window, hint_rect.topLeft())
        self.assertGreaterEqual(hint_tl.y(), panel_br.y())
        # Hub suggestion buttons keep their full text height.
        # (v5: padding 6px, minimum = font height + 14. v6: the
        # padding is scale-dependent — +14 at full size, +10 when
        # the window is smaller than the 1920x1080 reference.)
        pad = 14 if window._font_scale >= 1.0 else 10
        for btn in window.hub_suggestions:
            self.assertGreaterEqual(
                btn.height(), btn.fontMetrics().height() + pad,
                f"hub button {btn.text()[:20]!r} squeezed")
            self.assertGreaterEqual(btn.minimumHeight(),
                                    btn.fontMetrics().height() + pad)

    def test_picks_filter(self):
        from nova.gui.window import MainWindow
        usable = MainWindow._usable_pick
        # Muhammad's screenshot: an OpenAI events page, not news.
        self.assertFalse(usable(
            "OpenAI | Research & Deployment",
            "Event Nov 12, 2026 Watch the recording Introducing "
            "Images 2.6 Product Nov 4, 2026 Measuring AI progress "
            "on the tasks that matter ..."))
        self.assertFalse(usable("Something | About",
                                "About our company and team."))
        self.assertFalse(usable("", ""))
        # Real article picks pass.
        self.assertTrue(usable(
            "What is artificial intelligence (AI)? - IBM",
            "Nov 23, 2026 · Artificial intelligence (AI) is "
            "technology that enables computers to simulate human "
            "learning."))
        self.assertTrue(usable(
            "Google Gemini",
            "Meet Gemini, Google's AI assistant. Get help with "
            "writing, planning, brainstorming, and more."))

    def test_globe_renders_dense_and_bright(self):
        _app()
        globe = DottedGlobeWidget(size=230)
        img = self._render_on_dark(globe, 230)
        w, h = img.width(), img.height()
        bright = 0
        for x in range(0, w, 2):
            for y in range(0, h, 2):
                c = img.pixelColor(x, y)
                if (c.red() + c.green() + c.blue()) // 3 > 100:
                    bright += 1
        self.assertGreater(bright, 600,
                           f"globe too sparse/dim: {bright} bright px")


if __name__ == "__main__":
    unittest.main()
