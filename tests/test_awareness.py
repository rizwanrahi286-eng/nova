"""Awareness real engine tests (2026-12-21)."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from nova.agent import Agent
from nova.awareness import AwarenessEngine
from nova.paths import NovaPaths


class EngineTest(unittest.TestCase):
    def test_suggests_on_stuck_and_throttles(self):
        e = AwarenessEngine(enabled=True, cooldown=600)
        sug = e.observe("chat", "main atak gaya hun, samajh nahi aa raha",
                        now=1000)
        self.assertIsNotNone(sug)
        self.assertEqual(sug.kind, "stuck")
        self.assertTrue(sug.strong)
        again = e.observe("chat", "phir atak gaya", now=1100)
        self.assertIsNone(again)  # cooldown, no spam

    def test_off_is_privacy_and_clears(self):
        e = AwarenessEngine(enabled=True)
        e.observe("chat", "python code error hai", now=1000)
        self.assertGreater(e.snapshot()["events"], 0)
        msg = e.set_enabled(False)
        self.assertIn("privacy", msg.lower())
        self.assertEqual(e.snapshot()["events"], 0)
        self.assertEqual(e.snapshot()["suggestions"], [])
        self.assertIsNone(e.observe("chat", "error phir", now=2000))
        self.assertEqual(e.snapshot()["events"], 0)  # records nothing
        self.assertIsNone(e.check_now(lambda: "VS Code - python",
                                      now=2000))

    def test_window_title_context_and_secret_redaction(self):
        e = AwarenessEngine(enabled=True)
        sug = e.check_now(lambda: "Visual Studio Code - main.py python",
                          now=1000)
        self.assertIsNotNone(sug)
        self.assertEqual(sug.kind, "coding")
        e.observe("chat", "password: hunter2", now=2000)
        stored = " ".join(ev["text"] for ev in e._events)
        self.assertNotIn("hunter2", stored)


class AgentTest(unittest.TestCase):
    def setUp(self):
        self.agent = Agent(paths=NovaPaths(Path(tempfile.mkdtemp())))

    def test_commands_on_off_status(self):
        self.assertIn("OFF", self.agent.handle_text("awareness off"))
        self.assertFalse(self.agent.awareness.enabled)
        self.assertIn("privacy", self.agent.handle_text(
            "awareness status").lower())
        self.assertIn("ON", self.agent.handle_text("awareness on"))
        self.assertTrue(self.agent.awareness.enabled)
        self.assertTrue(self.agent.config.get(
            "awareness", "enabled", default=False))

    def test_strong_suggestion_appended_and_off_silent(self):
        self.agent.set_awareness(True)
        reply = self.agent.handle_text(
            "mera code error de raha hai, atak gaya hun")
        self.assertIn("Awareness", reply)
        self.agent.set_awareness(False)
        events = self.agent.awareness.snapshot()["events"]
        self.agent.handle_text("phir error atak gaya")
        self.assertEqual(
            self.agent.awareness.snapshot()["events"], events)

    def test_plugin_registered(self):
        self.assertIn("awareness", self.agent.plugins.names())
        out = self.agent.plugins.run(
            "awareness", {"action": "status"},
            session_memory=self.agent.session_memory())
        self.assertIn("Awareness", out)


if __name__ == "__main__":
    unittest.main()
