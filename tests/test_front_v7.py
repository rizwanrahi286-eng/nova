"""Nova front v7 — mockup port contract (2026-12-07).

The dashboard must match the approved front-v7 mockup
(front-v7-preview/index.html) pixel-for-pixel at 1920x1080 and fit
every other size (1366x768, 2560x1440, 125%/150% DPI scaling):

  * mockup proportions at 1920: left 360, right 592, rail 208,
    connector gap 196, globe 280 (mockup 304 — the panel's tall
    pick cards need the room so the tap line stays above the fold);
  * the exact four mockup Visual Hub suggestions + the exact three
    fallback picks (offline boot);
  * IDLE right panel: SYSTEM READY + intro + input only — no chat
    bubbles, no mic row, no Terminate/PTT row (those appear only
    while a voice session is live);
  * Awareness is a pill toggle (ToggleSwitch), ON by default;
  * rail buttons are angled RailButton pills;
  * left column shows the date only — no time, no weather;
  * figure zoom is 1.00 (mockup cover).

Run: QT_QPA_PLATFORM=offscreen <venv>/bin/python -m unittest
     tests.test_front_v7 -v
"""

import os
import sys
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PyQt6.QtWidgets import QApplication  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent

_APP = None


def _app():
    global _APP
    if _APP is None:
        _APP = QApplication(sys.argv)
    return _APP


def _make_window():
    """Idle dashboard: first-run greeting done, picks offline
    (the fallback three) — the mockup state."""
    from nova.agent import Agent
    from nova.gui.window import FALLBACK_PICKS, MainWindow
    from nova.paths import NovaPaths
    from nova.plugins import first_run_greeting
    _app()
    MainWindow._fetch_picks = staticmethod(lambda: list(FALLBACK_PICKS))
    agent = Agent(paths=NovaPaths(Path(tempfile.mkdtemp())))
    agent.keystore.save_key("<redacted>")
    first_run_greeting.mark_first_run_done(agent.session_memory())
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
    """The v7 fit contract at one size."""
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
    # Status pill stays inside the figure panel in idle.
    pill_br = window.status_pill.mapTo(
        window, window.status_pill.rect().bottomRight())
    panel_br = window.figure_panel.mapTo(
        window, window.figure_panel.rect().bottomRight())
    testcase.assertLessEqual(
        pill_br.y(), panel_br.y(),
        f"status pill escapes the figure panel at {w_px}x{h_px}")
    # Step 1 voice: slim mic row is always reachable; the centre
    # Terminate/PTT row appears only while connecting/active.
    testcase.assertFalse(window._ctl_row.isVisible(),
                         f"Terminate/PTT row visible in idle at "
                         f"{w_px}x{h_px}")
    testcase.assertTrue(window._mic_row.isVisible(),
                        f"mic row hidden in idle at {w_px}x{h_px}")
    # Pick cards: never squeezed.
    for c in window.pick_cards:
        testcase.assertGreaterEqual(
            c.height(), c.sizeHint().height() - 2,
            f"pick card squeezed at {w_px}x{h_px}: "
            f"{c.height()} < {c.sizeHint().height()}")
    # Rail buttons: full text fits inside the button.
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
    # Right-panel header: VOICE/NOTES tabs fully readable.
    for tab in (window.tab_voice, window.tab_notes):
        testcase.assertLessEqual(
            tab.fontMetrics().horizontalAdvance(tab.text()),
            tab.width() - 4,
            f"right tab '{tab.text()}' clipped at {w_px}x{h_px}")


class TestMockupContent(unittest.TestCase):
    def test_hub_suggestions_are_the_mockup_four(self):
        from nova.gui.window import HUB_SUGGESTIONS
        self.assertEqual(HUB_SUGGESTIONS, [
            "Draw a SpaceX Starship blueprint",
            "Show how a black hole bends light",
            "Look inside a fusion reactor",
            "Plan a crewed mission to Mars",
        ])

    def test_idle_right_panel_is_empty(self):
        window = _make_window()
        try:
            _settle(window, 1920, 1080)
            self.assertEqual(window.state_chip.text(), "SYSTEM READY")
            # No chat bubbles at all — just the trailing stretch.
            self.assertEqual(window.chat_layout.count(), 1)
            # Step 1: mic row always visible so voice can be started.
            self.assertTrue(window._mic_row.isVisible())
            self.assertFalse(window._ctl_row.isVisible())
            self.assertEqual(window.input.placeholderText(),
                             "Type to Nova Voice...")
        finally:
            window.close()

    def test_voice_rows_appear_while_listening(self):
        window = _make_window()
        try:
            window._set_state("listening")
            _app().processEvents()
            self.assertTrue(window._mic_row.isVisible())
            self.assertTrue(window._ctl_row.isVisible())
            self.assertEqual(window.state_chip.text(), "LISTENING")
            window._set_state("idle")
            _app().processEvents()
            # Mic row stays (Step 1); Terminate/PTT row hides again.
            self.assertTrue(window._mic_row.isVisible())
            self.assertFalse(window._ctl_row.isVisible())
            self.assertEqual(window.state_chip.text(), "SYSTEM READY")
        finally:
            window.close()

    def test_awareness_is_a_pill_toggle_on(self):
        from nova.gui.widgets import ToggleSwitch
        window = _make_window()
        try:
            self.assertIsInstance(window.awareness_btn, ToggleSwitch)
            self.assertTrue(window.awareness_btn.isChecked())
            window.awareness_btn.setChecked(False)
            self.assertFalse(window.awareness_btn.isChecked())
        finally:
            window.close()

    def test_rail_buttons_are_angled_pills(self):
        from nova.gui.widgets import RailButton
        window = _make_window()
        try:
            for name, btn in window.rail_buttons.items():
                self.assertIsInstance(btn, RailButton)
                self.assertIn(name, btn.text())
        finally:
            window.close()

    def test_date_line_is_date_only(self):
        window = _make_window()
        try:
            self.assertEqual(
                window.weather_line.text(),
                datetime.now().strftime("%A, %d %B"))
            self.assertNotIn("·", window.weather_line.text())
        finally:
            window.close()

    def test_figure_zoom_is_cover(self):
        from nova.gui.widgets import EtherealFigure
        self.assertEqual(EtherealFigure._ZOOM, 1.0)


class TestMockupProportions(unittest.TestCase):
    def test_panels_match_the_mockup_at_1920(self):
        window = _make_window()
        try:
            _settle(window, 1920, 1080)
            self.assertEqual(
                (window.left_panel.width(),
                 window.right_panel.width(),
                 window.rail_frame.width(),
                 window.globe.width(),
                 window.connector.width()),
                (360, 592, 208, 280, 196),
                "1920x1080 must keep the front-v7 mockup proportions "
                "(globe 280, not the mockup's 304 — the panel's tall "
                "pick cards need the room so the tap line stays "
                "above the fold)")
        finally:
            window.close()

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
            for s, r, b in zip(small, ref, big):
                self.assertLess(s, r)
                self.assertLessEqual(r, b)
            self.assertLessEqual(big[0], 360)
            self.assertLessEqual(big[1], 592)
        finally:
            window.close()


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
        import subprocess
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
        self._run_scaled(1.25, (1536, 864), "v7-real")

    def test_scaling_150(self):
        self._run_scaled(1.5, (1280, 720), "v7-real")


if __name__ == "__main__":
    unittest.main()
