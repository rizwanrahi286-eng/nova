"""Safety Guard tests (Day 5, 2026-12-16) — approval gate, Esc-stop
state, audit timeline, two-tier classifier, agent integration."""

import tempfile
import unittest
from pathlib import Path

from nova.agent import Agent, CAPABILITIES_MESSAGE
from nova.paths import NovaPaths
from nova.plugins import PluginRunner, safety_guard as sg


def make_agent():
    return Agent(paths=NovaPaths(Path(tempfile.mkdtemp())))


class SafetyGuardTest(unittest.TestCase):
    def setUp(self):
        self.agent = make_agent()
        self.sm = self.agent.session_memory()

    def test_classifier_sensitive_en_and_roman_urdu(self):
        cases = {
            "send an email to the client": "send",
            "client ko whatsapp message bhej do": "send",
            "ye file delete kar do": "delete",
            "purani photos hata do": "delete",
            "easypaisa par payment bhej do": "pay",
            "ye software install kar do": "install",
            "computer band kar do": "system",
            "facebook par post lagao": "publish",
        }
        for text, category in cases.items():
            sensitive, found = sg.classify(text)
            self.assertTrue(sensitive, text)
            self.assertEqual(found, category, text)

    def test_classifier_safe_and_questions(self):
        for text in ("aaj focus kya hai", "delete ka matlab kya hai?",
                     "email kaise likhte hain samjhao",
                     "nova check-in", "mujhe chai pasand hai"):
            self.assertEqual(sg.classify(text), (False, ""), text)

    def test_approval_gate_blocks_then_approve_runs(self):
        reply = self.agent.handle_text("client ko email bhej do")
        self.assertIn("sensitive", reply)
        self.assertIn("approve karo", reply)
        self.assertIsNotNone(sg.pending(self.sm))
        reply2 = self.agent.handle_text("approve karo")
        self.assertIn("Approve ho gaya", reply2)
        self.assertIsNone(sg.pending(self.sm))
        # Single-use: second approve has nothing to approve.
        self.assertIn("Koi pending",
                      self.agent.handle_text("approve karo"))

    def test_reject_cancels_pending(self):
        self.agent.handle_text("ye file delete kar do")
        reply = self.agent.handle_text("nahi karo")
        self.assertIn("cancel", reply)
        self.assertIsNone(sg.pending(self.sm))

    def test_stop_and_resume(self):
        self.agent.handle_text("ye file delete kar do")
        reply = self.agent.handle_text("nova stop")
        self.assertIn("STOP", reply)
        self.assertTrue(sg.is_stopped(self.sm))
        self.assertIsNone(sg.pending(self.sm))  # stop clears pending
        reply2 = self.agent.handle_text("nova resume")
        self.assertIn("hazir", reply2)
        self.assertFalse(sg.is_stopped(self.sm))

    def test_audit_timeline_records_and_redacts(self):
        self.agent.handle_text(
            "password: hunter2secret client ko email bhej do")
        self.agent.handle_text("nahi karo")
        entries = sg.timeline(self.sm)
        events = [e["event"] for e in entries]
        self.assertIn("approval_asked", events)
        self.assertIn("rejected", events)
        blob = " ".join(e["detail"] for e in entries)
        self.assertNotIn("hunter2secret", blob)
        text = self.agent.handle_text("nova timeline")
        self.assertIn("Timeline", text)

    def test_mouse_takeover_only_when_armed(self):
        self.assertIsNone(sg.takeover_pause(self.sm))
        sg.begin_session(self.sm)
        self.assertTrue(sg.session_armed(self.sm))
        msg = sg.takeover_pause(self.sm)
        self.assertIn("pause", msg)
        self.assertFalse(sg.session_armed(self.sm))
        sg.end_session(self.sm)

    def test_status_plugin_and_capabilities(self):
        self.assertIn("safety_guard", PluginRunner().names())
        reply = self.agent.handle_text("safety guard status")
        self.assertIn("Safety Guard", reply)
        self.assertIn("Safety Guard", CAPABILITIES_MESSAGE)


if __name__ == "__main__":
    unittest.main()
