"""Nova Run Report tests (Day 14, 2026-12-25) — aik unified
local report: routines + event triggers + template automations
ke runs, safety approval counts, pending approval, agla
scheduled; aaj/kal/hafta periods, khaali period honest,
catch-up labelled, agent commands EN + Roman Urdu, doosri
history commands hijack nahi, plugin count 24."""

import os
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from nova.agent import Agent
from nova.paths import NovaPaths
from nova.plugins import BUILTIN_NAMES, PluginRunner
from nova.plugins import event_triggers as et
from nova.plugins import routines as rt
from nova.plugins import run_report as rr
from nova.plugins import safety_guard as sg
from nova.plugins import template_automations as ta

NOW = datetime(2026, 12, 25, 12, 0)  # Friday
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


class RunReportTest(unittest.TestCase):
    def setUp(self):
        self.agent = make_agent()
        self.sm = self.agent.session_memory()

    def seed_routine_runs(self, runs):
        """Aik routine bana kar us ke runs record seed karo
        (at, caught_up) pairs — period filter test ke liye."""
        rt.create_routine(
            self.sm, "routine banao: roz subah 9 baje pulse "
                     "check-in", now=NOW - timedelta(days=30))
        routines = rt.load_routines(self.sm)
        routines[0]["runs"] = [
            {"at": at, "slot": at, "caught_up": caught,
             "result": "Pulse check-in"} for at, caught in runs]
        rt._save(self.sm, routines)

    def test_today_report_all_sources_time_order(self):
        # Routine run 09:05, template automation 10:00, trigger
        # fire 11:00 — teeno asal create/run paths se.
        rt.create_routine(
            self.sm, "routine banao: roz subah 9 baje pulse "
                     "check-in", now=NOW.replace(hour=8))
        rt.run_now(self.sm, "routine 1 chalao",
                   now=NOW.replace(hour=9, minute=5))
        self.agent.handle_text(SAVE)
        ta.create_automation(self.sm, SCHEDULE,
                             now=NOW.replace(hour=8))
        ta.run_now(self.sm, "template automation 1 chalao",
                   now=NOW.replace(hour=10))
        watched = Path(tempfile.mkdtemp()) / "orders.txt"
        watched.write_text("v1", encoding="utf-8")
        et.create_trigger(
            self.sm, f"trigger banao: jab file '{watched}' change "
                     "ho to reminder orders update hue",
            now=NOW.replace(hour=8))
        bump(watched, "v2 longer")
        et.check_triggers(self.sm, now=NOW.replace(hour=11))

        reply = rr.report_text(self.sm, "today", now=NOW)
        self.assertIn("Nova Run Report — aaj (25 Dec 2026)", reply)
        self.assertIn("total runs 3 (routines 1, triggers 1, "
                      "template automations 1)", reply)
        self.assertIn("catch-up 0", reply)
        # Template chain ka Send approval par ruka — audit se gina.
        self.assertIn("approval par ruke 1", reply)
        self.assertIn("Routine #1", reply)
        self.assertIn("Template automation #1 'invoice'", reply)
        self.assertIn("Trigger #1", reply)
        self.assertIn("fire hua", reply)
        # Time order: 09:05 < 10:00 < 11:00.
        self.assertLess(reply.index("09:05"), reply.index("10:00"))
        self.assertLess(reply.index("10:00"), reply.index("11:00"))
        # Agla scheduled asal next-run se; event watch alag count.
        self.assertIn("Agla scheduled:", reply)
        self.assertIn("Sat 26 Dec 09:00", reply)
        self.assertIn("Event watch active: 1", reply)

    def test_yesterday_and_week_period_filter(self):
        self.seed_routine_runs([
            ("2026-12-25 09:00", False),   # aaj
            ("2026-12-24 09:00", True),    # kal, catch-up
            ("2026-12-22 09:00", False),   # hafta ke andar
            ("2026-12-10 09:00", False),   # hafta se bahar
        ])
        today = rr.report_text(self.sm, "today", now=NOW)
        self.assertIn("total runs 1", today)
        self.assertIn("25 Dec 09:00", today)
        self.assertNotIn("24 Dec", today)
        yesterday = rr.report_text(self.sm, "yesterday", now=NOW)
        self.assertIn("— kal (24 Dec 2026)", yesterday)
        self.assertIn("total runs 1", yesterday)
        self.assertIn("(catch-up)", yesterday)
        week = rr.report_text(self.sm, "week", now=NOW)
        self.assertIn("hafta — aakhri 7 din", week)
        self.assertIn("total runs 3", week)
        self.assertIn("catch-up 1", week)
        self.assertNotIn("10 Dec", week)

    def test_empty_period_honest_with_active_count(self):
        reply = rr.report_text(self.sm, "today", now=NOW)
        self.assertIn("total runs 0", reply)
        self.assertIn("is period mein koi run record nahi",
                      reply.lower())
        self.assertIn("Active automations abhi 0 hain", reply)
        self.assertIn("koi schedule active nahi", reply)
        # Active routine ho lekin run na ho — count + agla waqt
        # sach sach, run invent nahi hota.
        rt.create_routine(
            self.sm, "routine banao: roz subah 9 baje pulse "
                     "check-in", now=NOW.replace(hour=8))
        reply = rr.report_text(self.sm, "today", now=NOW)
        self.assertIn("koi run record nahi", reply)
        self.assertIn("Active automations abhi 1 hain", reply)
        self.assertIn("Sat 26 Dec 09:00", reply)

    def test_pending_approval_shown_redacted(self):
        sg.request_approval(self.sm, "mail bhej do password=abc12345",
                            "send", now=NOW.replace(hour=11))
        reply = rr.report_text(self.sm, "today", now=NOW)
        self.assertIn("Approval pending hai", reply)
        self.assertIn("approve karo", reply)
        self.assertNotIn("abc12345", reply)  # secret kabhi nahi
        self.assertIn("approval par ruke 1", reply)

    def test_approval_counts_from_audit(self):
        for event, hour in (("approval_asked", 9),
                            ("approval_asked", 10),
                            ("approved", 10), ("rejected", 11),
                            ("stopped", 11)):
            sg.audit(self.sm, event, "test",
                     now=NOW.replace(hour=hour))
        sg.audit(self.sm, "approval_asked", "kal wala",
                 now=NOW - timedelta(days=1))
        reply = rr.report_text(self.sm, "today", now=NOW)
        self.assertIn("approval par ruke 2 (approve 1, "
                      "reject 1) · stop 1", reply)

    def test_catchup_labelled_and_counted(self):
        rt.create_routine(
            self.sm, "routine banao: roz subah 9 baje pulse "
                     "check-in", now=datetime(2026, 12, 24, 8, 0))
        out = rt.run_due(self.sm, now=datetime(2026, 12, 24, 11, 0))
        self.assertIn("catch-up", out)
        reply = rr.report_text(
            self.sm, "today", now=datetime(2026, 12, 24, 12, 0))
        self.assertIn("total runs 1", reply)
        self.assertIn("catch-up 1", reply)
        self.assertIn("(catch-up)", reply)

    def test_agent_commands_english_and_roman_urdu(self):
        self.agent.handle_text(
            "routine banao: roz subah 9 baje pulse check-in")
        self.agent.handle_text("routine 1 chalao")
        for command in ("nova report", "aaj ki report",
                        "run report", "report dikhao",
                        "today report"):
            reply = self.agent.handle_text(command)
            self.assertIn("Nova Run Report — aaj", reply, command)
            self.assertIn("total runs 1", reply, command)
        self.assertIn("Nova Run Report — kal",
                      self.agent.handle_text("kal ki report"))
        self.assertIn("Nova Run Report — kal",
                      self.agent.handle_text("yesterday report"))
        for command in ("haftay ki report", "weekly report"):
            reply = self.agent.handle_text(command)
            self.assertIn("hafta — aakhri 7 din", reply, command)
            self.assertIn("total runs 1", reply, command)

    def test_other_history_commands_not_hijacked(self):
        self.agent.handle_text(
            "routine banao: roz subah 9 baje pulse check-in")
        self.agent.handle_text("routine 1 chalao")
        self.assertIn("Routine history",
                      self.agent.handle_text("routine history"))
        self.assertIn("Nova Timeline",
                      self.agent.handle_text("nova timeline"))
        self.assertIn("Template automation history",
                      self.agent.handle_text(
                          "template automations history"))
        # 'report' sirf payload ho to woh command apni jagah:
        reply = self.agent.handle_text(
            "routine banao: har jumma shaam 7 baje reminder "
            "weekly report bhejni hai")
        self.assertIn("Routine #2 ban gayi", reply)
        reply = self.agent.handle_text(
            "template report roz subah 9 baje chalao message=Hi")
        self.assertIn("Template 'report' nahi mila", reply)

    def test_rows_capped_with_plus_n_more(self):
        self.seed_routine_runs([
            (f"2026-12-25 {hour:02d}:00", False)
            for hour in range(12)])
        reply = rr.report_text(self.sm, "today", now=NOW)
        self.assertIn("total runs 12", reply)
        self.assertEqual(reply.count("⏰"), 10)
        self.assertIn("+2 aur runs", reply)

    def test_plugin_contract_and_period_parse(self):
        self.assertEqual(rr.parse_period("kal ki report"),
                         "yesterday")
        self.assertEqual(rr.parse_period("weekly report"), "week")
        self.assertEqual(rr.parse_period("nova report"), "today")
        self.assertEqual(rr.parse_period("kal ki report", "week"),
                         "week")
        self.assertTrue(rr.looks_like_report("report dikhao"))
        self.assertFalse(rr.looks_like_report("routine history"))
        self.assertFalse(rr.looks_like_report(
            "routine banao: reminder weekly report"))
        self.assertIn("hafta", rr.run({"action": "week"},
                                      session_memory=self.sm))
        self.assertIn("Report action bataein",
                      rr.run({"action": "bogus"},
                             session_memory=self.sm))

    def test_plugin_count_24(self):
        self.assertEqual(len(PluginRunner().names()), 33)
        self.assertIn("run_report", PluginRunner().names())
        self.assertIn("run_report", BUILTIN_NAMES)


if __name__ == "__main__":
    unittest.main()
