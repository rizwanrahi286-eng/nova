"""Nova Front Activation + Background Presence tests (Day 18,
2026-12-29, v0.24.0) — 'Hey Nova' samne laye, X = tray quit nahi,
mid-sentence nova trigger nahi, cooldown, on/off persisted,
honest limits status mein, plugin count 28/57."""

import tempfile
import unittest
from pathlib import Path

from nova.agent import Agent
from nova.paths import NovaPaths
from nova.plugins import BUILTIN_NAMES
from nova.plugins import front_activation as fa


class FrontActivationTest(unittest.TestCase):
    def setUp(self):
        self.agent = Agent(paths=NovaPaths(
            Path(tempfile.mkdtemp())))
        self.sm = self.agent.session_memory()

    def test_default_on_and_tray_on(self):
        self.assertTrue(fa.enabled(self.sm))
        self.assertTrue(fa.tray_on_close(self.sm))

    def test_strong_calls_detected_with_rest(self):
        self.assertEqual(fa.detect_front_call("Hey Nova"),
                         (True, ""))
        self.assertEqual(
            fa.detect_front_call("Hey Nova, youtube kholo"),
            (True, "youtube kholo"))
        self.assertEqual(fa.detect_front_call("Nova samne aao"),
                         (True, ""))
        self.assertEqual(fa.detect_front_call("Nova suno"),
                         (True, ""))

    def test_mid_sentence_nova_never_triggers(self):
        self.assertEqual(
            fa.detect_front_call("mujhe nova acha lagta hai"),
            (False, ""))
        self.assertEqual(
            fa.detect_front_call("Nova ek acha assistant hai"),
            (False, ""))

    def test_cooldown_blocks_repeat(self):
        ok, _ = fa.should_activate("Hey Nova", self.sm,
                                   last_at=100.0, now=101.0)
        self.assertFalse(ok)
        ok, _ = fa.should_activate("Hey Nova", self.sm,
                                   last_at=100.0, now=104.0)
        self.assertTrue(ok)

    def test_off_disables_activation_and_tray(self):
        fa.set_enabled(self.sm, False)
        self.assertFalse(fa.enabled(self.sm))
        self.assertFalse(fa.tray_on_close(self.sm))
        ok, _ = fa.should_activate("Hey Nova", self.sm)
        self.assertFalse(ok)

    def test_tray_off_keeps_activation(self):
        fa.set_tray(self.sm, False)
        self.assertTrue(fa.enabled(self.sm))
        self.assertFalse(fa.tray_on_close(self.sm))

    def test_note_activation_counts(self):
        fa.note_activation(self.sm, source="voice")
        state = fa.note_activation(self.sm, source="tray")
        self.assertEqual(state["activations"], 2)
        self.assertEqual(state["last_source"], "tray")
        self.assertIn("2 dafa samne aayi", fa.status_text(self.sm))

    def test_status_honest_limits(self):
        status = fa.status_text(self.sm)
        self.assertIn("hotword model", status)
        self.assertIn("taskbar flash", status)
        self.assertIn("tray", status)

    def test_agent_commands(self):
        reply = self.agent.handle_text("front activation status")
        self.assertIn("Front Activation: ON", reply)
        reply = self.agent.handle_text("background mode off")
        self.assertIn("OFF", reply)
        self.assertFalse(fa.enabled(self.sm))
        reply = self.agent.handle_text("front activation on")
        self.assertIn("ON", reply)
        self.assertTrue(fa.enabled(self.sm))

    def test_agent_bare_call_answers_and_counts(self):
        reply = self.agent.handle_text("Nova samne aao")
        self.assertIn("Ji, sun raha hoon", reply)
        self.assertIn("samne", reply)
        self.assertIn("1 dafa samne aayi", fa.status_text(self.sm))

    def test_plugin_registered_count(self):
        self.assertIn("front_activation", BUILTIN_NAMES)
        self.assertEqual(len(BUILTIN_NAMES), 35)


if __name__ == "__main__":
    unittest.main()
