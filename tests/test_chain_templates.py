"""Chain Templates tests (Day 10, 2026-12-21) — save with
{variables} + defaults, missing value asks and runs nothing,
run with fresh values still pauses for approval, versioned
re-save, save-last-chain, export/import round-trip, secret
refusal, duplicate guard, agent integration + plugin count."""

import tempfile
import unittest
from pathlib import Path

from nova.agent import Agent
from nova.paths import NovaPaths
from nova.plugins import PluginRunner, computer_control as cc
from nova.plugins import chain_templates as ct

SAVE = ("template banao invoice: note mein '{message}' likho, "
        "calculator par {amount}+{tax} karo, phir mail mein "
        "note aur jawab bhej do")


def make_agent():
    return Agent(paths=NovaPaths(Path(tempfile.mkdtemp())))


class ChainTemplatesTest(unittest.TestCase):
    def setUp(self):
        self.agent = make_agent()
        self.sm = self.agent.session_memory()

    def test_save_list_show_via_agent(self):
        reply = self.agent.handle_text(SAVE)
        self.assertIn("Template 'invoice' save ho gaya (v1)", reply)
        self.assertIn("{message}", reply)
        self.assertIn("invoice (v1, 0 runs)",
                      self.agent.handle_text("templates dikhao"))
        shown = self.agent.handle_text("template invoice dikhao")
        self.assertIn("Variables: message, amount, tax", shown)

    def test_missing_value_asks_and_runs_nothing(self):
        self.agent.handle_text(SAVE)
        reply = self.agent.handle_text(
            "template invoice chalao message=Invoice ready hai")
        self.assertIn("missing hain: amount, tax", reply)
        self.assertIn("guess nahi karunga", reply)
        state = cc.load_state(self.sm)
        self.assertFalse(state.get("mail_sent"))
        self.assertEqual(ct.load_templates(self.sm)[0]["runs"], 0)

    def test_run_with_values_pauses_for_approval(self):
        self.agent.handle_text(SAVE)
        reply = self.agent.handle_text(
            "template invoice chalao message=Invoice ready hai, "
            "amount=100, tax=17")
        self.assertIn("run #1", reply)
        self.assertIn("approval", reply)
        state = cc.load_state(self.sm)
        self.assertIn("Invoice ready hai", state["mail_body"])
        self.assertIn("117", state["mail_body"])
        self.assertFalse(state["mail_sent"])  # template != approval
        self.agent.handle_text("approve karo")
        self.assertTrue(cc.load_state(self.sm)["mail_sent"])

    def test_defaults_and_versioned_resave(self):
        self.agent.handle_text(
            "template banao report: note mein '{title}' likho, "
            "calculator par {total}+{bonus=0} karo, phir mail "
            "mein note aur jawab bhej do")
        reply = self.agent.handle_text(
            "template report chalao title=Weekly report, total=40")
        self.assertIn("run #1", reply)  # bonus default filled
        reply = self.agent.handle_text(
            "template banao report: note mein '{title} v2' "
            "likho, calculator par {total}+1 karo, phir mail "
            "mein note aur jawab bhej do")
        self.assertIn("ab v2", reply)
        self.assertEqual(ct.load_templates(self.sm)[0]["version"], 2)

    def test_save_last_chain_as_template(self):
        self.agent.handle_text(
            "task chain chalao: note mein 'Standup ready hai' "
            "likho, calculator par 5+5 karo, phir mail mein "
            "note aur jawab bhej do")
        reply = self.agent.handle_text(
            "aakhri chain ko template banao naam standup")
        self.assertIn("Template 'standup' save ho gaya", reply)
        self.assertIn("standup", self.agent.handle_text(
            "templates dikhao"))

    def test_export_import_round_trip_and_bad_json(self):
        self.agent.handle_text(SAVE)
        exported = self.agent.handle_text(
            "template invoice export karo")
        payload = exported.splitlines()[-1]
        other = make_agent()
        reply = other.handle_text("template import karo " + payload)
        self.assertIn("Template 'invoice' save ho gaya", reply)
        reply = other.handle_text(
            'template import karo {"hello": 1}')
        self.assertIn("Nova template JSON nahi", reply)

    def test_secret_and_non_chain_refused_delete(self):
        reply = self.agent.handle_text(
            "template banao bad: note mein 'password=abc123' "
            "likho, phir mail mein note bhej do")
        self.assertIn("secret", reply)
        reply = self.agent.handle_text(
            "template banao chhota: note mein 'hi' likho")
        self.assertIn("do demo apps", reply)
        self.assertEqual(ct.load_templates(self.sm), [])
        self.agent.handle_text(SAVE)
        self.assertIn("delete ho gaya", self.agent.handle_text(
            "template invoice delete karo"))
        self.assertEqual(ct.load_templates(self.sm), [])

    def test_duplicate_values_blocked_and_plugin_count(self):
        self.agent.handle_text(SAVE)
        cmd = ("template invoice chalao message=Invoice ready, "
               "amount=10, tax=2")
        self.agent.handle_text(cmd)
        self.agent.handle_text("approve karo")
        reply = self.agent.handle_text(cmd)
        self.assertIn("pehle mukammal", reply)  # no double-send
        self.assertEqual(len(PluginRunner().names()), 19)
        self.assertIn("chain_templates", PluginRunner().names())


if __name__ == "__main__":
    unittest.main()
