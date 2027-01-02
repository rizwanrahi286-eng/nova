"""Template Automations tests (Day 13, 2026-12-24) — saved
template on schedule + file/folder event, values captured at
create time (missing/secret/unknown refused, nothing created),
slot guard no double-run, missed-slot catch-up once, event
baseline + once-per-change, pause/resume, Send still approval-
first, list/delete/history, agent integration + plugin count."""

import os
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from nova.agent import Agent
from nova.paths import NovaPaths
from nova.plugins import PluginRunner, computer_control as cc
from nova.plugins import template_automations as ta

SAVE = ("template banao invoice: note mein '{message}' likho, "
        "calculator par {amount}+{tax} karo, phir mail mein "
        "note aur jawab bhej do")
SCHEDULE = ("template invoice roz subah 9 baje chalao "
            "message=Assalamualaikum, amount=100, tax=17")


def make_agent():
    return Agent(paths=NovaPaths(Path(tempfile.mkdtemp())))


def bump(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8")
    st = path.stat()
    os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000))


class TemplateAutomationsTest(unittest.TestCase):
    def setUp(self):
        self.agent = make_agent()
        self.sm = self.agent.session_memory()
        self.agent.handle_text(SAVE)
        self.dir = Path(tempfile.mkdtemp())
        self.file = self.dir / "orders.txt"
        self.file.write_text("v1", encoding="utf-8")

    def test_schedule_create_list_and_due_run(self):
        reply = ta.create_automation(
            self.sm, SCHEDULE, now=datetime(2026, 12, 24, 8, 0))
        self.assertIn("Template automation #1 ban gayi", reply)
        self.assertIn("roz 09:00", reply)
        self.assertIn("approval ko bypass nahi", reply)
        self.assertIn("#1 [ON] template 'invoice'",
                      self.agent.handle_text(
                          "template automations dikhao"))
        # Before the slot: nothing due.
        self.assertEqual(ta.run_due(
            self.sm, now=datetime(2026, 12, 24, 8, 30)), "")
        # At the slot the captured values run the real template.
        out = ta.run_due(self.sm, now=datetime(2026, 12, 24, 9, 5))
        self.assertIn("Template automation #1", out)
        self.assertIn("Assalamualaikum", out)
        self.assertIn("117", out)
        state = cc.load_state(self.sm)
        self.assertFalse(state["mail_sent"])  # schedule != approval

    def test_english_schedule_command_via_agent(self):
        reply = self.agent.handle_text(
            "schedule template invoice daily 9am with "
            "message=Hello, amount=10, tax=2")
        self.assertIn("Template automation #1 ban gayi", reply)
        self.assertIn("roz 09:00", reply)

    def test_missing_value_refused_nothing_created(self):
        reply = self.agent.handle_text(
            "template invoice roz subah 9 baje chalao "
            "message=Assalamualaikum")
        self.assertIn("amount, tax", reply)
        self.assertIn("guess", reply)
        self.assertIn("NAHI bani", reply)
        self.assertEqual(ta.load_automations(self.sm), [])

    def test_unknown_template_refused_nothing_scheduled(self):
        reply = self.agent.handle_text(
            "template ghost roz subah 9 baje chalao message=Hi")
        self.assertIn("Template 'ghost' nahi mila", reply)
        self.assertIn("kuch schedule nahi", reply)
        self.assertEqual(ta.load_automations(self.sm), [])

    def test_secret_value_refused_nothing_created(self):
        reply = self.agent.handle_text(
            "template invoice roz subah 9 baje chalao "
            "message=password=abc123, amount=100, tax=17")
        self.assertIn("secret", reply)
        self.assertEqual(ta.load_automations(self.sm), [])
        reply = self.agent.handle_text(
            "template invoice roz subah 9 baje chalao "
            "message=Hi, amount=100, tax=17, api_key=xyz")
        self.assertIn("secret", reply)
        self.assertEqual(ta.load_automations(self.sm), [])

    def test_slot_guard_catchup_once_no_double(self):
        ta.create_automation(self.sm, SCHEDULE,
                             now=datetime(2026, 12, 24, 8, 0))
        # Nova opened late: missed slot catch-up, labelled, once.
        out = ta.run_due(self.sm, now=datetime(2026, 12, 24, 11, 0))
        self.assertIn("catch-up", out)
        self.agent.handle_text("approve karo")
        self.assertTrue(cc.load_state(self.sm)["mail_sent"])
        # Same slot never runs twice.
        self.assertEqual(ta.run_due(
            self.sm, now=datetime(2026, 12, 24, 12, 0)), "")
        # Next day's slot is a legit new run of the same values.
        out = ta.run_due(self.sm, now=datetime(2026, 12, 25, 9, 5))
        self.assertIn("Template automation #1", out)
        self.assertNotIn("catch-up", out)

    def test_event_trigger_baseline_then_fire_once(self):
        reply = self.agent.handle_text(
            f"template invoice jab file '{self.file}' change ho "
            "to chalao message=Naya order, amount=50, tax=5")
        self.assertIn("Template automation #1 ban gayi", reply)
        # Baseline: what already exists never fires.
        self.assertEqual(ta.check_events(self.sm), "")
        bump(self.file, "v2 longer")
        out = ta.check_events(self.sm)
        self.assertIn("fire hui", out)
        self.assertIn("change hui: orders.txt", out)
        self.assertIn("Naya order", out)
        # Same change never fires twice.
        self.assertEqual(ta.check_events(self.sm), "")

    def test_folder_new_file_and_secret_path_refused(self):
        reply = self.agent.handle_text(
            f"template invoice jab folder '{self.dir}' mein nayi "
            "file aaye to chalao message=Hi, amount=1, tax=1")
        self.assertIn("ban gayi", reply)
        (self.dir / "naya.txt").write_text("x", encoding="utf-8")
        self.assertIn("nayi file: naya.txt",
                      ta.check_events(self.sm))
        secret = self.dir / ".env"
        secret.write_text("X=1", encoding="utf-8")
        reply = ta.create_automation(
            self.sm,
            f"template invoice jab file '{secret}' change ho to "
            "chalao message=Hi, amount=1, tax=1")
        self.assertIn("secret", reply)
        self.assertEqual(len(ta.load_automations(self.sm)), 1)

    def test_pause_resume_schedule_and_event(self):
        ta.create_automation(self.sm, SCHEDULE,
                             now=datetime(2026, 12, 24, 8, 0))
        self.assertIn("pause", self.agent.handle_text(
            "template automation 1 pause karo"))
        self.assertEqual(ta.run_due(
            self.sm, now=datetime(2026, 12, 24, 11, 0)), "")
        self.assertIn("resume", self.agent.handle_text(
            "template automation 1 resume karo"))
        # Event: change while paused does not fire late on resume.
        self.agent.handle_text(
            f"template invoice jab file '{self.file}' change ho "
            "to chalao message=Hi, amount=1, tax=1")
        self.agent.handle_text("template automation 2 pause karo")
        bump(self.file, "paused change")
        self.assertEqual(ta.check_events(self.sm), "")
        self.agent.handle_text("template automation 2 resume karo")
        self.assertEqual(ta.check_events(self.sm), "")

    def test_run_now_send_still_pauses_for_approval(self):
        self.agent.handle_text(SCHEDULE)
        reply = self.agent.handle_text("template automation 1 chalao")
        self.assertIn("Template automation #1", reply)
        self.assertIn("approval", reply)
        state = cc.load_state(self.sm)
        self.assertIn("Assalamualaikum", state["mail_body"])
        self.assertFalse(state["mail_sent"])  # automation != approval
        self.agent.handle_text("approve karo")
        self.assertTrue(cc.load_state(self.sm)["mail_sent"])
        # Manual re-run of identical values hits the duplicate guard.
        reply = self.agent.handle_text("template automation 1 chalao")
        self.assertIn("pehle mukammal", reply)

    def test_default_value_and_list_delete_history(self):
        self.agent.handle_text(
            "template banao report: note mein '{title}' likho, "
            "calculator par {total}+{bonus=0} karo, phir mail "
            "mein note aur jawab bhej do")
        # bonus has a default: not required at create time.
        reply = self.agent.handle_text(
            "template report roz subah 8 baje chalao "
            "title=Weekly report, total=40")
        self.assertIn("ban gayi", reply)
        self.agent.handle_text("template automation 1 chalao")
        self.assertIn("template 'report'",
                      self.agent.handle_text(
                          "template automations history"))
        self.assertIn("delete ho gayi", self.agent.handle_text(
            "template automation 1 delete karo"))
        self.assertEqual(ta.load_automations(self.sm), [])

    def test_direct_template_run_not_hijacked_and_count(self):
        # Plain immediate run still goes to Chain Templates.
        reply = self.agent.handle_text(
            "template invoice chalao message=Direct, amount=5, "
            "tax=1")
        self.assertIn("Template 'invoice' v1 (run #1)", reply)
        self.assertEqual(ta.load_automations(self.sm), [])
        self.assertEqual(len(PluginRunner().names()), 35)
        self.assertIn("template_automations",
                      PluginRunner().names())


if __name__ == "__main__":
    unittest.main()
