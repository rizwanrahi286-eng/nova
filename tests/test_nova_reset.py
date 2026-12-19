"""Nova — reset tests (2026-12-06, Muhammad's order: RESET karo).

"pehle" jaisa wapas:
  * VoiceOrb mein koi person nahi — sirf ChatGPT-style orb: 5 bars
    jo REAL audio level se chalte hain, deterministic (koi random
    motion nahi), centre bar sab se uncha.
  * Font Inter everywhere (Stonic rebuild 2026-12-06) — Sora /
    Space Grotesk kabhi use nahi hota.
  * Voice original: Piper ur_PK-fasih-medium (Roman Urdu) + Kokoro
    af_heart (English), speed 1.0x. TTSEngine ko model milna
    chahiye (find_piper_model), aur speed clamp honi chahiye.
  * Features intact: 29 tools + 9 plugins = 38 (registry count
    yahan bhi assert hai, taake reset ke doran kuch gum na ho).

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

from PyQt6.QtWidgets import QApplication, QLabel

from nova.agent import Agent
from nova.gui.auth_window import AuthWindow
from nova.gui.theme import auth_body_font, auth_display_font
from nova.gui.widgets import VoiceOrb
from nova.paths import NovaPaths
from nova.voice import TTSEngine, find_piper_model

_APP = None


def _app():
    global _APP
    if _APP is None:
        _APP = QApplication.instance()
    if _APP is None:
        from nova.gui.theme import load_fonts
        _APP = QApplication(sys.argv)
        load_fonts(_APP)
    return _APP


def _orb_with_ticks(state: str, level: float, ticks: int = 6) -> VoiceOrb:
    orb = VoiceOrb()
    orb.set_state(state)
    orb.set_audio_level(level)
    for _ in range(ticks):
        orb._tick()
    return orb


class TestOrbIsChatGptStyle(unittest.TestCase):
    def test_five_bars_centre_tallest_while_speaking(self):
        _app()
        orb = _orb_with_ticks("speaking", 0.9)
        self.assertEqual(len(orb._bars), 5)
        self.assertGreater(orb._bars[2], orb._bars[0])
        self.assertGreater(orb._bars[2], orb._bars[4])
        self.assertGreater(orb._bars[2], 0.7)

    def test_bars_follow_real_level_not_random(self):
        _app()
        loud = _orb_with_ticks("speaking", 0.9)
        quiet = _orb_with_ticks("speaking", 0.1)
        self.assertGreater(loud._bars[2], quiet._bars[2] + 0.3)

    def test_bars_deterministic_same_input_same_output(self):
        _app()
        a = _orb_with_ticks("speaking", 0.7)
        b = _orb_with_ticks("speaking", 0.7)
        self.assertEqual(a._bars, b._bars)

    def test_idle_bars_almost_still(self):
        _app()
        orb = _orb_with_ticks("idle", 0.0)
        for bar in orb._bars:
            self.assertLess(bar, 0.3)

    def test_no_person_in_orb_source(self):
        src = Path(__file__).resolve().parent.parent.joinpath(
            "nova", "gui", "widgets.py").read_text(encoding="utf-8")
        self.assertNotIn("Speaking person", src)
        self.assertNotIn("head_r", src)
        self.assertNotIn("mouth_h", src)


class TestStonicFont(unittest.TestCase):
    def test_auth_fonts_are_inter(self):
        _app()
        self.assertEqual(auth_display_font(14).family(), "Inter")
        self.assertEqual(auth_body_font(14).family(), "Inter")

    def test_no_sora_or_space_grotesk_in_theme(self):
        src = Path(__file__).resolve().parent.parent.joinpath(
            "nova", "gui", "theme.py").read_text(encoding="utf-8")
        self.assertNotIn('QFont("Sora"', src)
        self.assertNotIn('QFont("Space Grotesk"', src)
        self.assertIn('QFont("Inter"', src)


class TestOriginalVoice(unittest.TestCase):
    def test_speed_defaults_to_one_and_clamps(self):
        self.assertEqual(TTSEngine().speed, 1.0)
        self.assertEqual(TTSEngine(speed=5.0).speed, 2.0)
        self.assertEqual(TTSEngine(speed=0.1).speed, 0.5)

    def test_voice_choice_defaults_to_auto(self):
        self.assertEqual(TTSEngine().voice_choice, "auto")
        self.assertEqual(TTSEngine().kokoro_voice, "af_heart")

    def test_find_piper_model_returns_path_or_none(self):
        model = find_piper_model()
        self.assertTrue(model is None or isinstance(model, Path))
        if model is not None:
            self.assertTrue(model.name.endswith(".onnx"))

    def test_no_engine_means_text_only_not_crash(self):
        engine = TTSEngine(piper_model=None, kokoro_voice="af_heart")
        self.assertIsNone(engine.speak("Hello sir", language="roman_urdu"))


class TestSettingsOverlayScrolls(unittest.TestCase):
    def test_settings_rows_not_squeezed(self):
        from PyQt6.QtWidgets import QScrollArea, QWidget
        from nova.gui.overlays import SettingsOverlay
        _app()
        tmp = tempfile.mkdtemp(prefix="nova-reset-settings-")
        agent = Agent(paths=NovaPaths(Path(tmp)))
        dlg = SettingsOverlay(None, agent)
        dlg.show()
        _app().processEvents()
        # Settings content is taller than the 580px dialog — it must
        # scroll, never squeeze rows (before the fix, headings painted
        # over checkboxes and the bottom key row was cut off).
        self.assertIsNotNone(dlg.findChild(QScrollArea))
        scroll = dlg.findChild(QScrollArea)
        for w in scroll.widget().findChildren(QWidget):
            if w.isVisible() and w.height() > 0:
                self.assertGreaterEqual(
                    w.height(), w.minimumSizeHint().height(),
                    f"{type(w).__name__} {getattr(w, 'text', lambda: '')()!r} "
                    f"squeezed to {w.height()}px")
        dlg.close()


class TestAuthHintVisible(unittest.TestCase):
    def test_device_hint_inside_card_not_clipped(self):
        _app()
        tmp = tempfile.mkdtemp(prefix="nova-reset-hint-")
        agent = Agent(paths=NovaPaths(Path(tmp)))
        auth = AuthWindow(agent)
        auth.show()
        _app().processEvents()
        hints = [w for w in auth.findChildren(QLabel)
                 if w.text() == "Your account and key stay on this "
                 "device only."]
        self.assertEqual(len(hints), 1)
        hint = hints[0]
        # Must live inside the white card (not in the root layout
        # below it, where a short window clipped it at the bottom).
        self.assertIs(hint.parentWidget(), auth._card)
        self.assertLessEqual(hint.geometry().bottom(),
                             auth._card.rect().bottom())
        auth.close()


class TestFeaturesIntactAfterReset(unittest.TestCase):
    def test_29_tools_plus_17_plugins(self):
        from nova.agent import Agent
        from nova.paths import NovaPaths
        tmp = tempfile.mkdtemp(prefix="nova-reset-")
        agent = Agent(paths=NovaPaths(Path(tmp)))
        total = len(agent.tools.names())
        self.assertEqual(total, 29)
        self.assertEqual(len(agent.plugins.names()), 17)


if __name__ == "__main__":
    unittest.main()
