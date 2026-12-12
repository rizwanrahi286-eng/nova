"""Nova front v6 — FULLY RESPONSIVE (2026-12-07).

The v5 front fit 1920x1080/1000 but overflowed at 1366x768 and at
150% Windows DPI scaling (1280x720 logical): the centre scrollbar
appeared and hub line 04 fell off the window. v6 makes the layout
screen-size driven (same Stonic design/layout, only sizes adjust):

  * panel widths are PROPORTIONAL to the window (front-v7 mockup
    proportions at the 1920 reference: left 360, right 592,
    rail 208, connector gap 196), clamped;
  * fonts scale gently with the window (kf, floored at 0.80);
  * the figure height comes from a HEIGHT BUDGET (header + toggle +
    controls + hub minimum measured first, figure takes the rest),
    with a closed loop that fits the layout's SIZEHINT total to the
    viewport (the centre scroll area sizes its content to the
    sizeHint, not the minimum);
  * rail buttons + hub graphic shrink with the window; the hub
    question/sub never wrap (their stale 2-line sizeHints inflated
    the hub minimum at small widths);
  * a deferred settle pass re-measures after the layout settles at
    the real width (word-wrapped labels report true heights only
    then).

Checks (scale 1.0, in-process): 1366x768, 1920x1080, 1920x1000,
2560x1440, 1536x864 (125% logical), 1280x720 (150% logical) — hub
01-04 fully inside the window, NO centre scrollbar, pick cards never
squeezed, rail/figure/globe/input visible, status pill never
overlapping the Terminate/PTT row. DPI scaling itself (QT_SCALE_
FACTOR 1.25/1.5, real font + layout scaling) is covered by
tests/shoot_front_v6.py, spawned as subprocesses below.

Run: QT_QPA_PLATFORM=offscreen <venv>/bin/python -m unittest
     tests.test_front_v6 -v
"""

import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PyQt6.QtWidgets import QApplication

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
    _app()
    agent = Agent(paths=NovaPaths(Path(tempfile.mkdtemp())))
    agent.keystore.save_key("AIzaTestKey1234567890")
    # Front tests: no auto voice (Step 1.1) in these boots.
    agent.config.set("voice", "auto_start", value=False)
    window = MainWindow(agent=agent, authenticated=True)
    window.show()
    _app().processEvents()
    time.sleep(0.5)
    _app().processEvents()
    return window


def _settle(window, w_px, h_px):
    """Resize and let the deferred responsive settle passes run."""
    window.resize(w_px, h_px)
    for _ in range(10):
        time.sleep(0.1)
        _app().processEvents()


def _check_fits(testcase, window, w_px, h_px):
    """The v6 fit contract at one size."""
    bar = window._centre_scroll.verticalScrollBar()
    testcase.assertEqual(
        bar.maximum(), 0,
        f"centre scrollbar appears at {w_px}x{h_px} "
        f"(max {bar.maximum()})")
    testcase.assertFalse(
        bar.isVisible(), f"centre scrollbar visible at {w_px}x{h_px}")
    for i, btn in enumerate(window.hub_suggestions):
        testcase.assertTrue(btn.isVisible(),
                            f"hub line {i + 1} hidden at {w_px}x{h_px}")
        br = btn.mapTo(window, btn.rect().bottomRight())
        testcase.assertLessEqual(
            br.y(), window.height() - 2,
            f"hub line {i + 1} clipped at {w_px}x{h_px}")
        testcase.assertGreaterEqual(
            btn.height(), btn.fontMetrics().height(),
            f"hub line {i + 1} squeezed at {w_px}x{h_px}")
    hub_br = window.hub.mapTo(window, window.hub.rect().bottomRight())
    testcase.assertLessEqual(hub_br.y(), window.height() - 2,
                             f"hub panel clipped at {w_px}x{h_px}")
    # Status pill must not overlap the Terminate/PTT row below the
    # figure panel (the v2 laptop bug) — v7: the row is hidden in
    # idle, so the pill must stay inside the figure panel instead.
    pill_br = window.status_pill.mapTo(
        window, window.status_pill.rect().bottomRight())
    if window._ctl_row.isVisible():
        term_top = window.terminate_btn.mapTo(
            window, window.terminate_btn.rect().topLeft())
        testcase.assertLessEqual(
            pill_br.y(), term_top.y(),
            f"status pill overlaps Terminate row at {w_px}x{h_px}")
    else:
        panel_br = window.figure_panel.mapTo(
            window, window.figure_panel.rect().bottomRight())
        testcase.assertLessEqual(
            pill_br.y(), panel_br.y(),
            f"status pill escapes the figure panel at {w_px}x{h_px}")
    # Rail, figure, globe and input all visible and inside.
    for name, widget in (("rail", window.rail_frame),
                         ("figure", window.figure),
                         ("globe", window.globe),
                         ("input", window.input)):
        testcase.assertTrue(widget.isVisible(),
                            f"{name} hidden at {w_px}x{h_px}")
        br = widget.mapTo(window, widget.rect().bottomRight())
        testcase.assertLessEqual(br.x(), window.width(),
                                 f"{name} overflows right at {w_px}x{h_px}")
        testcase.assertLessEqual(br.y(), window.height(),
                                 f"{name} overflows bottom at {w_px}x{h_px}")
    # Pick cards: never squeezed — actual height at least the
    # content sizeHint (word-wrapped titles/summaries fully shown).
    for c in window.pick_cards:
        testcase.assertGreaterEqual(
            c.height(), c.sizeHint().height() - 2,
            f"pick card squeezed at {w_px}x{h_px}: "
            f"{c.height()} < {c.sizeHint().height()}")
    # Rail buttons: full text fits inside the button (the 1366px /
    # 150% screenshots clipped MEMORY/CHARACTER/SETTING).
    for name, btn in window.rail_buttons.items():
        testcase.assertLessEqual(
            btn.fontMetrics().horizontalAdvance(btn.text()),
            btn.width() - 8,
            f"rail {name} text clipped at {w_px}x{h_px}: "
            f"'{btn.text()}' needs "
            f"{btn.fontMetrics().horizontalAdvance(btn.text())}px "
            f"in a {btn.width()}px button")
        testcase.assertIn(name, btn.text(),
                          f"rail {name} lost its name at {w_px}x{h_px}")
    # Right-panel header: VOICE/NOTES tabs fully readable, never
    # squeezed until the text clips at the panel edge.
    for tab in (window.tab_voice, window.tab_notes):
        testcase.assertLessEqual(
            tab.fontMetrics().horizontalAdvance(tab.text()),
            tab.width() - 4,
            f"right tab '{tab.text()}' clipped at {w_px}x{h_px}")
    tab_left = window.tab_voice.mapTo(
        window, window.tab_voice.rect().topLeft())
    panel_left = window.right_panel.mapTo(
        window, window.right_panel.rect().topLeft())
    testcase.assertGreaterEqual(
        tab_left.x(), panel_left.x() + 10,
        f"VOICE tab starts outside the right panel at {w_px}x{h_px}")


class TestResponsiveFitsEverySize(unittest.TestCase):
    SIZES = ((1366, 768), (1920, 1080), (1920, 1000), (2560, 1440),
             (1536, 864), (1280, 720))

    def test_all_sizes_fit(self):
        window = _make_window()
        try:
            for w_px, h_px in self.SIZES:
                _settle(window, w_px, h_px)
                self.assertEqual((window.width(), window.height()),
                                 (w_px, h_px))
                _check_fits(self, window, w_px, h_px)
        finally:
            window.close()


class TestProportionalPanelsAndFonts(unittest.TestCase):
    def test_panels_scale_with_window(self):
        window = _make_window()
        try:
            _settle(window, 1366, 768)
            small = (window.left_panel.width(),
                     window.right_panel.width(),
                     window.rail_frame.width(), window.globe.width())
            _settle(window, 1920, 1080)
            ref = (window.left_panel.width(),
                   window.right_panel.width(),
                   window.rail_frame.width(), window.globe.width())
            _settle(window, 2560, 1440)
            big = (window.left_panel.width(),
                   window.right_panel.width(),
                   window.rail_frame.width(), window.globe.width())
            # Proportional: small < reference <= big, within clamps.
            for s, r, b in zip(small, ref, big):
                self.assertLess(s, r)
                self.assertLessEqual(r, b)
            self.assertEqual(ref, (360, 592, 208, 280),
                             "1920x1080 must keep the front-v7 mockup "
                             "proportions (globe 280, not the mockup's "
                             "304 — the tall pick cards need the room)")
            self.assertLessEqual(big[0], 360)
            self.assertLessEqual(big[1], 592)
        finally:
            window.close()

    def test_fonts_shrink_small_grow_big(self):
        window = _make_window()
        try:
            _settle(window, 1366, 768)
            small_q = window._hub_question.font().pointSize()
            small_sugg = window.hub_suggestions[0].font().pointSize()
            _settle(window, 1920, 1080)
            ref_q = window._hub_question.font().pointSize()
            ref_sugg = window.hub_suggestions[0].font().pointSize()
            _settle(window, 2560, 1440)
            big_q = window._hub_question.font().pointSize()
            self.assertLess(small_q, ref_q)
            self.assertEqual(ref_q, 17, "hub question is 17px at 1920")
            self.assertLess(small_sugg, ref_sugg)
            self.assertGreaterEqual(big_q, ref_q)
            self.assertGreaterEqual(small_sugg, 9,
                                    "suggestion text must stay readable")
        finally:
            window.close()

    def test_globe_never_wider_than_its_panel(self):
        window = _make_window()
        try:
            for w_px, h_px in ((1366, 768), (1280, 720), (900, 700)):
                _settle(window, w_px, h_px)
                self.assertLessEqual(
                    window.globe.width(),
                    window.left_panel.width() - 28,
                    f"globe wider than left panel at {w_px}x{h_px}")
        finally:
            window.close()

    def test_narrow_window_still_clean(self):
        window = _make_window()
        try:
            _settle(window, 900, 700)
            self.assertLessEqual(window.left_panel.width(), 240)
            self.assertFalse(window.connector.isVisible(),
                             "strip must hide below 1000px")
            # Hub suggestions hide below 1280px (by design); the hub
            # keeps its graphic + question, nothing overlaps.
            self.assertFalse(window.hub_suggestions[0].isVisible())
            bar = window._centre_scroll.verticalScrollBar()
            self.assertEqual(bar.maximum(), 0,
                             "centre scrollbar at 900x700")
        finally:
            window.close()


class TestDpiScalingSubprocess(unittest.TestCase):
    """Real DPI scaling: QT_SCALE_FACTOR 1.25/1.5 in a fresh process
    (it only takes effect before QApplication is created). The
    shoot script resizes to the LOGICAL size (1536x864 / 1280x720)
    and asserts the same fit contract; the grab comes out at
    1920x1080 physical px."""

    def _run_scaled(self, scale, logical, tag):
        env = dict(os.environ)
        env["QT_QPA_PLATFORM"] = "offscreen"
        env["QT_SCALE_FACTOR"] = str(scale)
        cmd = [sys.executable, str(ROOT / "tests" / "shoot_front_v7.py"),
               "--check-only", "--sizes", f"{logical[0]}x{logical[1]}",
               "--tag", tag]
        proc = subprocess.run(cmd, env=env, capture_output=True,
                              text=True, timeout=180)
        self.assertEqual(
            proc.returncode, 0,
            f"scaled check failed ({scale}x, {logical}):\n"
            f"{proc.stdout[-2000:]}\n{proc.stderr[-2000:]}")

    def test_scaling_125(self):
        self._run_scaled(1.25, (1536, 864), "125")

    def test_scaling_150(self):
        self._run_scaled(1.5, (1280, 720), "150")


if __name__ == "__main__":
    unittest.main()
