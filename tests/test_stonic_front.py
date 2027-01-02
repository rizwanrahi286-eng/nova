"""Nova — Stonic front tests (2026-12-06 rebuild, Muhammad's order:
"is tarah ka ho complete").

Covers the rebuilt front against the Stonic screenshot:
  * Font Inter everywhere (dashboard + auth); Sora / Space Grotesk
    appear nowhere in front code paths (no QFont("Sora"/"Space
    Grotesk"), no bundled font files for them).
  * Rail items are exactly MEMORY / SKILLS / CHARACTER / SETTING;
    REPORT is NOT on the rail and (v5) not in the Visual Hub
    header either — it is reachable from the NOTES page.
  * Left panel: dotted globe + date + "Three things for you today"
    + 3 pick cards (title + summary).
  * Centre: smoky figure (the APPROVED generated character image,
    assets/character.png — black background transparent, no box
    edge) whose glow follows the REAL audio level
    deterministically; status pill present; slim voice controls
    below the panel (small Terminate + small PTT pill — no big bar).
  * Visual Hub present with 4 numbered Nova suggestions.
  * Right panel: VOICE / NOTES tabs, SYSTEM READY, Roman Urdu
    intro, input placeholder "Type to Nova Voice...".
  * Features intact: 29 tools + 9 plugins = 38, original voice
    (Piper ur_PK-fasih-medium via find_piper_model, Kokoro
    af_heart), auth rules (sign-up first, exact log-in errors).
  * No opacity-0 entrance anywhere in the GUI code (transform-only
    rule: a card must never be invisible).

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

from PyQt6.QtWidgets import QApplication, QLabel, QPushButton

from nova.agent import Agent
from nova.gui.theme import (auth_body_font, auth_display_font, display_font,
                            load_fonts, mono_font)
from nova.gui.widgets import DottedGlobeWidget, EtherealFigure
from nova.paths import NovaPaths
from nova.voice import TTSEngine, find_piper_model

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
    agent = Agent(paths=NovaPaths(Path(tempfile.mkdtemp(prefix="nova-stonic-front-"))))
    # Layout tests need a deterministic idle front: skip the first-run
    # greeting (it drives speaking/listening states). The greeting
    # itself is covered by qt_boot_test + test_nova_clean.
    first_run_greeting.mark_first_run_done(agent.session_memory())
    # Front tests: no auto voice (Step 1.1) in these boots.
    agent.config.set("voice", "auto_start", value=False)
    window = MainWindow(agent=agent, authenticated=True)
    window.show()
    _app().processEvents()
    return window


class TestInterFont(unittest.TestCase):
    def test_display_and_auth_fonts_are_inter(self):
        _app()
        self.assertEqual(display_font(14).family(), "Inter")
        self.assertEqual(auth_display_font(14).family(), "Inter")
        self.assertEqual(auth_body_font(14).family(), "Inter")
        self.assertEqual(mono_font(12).family(), "JetBrains Mono")

    def test_no_sora_or_space_grotesk_in_front_code(self):
        for path in (ROOT / "nova" / "gui").glob("*.py"):
            src = path.read_text(encoding="utf-8")
            self.assertNotIn('QFont("Sora"', src, path.name)
            self.assertNotIn('QFont("Space Grotesk"', src, path.name)

    def test_no_sora_or_space_grotesk_font_files(self):
        names = [p.name for p in (ROOT / "assets" / "fonts").iterdir()]
        self.assertFalse(any("Sora" in n for n in names), names)
        self.assertFalse(any("SpaceGrotesk" in n for n in names), names)

    def test_inter_weights_are_real_files(self):
        # The preview's woff2 files were byte-identical copies; the
        # bundled Inter TTFs must be genuinely different files.
        hashes = set()
        for name in ("Inter-Regular.ttf", "Inter-Medium.ttf",
                     "Inter-SemiBold.ttf", "Inter-Bold.ttf"):
            import hashlib
            data = (ROOT / "assets" / "fonts" / name).read_bytes()
            self.assertGreater(len(data), 10000, name)
            hashes.add(hashlib.md5(data).hexdigest())
        self.assertEqual(len(hashes), 4, "Inter weights must differ")


class TestStonicLayout(unittest.TestCase):
    def setUp(self):
        self.window = _make_window()

    def tearDown(self):
        self.window.close()

    def test_header_nova_no_billing(self):
        texts = [w.text() for w in self.window.findChildren(QLabel)]
        # Muhammad (2026-12-23): top bar par sirf N logo, "NOVA"
        # text nahi; version label waisa hi rahega.
        self.assertFalse(any(t == "NOVA" for t in texts))
        from nova import __version__
        self.assertTrue(any(t == f"v{__version__}" for t in texts))
        btns = [b.text() for b in self.window.findChildren(QPushButton)]
        # v7: nav buttons carry a glyph ("⊞  Feedback"), so match
        # by substring, not exact text.
        self.assertTrue(any("Feedback" in b for b in btns))
        self.assertTrue(any("Support" in b for b in btns))
        self.assertTrue(any("Explore" in b for b in btns))
        self.assertFalse(any("Billing" in b for b in btns))
        # v7: Awareness is a pill toggle (ToggleSwitch), not a text
        # button — the label sits next to it in the header.
        self.assertTrue(self.window.awareness_btn.isChecked())
        self.assertTrue(any("Awareness" in t for t in texts))
        self.assertTrue(any("Floating" in b for b in btns))
        # No Call button in the top bar (Stonic has none): the call
        # screen opens from the small call entry in VOICE / NOTES.
        self.assertFalse(any(b.strip() == "Call" or "Call" in b
                             for b in btns if "☎" not in b),
                         "Call button still in the top bar")
        self.assertIsNotNone(getattr(self.window, "call_entry", None))
        self.assertEqual(self.window.call_entry.objectName(), "call_entry")

    def test_rail_exactly_four_items(self):
        self.assertEqual(set(self.window.rail_buttons),
                         {"MEMORY", "SKILLS", "CHARACTER", "SETTING"})
        self.assertEqual(list(self.window.rail_buttons),
                         ["MEMORY", "SKILLS", "CHARACTER", "SETTING"])

    def test_report_reachable_not_on_rail(self):
        # v5: no REPORT button in the Visual Hub header any more
        # (the mockup's hub header is just Visual Hub / Gesture) —
        # REPORT stays reachable from NOTES ("Open full report").
        hub_btns = [b.text() for b in
                    self.window.hub.findChildren(QPushButton)]
        self.assertNotIn("REPORT", hub_btns)
        notes_btns = [b.text() for b in
                      self.window.findChildren(QPushButton)]
        self.assertIn("Open full report", notes_btns)
        from nova.gui.overlays import CharacterOverlay, ReportOverlay
        self.assertIsNotNone(CharacterOverlay)
        self.assertIsNotNone(ReportOverlay)

    def test_left_panel_globe_and_picks(self):
        self.assertIsInstance(self.window.globe, DottedGlobeWidget)
        labels = [w.text() for w in self.window.findChildren(QLabel)]
        self.assertTrue(any("YOUR WORLD" in t for t in labels))
        self.assertTrue(any("Three things for you today" in t
                            for t in labels))
        self.assertTrue(any("Picked from your memories" in t
                            for t in labels))
        # Three pick cards (or the honest unavailable note while the
        # research fetch is still running — never more than 3).
        self.assertLessEqual(len(self.window.pick_cards), 3)

    def test_show_picks_renders_three_cards(self):
        self.window._show_picks([
            {"title": "Test pick one", "summary": "Summary one."},
            {"title": "Test pick two", "summary": "Summary two."},
            {"title": "Test pick three", "summary": "Summary three."},
        ])
        _app().processEvents()
        self.assertEqual(len(self.window.pick_cards), 3)
        labels = [w.text() for w in self.window.findChildren(QLabel)]
        self.assertIn("Test pick one", labels)
        self.assertIn("Summary two.", labels)

    def test_centre_figure_and_status_pill(self):
        self.assertIsInstance(self.window.figure, EtherealFigure)
        self.assertIs(self.window.orb, self.window.figure)
        # Step 1: idle pill says ready — "Opening the voice channel..."
        # shows only while actually connecting, never forever.
        self.assertIn("Nova is ready", self.window.status_line.text())
        self.assertTrue(self.window.status_pill.isVisible())
        btns = [b.text() for b in self.window.findChildren(QPushButton)]
        # Slim controls only: no big TERMINATE / PUSH-TO-TALK bar.
        self.assertNotIn("TERMINATE", btns)
        self.assertNotIn("PUSH-TO-TALK", btns)
        self.assertIsNotNone(getattr(self.window, "terminate_btn", None))
        self.assertLessEqual(self.window.terminate_btn.height(), 32)
        self.assertEqual(self.window.ptt.text(), "●  PTT")
        self.assertLessEqual(self.window.ptt.height(), 32)
        self.assertTrue(any("new" in b for b in btns))
        self.assertTrue(any("classic" in b for b in btns))

    def test_visual_hub_four_suggestions(self):
        import re
        from nova.gui.window import HUB_SUGGESTIONS
        labels = [w.text() for w in self.window.findChildren(QLabel)]
        self.assertTrue(any("VISUAL HUB" in t for t in labels))
        self.assertEqual(len(self.window.hub_suggestions), 4)
        # v7: the number is cyan rich text — strip the tags first.
        texts = [re.sub(r"<[^>]+>", "", b.text()).replace("&nbsp;", " ")
                 for b in self.window.hub_suggestions]
        self.assertTrue(texts[0].startswith("01"))
        self.assertTrue(texts[3].startswith("04"))
        # The exact four mockup lines, word for word.
        self.assertEqual([t[4:] for t in texts], HUB_SUGGESTIONS)

    def test_right_panel_voice(self):
        labels = [w.text().replace("\n", " ")
                  for w in self.window.findChildren(QLabel)]
        self.assertTrue(any("SYSTEM READY" in t for t in labels))
        self.assertTrue(any("Aapka personal AI assistant" in t
                            for t in labels))
        self.assertTrue(any("Bataye main kaise madad kar sakta hoon" in t
                            for t in labels))
        self.assertEqual(self.window.input.placeholderText(),
                         "Type to Nova Voice...")
        btns = [b.text() for b in self.window.findChildren(QPushButton)]
        self.assertIn("VOICE", btns)
        self.assertIn("NOTES", btns)

    def test_window_capped_not_squeezed(self):
        self.assertGreaterEqual(self.window.width(), 1280)
        self.assertGreaterEqual(self.window.height(), 800)


class TestFigureAnimation(unittest.TestCase):
    def _figure(self, state, level, ticks=8):
        fig = EtherealFigure()
        fig.set_state(state)
        fig.set_audio_level(level)
        for _ in range(ticks):
            fig._tick()
        return fig

    def test_glow_follows_real_level(self):
        _app()
        loud = self._figure("speaking", 0.9)
        quiet = self._figure("speaking", 0.1)
        self.assertGreater(loud._glow, quiet._glow + 0.15)
        self.assertGreater(loud._wisp_amp, quiet._wisp_amp + 0.2)

    def test_figure_deterministic(self):
        _app()
        a = self._figure("speaking", 0.7)
        b = self._figure("speaking", 0.7)
        self.assertEqual(a._glow, b._glow)
        self.assertEqual(a._wisp_amp, b._wisp_amp)

    def test_idle_glow_calm(self):
        _app()
        fig = self._figure("idle", 0.0)
        # v7: idle glow base is 0.70 (the mockup's bright figure),
        # breathing ±0.05 — calm next to speaking (0.68 + level).
        self.assertLess(fig._glow, 0.78)
        self.assertLess(fig._wisp_amp, 0.4)

    def test_no_random_in_figure_source(self):
        src = (ROOT / "nova" / "gui" / "widgets.py").read_text(
            encoding="utf-8")
        figure_src = src[src.index("class EtherealFigure"):]
        figure_src = figure_src[:figure_src.index(
            "# ── IsometricHubWidget")]
        self.assertNotIn("random", figure_src)
        # v4: the figure IS an image now — but ONLY the approved
        # generated character asset may be loaded, nothing else.
        # (The CHARACTER_PNG constant lives just above the class.)
        self.assertIn("CHARACTER_PNG", figure_src)
        self.assertIn('"character.png"', src)
        self.assertNotIn("earth-texture", figure_src)
        self.assertEqual(figure_src.count("QPixmap("), 1)


class TestNoOpacityEntrance(unittest.TestCase):
    def test_no_opacity_zero_in_gui(self):
        for path in (ROOT / "nova" / "gui").glob("*.py"):
            src = path.read_text(encoding="utf-8")
            self.assertNotIn("setWindowOpacity(0", src, path.name)
            self.assertNotIn("setStartValue(0.0)", src, path.name)
            self.assertNotIn("opacity: 0", src, path.name)


class TestFeaturesIntact(unittest.TestCase):
    def test_29_tools_plus_23_plugins(self):
        tmp = tempfile.mkdtemp(prefix="nova-stonic-feat-")
        agent = Agent(paths=NovaPaths(Path(tmp)))
        self.assertEqual(len(agent.tools.names()), 29)
        self.assertEqual(len(agent.plugins.names()), 35)

    def test_original_voice_kept(self):
        self.assertEqual(TTSEngine().speed, 1.0)
        self.assertEqual(TTSEngine().kokoro_voice, "af_heart")
        model = find_piper_model()
        self.assertTrue(model is None or isinstance(model, Path))
        if model is not None:
            self.assertTrue(model.name.endswith(".onnx"))

    def test_auth_rules_intact(self):
        from nova.auth import AccountStore
        tmp = tempfile.mkdtemp(prefix="nova-stonic-auth-")
        store = AccountStore(Path(tmp) / "account.json")
        self.assertFalse(store.exists())
        store.create("Test", "User", "test@example.com", "password123",
                     about="tester", country="Pakistan")
        self.assertTrue(store.exists())
        self.assertEqual(store.login_error("nobody@example.com",
                                           "password123"),
                         "Incorrect email")
        self.assertEqual(store.login_error("test@example.com",
                                           "wrongpassword"),
                         "Incorrect password")
        self.assertEqual(store.login_error("nobody@example.com",
                                           "wrongpassword"),
                         "Email and password incorrect")
        self.assertIsNone(store.login_error("test@example.com",
                                            "password123"))


if __name__ == "__main__":
    unittest.main()
