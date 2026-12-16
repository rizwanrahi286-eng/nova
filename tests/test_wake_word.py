"""Day 4 (2026-12-15): Wake Word + Quiet Mode — 'Hey Nova'."""

import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from nova.agent import Agent
from nova.core.tasks import TaskStore
from nova.paths import NovaPaths
from nova.plugins import wake_word


class WakeWordTest(unittest.TestCase):
    def setUp(self):
        self.agent = Agent(paths=NovaPaths(Path(tempfile.mkdtemp())))
        self.sm = self.agent.session_memory()

    def test_detect_strong_phrases_only(self):
        self.assertEqual(wake_word.detect("Hey Nova"), (True, ""))
        self.assertEqual(
            wake_word.detect("Hey Nova, aaj focus kya hai"),
            (True, "aaj focus kya hai"))
        self.assertEqual(wake_word.detect("Nova suno"), (True, ""))
        self.assertEqual(
            wake_word.detect("Nova, pulse check karo"),
            (True, "pulse check karo"))
        # False-positive guard: mid-sentence / subject 'nova'.
        self.assertFalse(wake_word.detect("mujhe Nova pasand hai")[0])
        self.assertFalse(
            wake_word.detect("Nova ek acha assistant hai")[0])
        # Existing Day-3 intent must not be swallowed as a wake.
        self.assertFalse(wake_word.detect("Nova check-in")[0])

    def test_bare_wake_answers_with_checkin(self):
        tasks = TaskStore(self.agent.paths.tasks_file)
        tasks.add("Client ko invoice bhejna",
                  due=(datetime.now() - timedelta(days=1))
                  .strftime("%Y-%m-%d"))
        reply = self.agent.handle_text("Hey Nova")
        self.assertIn("Ji, sun raha hoon", reply)
        self.assertIn("Client ko invoice bhejna", reply)
        status = wake_word.status_text(self.sm)
        self.assertIn("1 dafa bulaya", status)

    def test_one_breath_command_runs_rest(self):
        reply = self.agent.handle_text("Hey Nova, aaj focus kya hai")
        self.assertTrue(reply)
        self.assertNotIn("Ji, sun raha hoon", reply)
        reply = self.agent.handle_text(
            "Nova suno, mere baare mein kya yaad hai")
        self.assertTrue(reply)

    def test_quiet_mode_voice_gate_typed_always_works(self):
        self.assertFalse(wake_word.quiet_mode(self.sm))
        out = self.agent.handle_text("quiet mode on")
        self.assertIn("Quiet Mode ON", out)
        self.assertTrue(wake_word.quiet_mode(self.sm))
        # Voice without wake: silently ignored.
        self.assertEqual(
            self.agent.handle_text("aaj focus kya hai",
                                   source="voice"), "")
        # Voice with wake: answered.
        reply = self.agent.handle_text("Hey Nova, aaj focus kya hai",
                                       source="voice")
        self.assertTrue(reply)
        # Typed chat always works, even in quiet mode.
        self.assertTrue(self.agent.handle_text("aaj focus kya hai"))
        # Wake + off restores always-listening.
        out = self.agent.handle_text("Hey Nova quiet mode off",
                                     source="voice")
        self.assertIn("Quiet Mode OFF", out)
        self.assertFalse(wake_word.quiet_mode(self.sm))
        self.assertTrue(self.agent.handle_text(
            "aaj focus kya hai", source="voice"))

    def test_status_and_plugin_registered(self):
        self.assertIn("wake_word", self.agent.plugins.names())
        out = self.agent.plugins.run(
            "wake_word", {"action": "status"}, session_memory=self.sm)
        self.assertIn("Wake Word", out)
        self.assertIn("OFF", out)
        out = self.agent.handle_text("wake word status")
        self.assertIn("Wake Word", out)

    def test_capabilities_mention_wake_word(self):
        from nova.agent import CAPABILITIES_MESSAGE
        self.assertIn("Wake Word", CAPABILITIES_MESSAGE)
        self.assertIn("Hey Nova", CAPABILITIES_MESSAGE)


if __name__ == "__main__":
    unittest.main()
