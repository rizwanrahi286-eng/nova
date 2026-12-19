"""Computer Control tests (Day 6, 2026-12-17) — demo desktop
plan/annotate/click/type/verify, sensitive-step approval pause +
resume/cancel, stop gate, audit timeline, agent integration."""

import tempfile
import unittest
from pathlib import Path

from nova.agent import Agent, CAPABILITIES_MESSAGE
from nova.paths import NovaPaths
from nova.plugins import PluginRunner, computer_control as cc
from nova.plugins import safety_guard as sg


def make_agent():
    return Agent(paths=NovaPaths(Path(tempfile.mkdtemp())))


class ComputerControlTest(unittest.TestCase):
    def setUp(self):
        self.agent = make_agent()
        self.sm = self.agent.session_memory()

    def test_demo_tour_annotates_and_verifies(self):
        reply = self.agent.handle_text("demo desktop kholo")
        self.assertIn("Step 1", reply)
        self.assertIn("annotation @", reply)
        self.assertIn("mukammal", reply)
        state = cc.load_state(self.sm)
        self.assertEqual(state["open_app"], "notepad")
        self.assertTrue(state["notepad_saved"])
        self.assertEqual(len(state["last_annotations"]), 3)
        for ann in state["last_annotations"]:
            self.assertEqual(len(ann["rect"]), 4)
            self.assertEqual(ann["screen"], [960, 540])

    def test_notepad_type_and_calculator(self):
        reply = self.agent.handle_text(
            "demo par notepad kholo aur 'hello nova' likho")
        self.assertIn("hello nova", reply)
        self.assertEqual(cc.load_state(self.sm)["notepad_text"],
                         "hello nova")
        reply2 = self.agent.handle_text(
            "demo par calculator kholo 25+17")
        self.assertIn("42", reply2)
        self.assertEqual(cc.load_state(self.sm)["calc_result"], 42)

    def test_sensitive_send_pauses_then_approve_resumes(self):
        reply = self.agent.handle_text(
            "demo par mail kholo aur invoice bhej do")
        self.assertIn("approval", reply)
        self.assertFalse(cc.load_state(self.sm)["mail_sent"])
        self.assertTrue(cc.has_pending_plan(self.sm))
        reply2 = self.agent.handle_text("approve karo")
        self.assertIn("demo email bhej diya", reply2)
        self.assertTrue(cc.load_state(self.sm)["mail_sent"])
        self.assertFalse(cc.has_pending_plan(self.sm))

    def test_sensitive_delete_reject_cancels(self):
        reply = self.agent.handle_text(
            "demo par files kholo aur purani file delete kar do")
        self.assertIn("approval", reply)
        self.assertFalse(cc.load_state(self.sm)["file_deleted"])
        reply2 = self.agent.handle_text("nahi karo")
        self.assertIn("cancel", reply2)
        self.assertFalse(cc.load_state(self.sm)["file_deleted"])
        self.assertFalse(cc.has_pending_plan(self.sm))

    def test_stop_blocks_demo_until_resume(self):
        self.agent.handle_text("nova stop")
        reply = self.agent.handle_text("demo desktop kholo")
        self.assertIn("STOP", reply)
        self.assertIsNone(cc.load_state(self.sm)["open_app"])
        self.agent.handle_text("nova resume")
        reply2 = self.agent.handle_text("demo desktop kholo")
        self.assertIn("mukammal", reply2)

    def test_audit_timeline_records_demo_steps(self):
        self.agent.handle_text("demo par calculator kholo 6*7")
        events = [e["event"] for e in sg.timeline(self.sm, 30)]
        self.assertIn("demo_step", events)
        self.assertIn("session_armed", events)
        self.assertIn("session_ended", events)
        self.assertIn("demo step",
                      self.agent.handle_text("nova timeline"))

    def test_screen_status_and_browser(self):
        self.agent.handle_text("demo par browser kholo weblitex.com")
        state = cc.load_state(self.sm)
        self.assertTrue(state["browser_opened"])
        self.assertEqual(state["browser_url"], "weblitex.com")
        screen = self.agent.handle_text("demo screen dikhao")
        self.assertIn("Demo desktop screen", screen)
        self.assertIn("annotations", screen)
        status = self.agent.handle_text("computer control status")
        self.assertIn("DEMO desktop mode", status)

    def test_plugin_registered_and_capabilities(self):
        self.assertIn("computer_control", PluginRunner().names())
        self.assertEqual(len(PluginRunner().names()), 17)
        self.assertIn("Computer Control", CAPABILITIES_MESSAGE)


if __name__ == "__main__":
    unittest.main()
