"""Event Triggers tests (Day 11, 2026-12-22) — file/folder watch,
baseline no-fire, once-per-change, pause/resume re-baseline,
secret path refused, chain trigger still approval-first, agent
integration + check-in firing."""

import os
import tempfile
import time
import unittest
from pathlib import Path

from nova.agent import Agent
from nova.paths import NovaPaths
from nova.plugins import PluginRunner
from nova.plugins import event_triggers as et


def make_agent():
    return Agent(paths=NovaPaths(Path(tempfile.mkdtemp())))


def bump(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8")
    st = path.stat()
    os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000))


class EventTriggersTest(unittest.TestCase):
    def setUp(self):
        self.agent = make_agent()
        self.sm = self.agent.session_memory()
        self.dir = Path(tempfile.mkdtemp())
        self.file = self.dir / "report.txt"
        self.file.write_text("v1", encoding="utf-8")

    def test_create_and_list_via_agent(self):
        reply = self.agent.handle_text(
            f"trigger banao: jab file '{self.file}' change ho to "
            "reminder report tayyar hai")
        self.assertIn("Trigger #1", reply)
        self.assertIn("baseline", reply)
        reply = self.agent.handle_text("triggers dikhao")
        self.assertIn("#1 [ON] Reminder", reply)

    def test_baseline_no_fire_then_change_fires_once(self):
        et.create_trigger(
            self.sm,
            f"jab file '{self.file}' change ho to reminder dekho")
        self.assertEqual(et.check_triggers(self.sm), "")
        bump(self.file, "v2 longer")
        out = et.check_triggers(self.sm)
        self.assertIn("fire hua", out)
        self.assertIn("change hui: report.txt", out)
        # Same change never fires twice.
        self.assertEqual(et.check_triggers(self.sm), "")

    def test_folder_new_file_fires(self):
        et.create_trigger(
            self.sm,
            f"jab folder '{self.dir}' mein nayi file aaye to "
            "pulse check-in")
        (self.dir / "naya.txt").write_text("x", encoding="utf-8")
        out = et.check_triggers(self.sm)
        self.assertIn("nayi file: naya.txt", out)

    def test_missing_and_secret_paths_refused(self):
        reply = et.create_trigger(
            self.sm, "jab file '/no/such/file.txt' change ho to "
                     "reminder x")
        self.assertIn("mila nahi", reply)
        secret = self.dir / ".env"
        secret.write_text("X=1", encoding="utf-8")
        reply = et.create_trigger(
            self.sm, f"jab file '{secret}' change ho to reminder x")
        self.assertIn("secret", reply)
        self.assertEqual(et.load_triggers(self.sm), [])

    def test_pause_resume_rebaselines_delete(self):
        self.agent.handle_text(
            f"trigger banao: jab file '{self.file}' change ho to "
            "reminder dekho")
        self.assertIn("pause", self.agent.handle_text(
            "trigger 1 pause karo"))
        bump(self.file, "paused change")
        self.assertEqual(et.check_triggers(self.sm), "")
        self.assertIn("resume", self.agent.handle_text(
            "trigger 1 resume karo"))
        # Change made while paused does not fire late.
        self.assertEqual(et.check_triggers(self.sm), "")
        self.assertIn("delete", self.agent.handle_text(
            "trigger 1 delete karo"))
        self.assertEqual(et.load_triggers(self.sm), [])

    def test_chain_trigger_send_still_approval_first(self):
        et.create_trigger(
            self.sm,
            f"jab file '{self.file}' change ho to chain note "
            "mein 'Report ready hai' likho, calculator par 5+5 "
            "karo, phir mail mein note aur jawab bhej do")
        bump(self.file, "v2 longer")
        out = et.check_triggers(self.sm)
        self.assertIn("fire hua", out)
        self.assertIn("approve", out.lower())

    def test_checkin_fires_and_history(self):
        self.agent.handle_text(
            f"trigger banao: jab file '{self.file}' change ho to "
            "reminder report parhni hai")
        bump(self.file, "v2 longer")
        reply = self.agent.handle_text("nova check-in")
        self.assertIn("Trigger #1", reply)
        self.assertIn("fire hua", reply)
        reply = self.agent.handle_text("trigger history")
        self.assertIn("#1 Reminder", reply)

    def test_plugin_registered(self):
        self.assertIn("event_triggers", PluginRunner().names())
        self.assertEqual(len(PluginRunner().names()), 34)


if __name__ == "__main__":
    unittest.main()
