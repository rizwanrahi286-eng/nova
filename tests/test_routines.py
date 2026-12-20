"""Routines tests (Day 9, 2026-12-20) — plain-words schedules
(EN + Roman Urdu), due engine, missed-slot catch-up once, slot
guard no double-run, run-now test, pause/resume/delete, chain
routine still pauses for approval, agent integration."""

import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from nova.agent import Agent
from nova.paths import NovaPaths
from nova.plugins import PluginRunner, computer_control as cc
from nova.plugins import routines as rt

CHAIN_ROUTINE = ("routine banao: weekdays 8:30 chain note mein "
                 "'Standup ready hai' likho, calculator par 5+5 "
                 "karo, phir mail mein note aur jawab bhej do")


def make_agent():
    return Agent(paths=NovaPaths(Path(tempfile.mkdtemp())))


class RoutinesTest(unittest.TestCase):
    def setUp(self):
        self.agent = make_agent()
        self.sm = self.agent.session_memory()

    def test_parse_schedules_roman_urdu_and_english(self):
        sch = rt.parse_schedule("roz subah 9 baje pulse")
        self.assertEqual((sch["kind"], sch["hour"]), ("daily", 9))
        sch = rt.parse_schedule("har jumma shaam 7 baje reminder")
        self.assertEqual((sch["kind"], sch["weekday"], sch["hour"]),
                         ("weekly", 4, 19))
        sch = rt.parse_schedule("weekdays 8:30 chain")
        self.assertEqual((sch["kind"], sch["minute"]),
                         ("weekdays", 30))
        sch = rt.parse_schedule("daily at 21:00 pulse")
        self.assertEqual(sch["hour"], 21)
        # Calc numbers are not a time; no time -> no guess.
        self.assertIsNone(rt.parse_schedule("calculator par 25+17"))
        self.assertIsNone(rt.parse_schedule("roz pulse check-in"))

    def test_create_and_list_via_agent(self):
        reply = self.agent.handle_text(
            "routine banao: roz subah 9 baje pulse check-in")
        self.assertIn("Routine #1", reply)
        self.assertIn("roz 09:00", reply)
        reply = self.agent.handle_text("routines dikhao")
        self.assertIn("#1 [ON] Pulse check-in", reply)

    def test_create_without_time_refused_plainly(self):
        reply = self.agent.handle_text(
            "routine banao: roz pulse check-in")
        self.assertIn("waqt clear nahi", reply)
        self.assertEqual(rt.load_routines(self.sm), [])

    def test_due_runs_once_catchup_no_double(self):
        rt.create_routine(self.sm, "roz subah 9 baje pulse check-in",
                          now=datetime(2026, 12, 20, 8, 0))
        # Before slot: nothing due.
        self.assertEqual(rt.run_due(
            self.sm, now=datetime(2026, 12, 20, 8, 30)), "")
        # Nova opened late: missed slot catch-up, labelled.
        out = rt.run_due(self.sm, now=datetime(2026, 12, 20, 11, 0))
        self.assertIn("catch-up", out)
        self.assertIn("Routine #1", out)
        # Same slot never runs twice.
        self.assertEqual(rt.run_due(
            self.sm, now=datetime(2026, 12, 20, 12, 0)), "")
        # Next day slot runs again.
        out = rt.run_due(self.sm, now=datetime(2026, 12, 21, 9, 5))
        self.assertIn("Routine #1", out)
        self.assertNotIn("catch-up", out)

    def test_created_after_slot_waits_for_next(self):
        rt.create_routine(self.sm, "roz subah 9 baje pulse check-in",
                          now=datetime(2026, 12, 20, 10, 0))
        self.assertEqual(rt.run_due(
            self.sm, now=datetime(2026, 12, 20, 10, 30)), "")

    def test_run_now_pause_resume_delete(self):
        self.agent.handle_text(
            "routine banao: roz subah 9 baje pulse check-in")
        reply = self.agent.handle_text("routine 1 chalao")
        self.assertIn("Routine #1", reply)
        self.assertIn("pause", self.agent.handle_text(
            "routine 1 pause karo"))
        self.assertIn("[PAUSED]", self.agent.handle_text(
            "routines dikhao"))
        self.assertIn("resume", self.agent.handle_text(
            "routine 1 resume karo"))
        self.assertIn("delete", self.agent.handle_text(
            "routine 1 delete karo"))
        self.assertEqual(rt.load_routines(self.sm), [])

    def test_chain_routine_still_pauses_for_approval(self):
        reply = self.agent.handle_text(CHAIN_ROUTINE)
        self.assertIn("Routine #1", reply)
        self.assertIn("approval ko bypass nahi", reply)
        reply = self.agent.handle_text("routine 1 chalao")
        self.assertIn("approval", reply)
        state = cc.load_state(self.sm)
        self.assertIn("Standup ready hai", state["mail_body"])
        self.assertFalse(state["mail_sent"])  # schedule != approval
        reply = self.agent.handle_text("approve karo")
        self.assertTrue(cc.load_state(self.sm)["mail_sent"])

    def test_history_and_plugin_count(self):
        self.agent.handle_text(
            "routine banao: roz subah 9 baje pulse check-in")
        self.agent.handle_text("routine 1 chalao")
        reply = self.agent.handle_text("routine history")
        self.assertIn("Pulse check-in", reply)
        self.assertEqual(len(PluginRunner().names()), 18)
        self.assertIn("routines", PluginRunner().names())


if __name__ == "__main__":
    unittest.main()
