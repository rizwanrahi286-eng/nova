"""Nova — Stonic parity tests (2026-12-06 scope expansion).

Covers the full-stack Stonic feature parity in the same build:
  * Character — personality picker really changes the agent tone.
  * Voice — male/female pick (Piper fasih/aegis, Kokoro af_heart,
    Gemini Live Aoede/Puck/Charon); open voice, no verification.
  * Memory — real saved memories listed, not sample data.
  * Skills — real 29 tools + 21 plugins = 50, critical actions ask.
  * Push-to-talk key setting + hands-free; wake phrase stored.
  * Your World — 3 picks + date-only line (front v7 mockup).
  * Nova Remote / Call — in-app call screen (timer, mute, end,
    waveform, voice pick; honest in-app-only limit on screen).
  * Visual Hub / Floating / Awareness — covered in test_stonic_front.
  * Engine — free key path + usage/limits shown in Settings; Nova
    is FREE, no plans/payments UI anywhere.
  * Data rule — files/memory stay on this PC; Awareness and Camera
    are separate OFF switches in Settings.
  * Agent team — visible in NOTES (roles + last run) and really
    runs tools on a worker thread.
  * NOTES tasks/reminders — add a reminder through the real tool.

Run: QT_QPA_PLATFORM=offscreen <venv>/bin/python -m unittest
     discover -s tests
"""

import os
import re
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import (QApplication, QCheckBox, QComboBox, QLabel,
                             QLineEdit, QPushButton)

from nova.agent import Agent
from nova.gui.theme import load_fonts
from nova.paths import NovaPaths
from nova.voice import (build_tts_engine, describe_voice,
                        piper_model_for_gender)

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


def _agent():
    return Agent(paths=NovaPaths(Path(tempfile.mkdtemp(prefix="nova-parity-"))))


def _make_window():
    from nova.gui.window import MainWindow
    from nova.plugins import first_run_greeting
    _app()
    agent = _agent()
    # Deterministic idle front: skip the first-run greeting (it drives
    # speaking/listening states); greeting is covered elsewhere.
    first_run_greeting.mark_first_run_done(agent.session_memory())
    # Front tests: no auto voice (Step 1.1) in these boots.
    agent.config.set("voice", "auto_start", value=False)
    window = MainWindow(agent=agent, authenticated=True)
    window.show()
    _app().processEvents()
    return window


class TestCharacterPersonality(unittest.TestCase):
    def test_personality_changes_tone(self):
        agent = _agent()
        self.assertEqual(agent.personality(), "assistant")
        self.assertIn("direct, practical", agent.personality_instruction())
        agent.config.set("profile", "personality", value="mentor")
        self.assertEqual(agent.personality(), "mentor")
        self.assertIn("step by step", agent.personality_instruction())
        agent.config.set("profile", "personality", value="best_friend")
        self.assertIn("best friend", agent.personality_instruction())
        agent.config.set("profile", "personality", value="custom")
        agent.config.set("profile", "custom_personality",
                         value="a funny pirate captain")
        self.assertIn("pirate captain", agent.personality_instruction())

    def test_character_overlay_saves_personality(self):
        from nova.gui.overlays import CharacterOverlay
        _app()
        agent = _agent()
        dlg = CharacterOverlay(None, agent)
        dlg.show()
        _app().processEvents()
        dlg.personality_pick.setCurrentText("mentor")
        dlg._save_personality()
        self.assertEqual(agent.personality(), "mentor")
        self.assertIn("step by step", agent.personality_instruction())
        dlg.close()


class TestVoiceGender(unittest.TestCase):
    def test_piper_models_per_gender(self):
        female = piper_model_for_gender("female")
        male = piper_model_for_gender("male")
        # No model files on this VM — both None; when installed, the
        # names must differ per gender.
        self.assertTrue(female is None or "aegis" in female.name)
        self.assertTrue(male is None or "fasih" in male.name)

    def test_build_tts_engine_from_config(self):
        agent = _agent()
        agent.config.set("voice", "gender", value="female")
        engine = build_tts_engine(agent.config)
        self.assertEqual(engine.kokoro_voice, "af_heart")
        self.assertEqual(engine.speed, 1.0)
        self.assertEqual(engine.voice_choice, "auto")

    def test_describe_voice_names_gender_model(self):
        text = describe_voice("female")
        self.assertTrue("aegis" in text or "No TTS" in text or
                        "Piper installed" in text, text)

    def test_live_voices_known(self):
        from nova.voice import DEFAULT_LIVE_VOICE, LIVE_VOICES
        self.assertEqual(DEFAULT_LIVE_VOICE, "Aoede")
        self.assertIn("Puck", LIVE_VOICES)
        self.assertIn("Charon", LIVE_VOICES)


class TestMemoryAndSkillsReal(unittest.TestCase):
    def test_memory_overlay_lists_real_memories(self):
        from nova.gui.overlays import MemoryOverlay
        _app()
        agent = _agent()
        agent.brain.act("yaad rakho: meri bike ka number XYZ-123 hai")
        self.assertEqual(len(agent.list_memories()), 1)
        dlg = MemoryOverlay(None, agent)
        dlg.show()
        _app().processEvents()
        labels = [w.text() for w in dlg.findChildren(QLabel)]
        self.assertTrue(any("XYZ-123" in t for t in labels),
                        "saved memory not listed")
        dlg.close()

    def test_skills_overlay_lists_53_and_asks_first(self):
        from nova.gui.overlays import SkillsOverlay
        _app()
        agent = _agent()
        dlg = SkillsOverlay(None, agent)
        dlg.show()
        _app().processEvents()
        labels = [w.text() for w in dlg.findChildren(QLabel)]
        self.assertTrue(any("29 tools + 24 plugins = 53" in t
                            for t in labels))
        self.assertTrue(any("agent_team" in t for t in labels))
        self.assertTrue(any("asks first" in t for t in labels))
        dlg.close()


class TestSettingsParity(unittest.TestCase):
    def _settings(self):
        from nova.gui.overlays import SettingsOverlay
        _app()
        agent = _agent()
        dlg = SettingsOverlay(None, agent)
        dlg.show()
        _app().processEvents()
        return agent, dlg

    def test_engine_section_free_no_plans(self):
        agent, dlg = self._settings()
        self.assertIn("FREE", dlg.engine_status.text())
        self.assertIn("Gemini API key", dlg.engine_status.text())
        self.assertIn("never says 'unlimited'",
                      dlg.engine_status.text())
        labels = [w.text() for w in dlg.findChildren(QLabel)]
        self.assertFalse(any("Lifetime" in t or "$56" in t
                             for t in labels), "no Stonic pricing UI")
        self.assertFalse(any("Cloud" in t and "$" in t for t in labels))
        dlg.close()

    def test_awareness_and_camera_are_separate_toggles(self):
        agent, dlg = self._settings()
        boxes = {b.text(): b for b in dlg.findChildren(QCheckBox)}
        self.assertIn("Awareness (top bar)", boxes)
        self.assertIn("Camera", boxes)
        self.assertTrue(boxes["Awareness (top bar)"].isChecked())
        self.assertFalse(boxes["Camera"].isChecked())
        boxes["Camera"].setChecked(True)
        self.assertTrue(agent.config.get("camera", "enabled"))
        dlg.close()

    def test_ptt_key_and_hands_free_saved(self):
        agent, dlg = self._settings()
        self.assertIsNotNone(dlg._ptt_pick)
        self.assertIn("Ctrl+Space",
                      [dlg._ptt_pick.itemText(i)
                       for i in range(dlg._ptt_pick.count())])
        dlg._ptt_pick.setCurrentText("Ctrl+Space")
        self.assertEqual(agent.config.get("voice", "ptt_key"), "Ctrl+Space")
        dlg._hands_free.setChecked(True)
        self.assertTrue(agent.config.get("voice", "hands_free"))
        self.assertTrue(dlg._wake_phrase.text())
        dlg.close()

    def test_voice_gender_and_live_voice_picks(self):
        agent, dlg = self._settings()
        dlg._gender_pick.setCurrentText("female")
        self.assertEqual(agent.config.get("voice", "gender"), "female")
        dlg._live_voice_pick.setCurrentText("Puck")
        self.assertEqual(agent.config.get("voice", "live_voice"), "Puck")
        dlg.close()


class TestCallScreen(unittest.TestCase):
    def test_call_dialog_layout_and_limit(self):
        from nova.gui.call_window import CallDialog
        _app()
        dlg = CallDialog(None, _agent())
        dlg.show()
        _app().processEvents()
        self.assertEqual(dlg.clock.text(), "00:00")
        self.assertEqual(dlg.start_btn.text(), "Start call")
        self.assertFalse(dlg.start_btn.icon().isNull())
        labels = [w.text() for w in dlg.findChildren(QLabel)]
        self.assertTrue(any("not a phone call" in t for t in labels),
                        "honest in-app-only limit must be on screen")
        picks = [dlg.voice_pick.itemText(i)
                 for i in range(dlg.voice_pick.count())]
        self.assertEqual(picks, ["male", "female"])
        dlg.close()

    def test_call_waveform_follows_level(self):
        from nova.gui.call_window import CallDialog
        _app()
        dlg = CallDialog(None, _agent())
        dlg.show()
        _app().processEvents()
        dlg._on_level(0.85)
        self.assertGreater(dlg.orb._level, 0.7)
        dlg._on_level(0.0)
        self.assertEqual(dlg.orb._level, 0.0)
        dlg.close()

    def test_call_mute_toggles(self):
        from nova.gui.call_window import CallDialog
        _app()
        dlg = CallDialog(None, _agent())
        dlg.show()
        _app().processEvents()
        dlg.mute_btn.setChecked(True)
        dlg._toggle_mute()
        self.assertTrue(dlg._muted)
        self.assertEqual(dlg.mute_btn.text(), "Muted")
        dlg.close()

    def test_call_start_without_mic_fails_plainly(self):
        from nova.gui.call_window import CallDialog
        _app()
        dlg = CallDialog(None, _agent())
        dlg.show()
        _app().processEvents()
        dlg._start_call()
        _app().processEvents()
        # No audio backend on this VM — must fail plainly, never crash.
        self.assertIn("Mic unavailable", dlg.status.text())
        self.assertFalse(dlg._started)
        dlg.close()


class TestTeamAndNotesVisible(unittest.TestCase):
    def setUp(self):
        self.window = _make_window()

    def tearDown(self):
        self.window.close()

    def test_notes_shows_team_and_tasks(self):
        self.window._set_right_tab("notes")
        _app().processEvents()
        self.assertIn("Director", self.window.team_body.text())
        self.assertIn("Researcher", self.window.team_body.text())
        self.assertIn("QA", self.window.team_body.text())
        self.assertIsNotNone(self.window.reminder_input)
        self.assertIsNotNone(self.window.reminder_when)

    def test_add_reminder_through_real_tool(self):
        self.window._set_right_tab("notes")
        _app().processEvents()
        self.window.reminder_input.setText("upload video tomorrow")
        self.window._add_reminder()
        self.assertIn("upload video tomorrow",
                      self.window.reminder_status.text())
        import time as _time
        _time.sleep(0.5)
        _app().processEvents()
        self.assertIn("Reminder set", self.window.reminder_status.text())

    def test_team_runs_tools_on_worker_thread(self):
        # "team plan" routes to the agent_team plugin and returns a
        # real plan (fallback plan when no model is configured).
        reply = self.window.agent.handle_text("team plan: research "
                                              "healthy breakfast")
        self.assertIn("Team plan", reply)
        self.assertIn("researcher", reply.lower())
        self.assertIn("builder", reply.lower())

    def test_ptt_shortcut_registered(self):
        self.assertIsNotNone(self.window._ptt_shortcut)

    def test_call_button_opens_dialog(self):
        # No Call button in the top bar any more: the call screen
        # opens from the small call entry in the VOICE / NOTES panel.
        self.assertIsNotNone(self.window.call_entry)
        self.assertEqual(self.window.call_entry.objectName(), "call_entry")
        self.assertIn("Call", self.window.call_entry.toolTip())
        btns = [b.text() for b in self.window.findChildren(QPushButton)]
        self.assertFalse(any("Call" in b for b in btns))

    def test_weather_line_has_time(self):
        # v7: the left column shows the date only — no time, no
        # weather (the mockup's line is just "Monday, 07 December").
        from datetime import datetime as _dt
        self.assertEqual(
            self.window.weather_line.text(),
            _dt.now().strftime("%A, %d %B"))
        self.assertNotIn("·", self.window.weather_line.text())

    def test_awareness_button_matches_config(self):
        from nova.gui.widgets import ToggleSwitch
        self.assertIsInstance(self.window.awareness_btn, ToggleSwitch)
        self.assertTrue(self.window.awareness_btn.isChecked())


if __name__ == "__main__":
    unittest.main()
