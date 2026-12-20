"""Task Chains tests (Day 8, 2026-12-19) — multi-app chain
note -> calculator -> mail with data carried between apps, approval
pause + checkpoint, duplicate-send guard, cancel, status/history,
generic segments, agent integration."""

import tempfile
import unittest
from pathlib import Path

from nova.agent import Agent, CAPABILITIES_MESSAGE
from nova.paths import NovaPaths
from nova.plugins import PluginRunner, computer_control as cc
from nova.plugins import safety_guard as sg
from nova.plugins import task_chains as tc

CHAIN = ("task chain chalao: note mein 'Invoice ready hai' likho, "
         "calculator par 25+17 karo, phir mail mein note aur jawab "
         "bhej do")


def make_agent():
    return Agent(paths=NovaPaths(Path(tempfile.mkdtemp())))


class TaskChainsTest(unittest.TestCase):
    def setUp(self):
        self.agent = make_agent()
        self.sm = self.agent.session_memory()

    def test_chain_pauses_at_send_with_data_carried(self):
        reply = self.agent.handle_text(CHAIN)
        self.assertIn("Task Chain #1", reply)
        self.assertIn("Notepad → Calculator → Mail", reply)
        self.assertIn("approval", reply)
        state = cc.load_state(self.sm)
        self.assertTrue(state["notepad_saved"])
        self.assertEqual(state["calc_result"], 42)
        # Data flowed between apps: note + calc result in mail body.
        self.assertIn("Invoice ready hai", state["mail_body"])
        self.assertIn("25+17 = 42", state["mail_body"])
        self.assertFalse(state["mail_sent"])
        chains = tc.load_chains(self.sm)
        self.assertEqual(chains[-1]["status"], "paused_approval")
        self.assertEqual(chains[-1]["done_steps"], 8)
        self.assertEqual(chains[-1]["total_steps"], 9)

    def test_approve_completes_chain_checkpoint(self):
        self.agent.handle_text(CHAIN)
        reply = self.agent.handle_text("approve karo")
        self.assertIn("demo email bhej diya", reply)
        self.assertIn("Task Chain #1", reply)
        self.assertIn("mukammal", reply)
        self.assertTrue(cc.load_state(self.sm)["mail_sent"])
        self.assertEqual(tc.load_chains(self.sm)[-1]["status"],
                         "completed")

    def test_duplicate_completed_chain_refused_no_double_send(self):
        self.agent.handle_text(CHAIN)
        self.agent.handle_text("approve karo")
        reply = self.agent.handle_text(CHAIN)
        self.assertIn("do dafa na jaye", reply)
        self.assertEqual(len(tc.load_chains(self.sm)), 1)
        # Explicit 'dobara' is the only way to re-run it.
        reply2 = self.agent.handle_text(CHAIN + " dobara")
        self.assertIn("Task Chain #2", reply2)

    def test_paused_chain_not_restarted_and_reject_cancels(self):
        self.agent.handle_text(CHAIN)
        reply = self.agent.handle_text(CHAIN)
        self.assertIn("approval par ruki hai", reply)
        self.assertEqual(len(tc.load_chains(self.sm)), 1)
        reply2 = self.agent.handle_text("nahi karo")
        self.assertIn("cancel", reply2)
        self.assertFalse(cc.load_state(self.sm)["mail_sent"])
        self.assertEqual(tc.load_chains(self.sm)[-1]["status"],
                         "cancelled")

    def test_draft_chain_without_send_completes_no_approval(self):
        reply = self.agent.handle_text(
            "task chain chalao: note mein 'Kal meeting hai' likho, "
            "phir mail mein note likh do")
        self.assertIn("mukammal", reply)
        state = cc.load_state(self.sm)
        self.assertIn("Kal meeting hai", state["mail_body"])
        self.assertFalse(state["mail_sent"])
        self.assertEqual(tc.load_chains(self.sm)[-1]["status"],
                         "completed")

    def test_status_history_and_audit(self):
        self.assertIn("koi Task Chain nahi",
                      self.agent.handle_text("chain status"))
        self.agent.handle_text(CHAIN)
        status = self.agent.handle_text("chain status")
        self.assertIn("paused_approval", status)
        self.assertIn("8/9", status)
        history = self.agent.handle_text("chain history")
        self.assertIn("#1", history)
        events = [e["event"] for e in sg.timeline(self.sm, 40)]
        self.assertIn("chain_started", events)
        self.assertIn("chain_paused", events)

    def test_single_app_is_not_a_chain(self):
        reply = self.agent.handle_text(
            "task chain chalao: sirf notepad kholo")
        self.assertIn("do apps chahiyein", reply)
        self.assertEqual(tc.load_chains(self.sm), [])

    def test_generic_segments_and_registration(self):
        steps = tc.plan_chain(
            "demo par notepad kholo aur 'hello' likho phir "
            "calculator kholo 6*7")
        self.assertEqual({s["app"] for s in steps},
                         {"notepad", "calculator"})
        self.assertEqual([s["n"] for s in steps],
                         list(range(1, len(steps) + 1)))
        self.assertIn("task_chains", PluginRunner().names())
        self.assertEqual(len(PluginRunner().names()), 18)
        self.assertIn("Task Chains", CAPABILITIES_MESSAGE)


if __name__ == "__main__":
    unittest.main()
