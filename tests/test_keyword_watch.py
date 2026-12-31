"""Nova Keyword Watch tests (Day 15, 2026-12-26) — file ke
andar naya keyword occurrence fire kare: baseline purane par
khamosh, naya aik dafa, count ghatne par re-baseline, secret
path / bari / binary file refused, content kabhi save nahi,
chain Send approval-first, check-in integration, run report
mein fire, agent commands EN + Roman Urdu, plugin count 25."""

import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from nova.agent import Agent
from nova.paths import NovaPaths
from nova.plugins import BUILTIN_NAMES, PluginRunner
from nova.plugins import keyword_watch as kw
from nova.plugins import run_report as rr
from nova.plugins import safety_guard as sg

NOW = datetime(2026, 12, 26, 10, 0)  # Saturday


def make_agent():
    return Agent(paths=NovaPaths(Path(tempfile.mkdtemp())))


class KeywordWatchTest(unittest.TestCase):
    def setUp(self):
        self.agent = make_agent()
        self.sm = self.agent.session_memory()
        self.dir = Path(tempfile.mkdtemp())
        self.orders = self.dir / "orders.txt"
        self.orders.write_text("order 1 normal\norder 2 urgent\n",
                               encoding="utf-8")

    def create(self, extra="reminder naya urgent order aaya"):
        return kw.create_watch(
            self.sm,
            f"keyword watch banao: jab file '{self.orders}' "
            f"mein 'urgent' aaye to {extra}", now=NOW)

    def test_baseline_old_keyword_never_fires(self):
        reply = self.create()
        self.assertIn("Keyword watch #1 ban gaya", reply)
        self.assertIn("'urgent' 1 dafa hai", reply)
        self.assertIn("baseline", reply)
        # Koi change nahi — check khamosh.
        self.assertEqual(kw.check_watches(self.sm, now=NOW), "")
        # File change lekin keyword nahi barha — phir bhi khamosh.
        self.orders.write_text(
            "order 1 normal\norder 2 urgent\norder 3 normal\n",
            encoding="utf-8")
        self.assertEqual(kw.check_watches(self.sm, now=NOW), "")

    def test_new_occurrence_fires_once_case_insensitive(self):
        self.create()
        self.orders.write_text(
            "order 2 urgent\norder 4 URGENT please\n",
            encoding="utf-8")
        out = kw.check_watches(self.sm, now=NOW)
        self.assertIn("Keyword watch #1 fire hua", out)
        self.assertIn("1 naye occurrence", out)
        self.assertIn("Reminder:", out)
        # Dobara check — wohi occurrence dobara fire nahi.
        self.assertEqual(kw.check_watches(self.sm, now=NOW), "")
        # Do naye aik saath — aik fire, +2 labelled.
        self.orders.write_text(
            "urgent\nURGENT\nUrgent\nurgent extra\n",
            encoding="utf-8")
        out = kw.check_watches(self.sm, now=NOW)
        self.assertIn("2 naye occurrence", out)
        self.assertIn("total 4", out)

    def test_count_shrink_rebaselines_silently(self):
        self.create()
        self.orders.write_text("sab normal hai\n", encoding="utf-8")
        self.assertEqual(kw.check_watches(self.sm, now=NOW), "")
        # Keyword wapas aaye to naya samajh kar fire.
        self.orders.write_text("phir urgent aaya\n", encoding="utf-8")
        out = kw.check_watches(self.sm, now=NOW)
        self.assertIn("fire hua", out)

    def test_content_never_stored(self):
        self.orders.write_text(
            "urgent secret-order-detail-xyz\n", encoding="utf-8")
        self.create()
        self.orders.write_text(
            "urgent secret-order-detail-xyz\nurgent aur\n",
            encoding="utf-8")
        kw.check_watches(self.sm, now=NOW)
        stored = kw._file(self.sm).read_text(encoding="utf-8")
        self.assertNotIn("secret-order-detail-xyz", stored)
        data = json.loads(stored)
        self.assertEqual(data["watches"][0]["baseline_count"], 2)

    def test_refusals_secret_missing_big_binary_short(self):
        secret = self.dir / ".env"
        secret.write_text("urgent=1\n", encoding="utf-8")
        reply = kw.create_watch(
            self.sm, f"keyword watch banao: jab file '{secret}' "
                     "mein 'urgent' aaye to reminder x", now=NOW)
        self.assertIn("secret", reply.lower())
        reply = kw.create_watch(
            self.sm, "keyword watch banao: jab file "
                     f"'{self.dir}/nahi-hai.txt' mein 'urgent' "
                     "aaye to reminder x", now=NOW)
        self.assertIn("mila nahi", reply)
        big = self.dir / "big.txt"
        big.write_bytes(b"x" * (2 * 1024 * 1024 + 1))
        reply = kw.create_watch(
            self.sm, f"keyword watch banao: jab file '{big}' "
                     "mein 'urgent' aaye to reminder x", now=NOW)
        self.assertIn("2 MB", reply)
        binary = self.dir / "bin.dat"
        binary.write_bytes(b"\x00\x01\x02urgent")
        reply = kw.create_watch(
            self.sm, f"keyword watch banao: jab file '{binary}' "
                     "mein 'urgent' aaye to reminder x", now=NOW)
        self.assertIn("binary", reply)
        reply = kw.create_watch(
            self.sm, f"keyword watch banao: jab file "
                     f"'{self.orders}' mein 'u' aaye to reminder x",
            now=NOW)
        self.assertIn("chhota", reply)
        reply = kw.create_watch(self.sm, "keyword watch banao",
                                now=NOW)
        self.assertIn("quotes mein bataein", reply)
        self.assertEqual(kw.load_watches(self.sm), [])

    def test_pause_resume_rebaseline_delete_list_history(self):
        self.create()
        self.assertIn("#1 [ON] 'urgent'", kw.list_text(self.sm))
        self.assertIn("pause", kw.run(
            {"action": "pause", "text": "keyword watch 1 pause karo"},
            session_memory=self.sm))
        self.orders.write_text("urgent\nurgent\nurgent\n",
                               encoding="utf-8")
        self.assertEqual(kw.check_watches(self.sm, now=NOW), "")
        reply = kw.run(
            {"action": "resume",
             "text": "keyword watch 1 resume karo"},
            session_memory=self.sm)
        self.assertIn("resume", reply)
        # Pause ke doran aaye keyword late fire nahi.
        self.assertEqual(kw.check_watches(self.sm, now=NOW), "")
        self.orders.write_text("urgent\nurgent\nurgent\nurgent\n",
                               encoding="utf-8")
        self.assertIn("fire hua", kw.check_watches(self.sm, now=NOW))
        self.assertIn("Keyword watch history",
                      kw.history_text(self.sm))
        self.assertIn("delete", kw.run(
            {"action": "delete",
             "text": "keyword watch 1 delete karo"},
            session_memory=self.sm))
        self.assertEqual(kw.load_watches(self.sm), [])

    def test_chain_send_still_approval_first(self):
        reply = self.create(
            "chain chalao: note mein 'Urgent order' likho, "
            "phir mail mein note bhej do")
        self.assertIn("approval mangega", reply)
        self.orders.write_text("urgent\nurgent naya\n",
                               encoding="utf-8")
        out = kw.check_watches(self.sm, now=NOW)
        self.assertIn("fire hua", out)
        # Send approval par ruka hai — khud nahi gaya.
        self.assertIsNotNone(sg.pending(self.sm))

    def test_agent_commands_and_checkin_integration(self):
        reply = self.agent.handle_text(
            f"keyword watch banao: jab file '{self.orders}' "
            "mein 'urgent' aaye to reminder naya urgent order")
        self.assertIn("Keyword watch #1 ban gaya", reply)
        self.assertIn("Keyword Watches",
                      self.agent.handle_text(
                          "keyword watches dikhao"))
        self.assertIn("khamosh", self.agent.handle_text(
            "keyword watch check"))
        self.orders.write_text("urgent\nurgent naya\n",
                               encoding="utf-8")
        # Check-in par fire hota hai.
        reply = self.agent.handle_text("nova check-in")
        self.assertIn("Keyword watch #1 fire hua", reply)
        self.assertIn("history", self.agent.handle_text(
            "keyword watch history").lower())

    def test_run_report_includes_keyword_fire(self):
        self.create()
        self.orders.write_text("urgent\nurgent naya\n",
                               encoding="utf-8")
        kw.check_watches(self.sm, now=NOW)
        reply = rr.report_text(self.sm, "today", now=NOW)
        self.assertIn("Keyword watch #1 'urgent' +1 naye", reply)
        self.assertIn("triggers 1", reply)

    def test_plugin_contract_and_count_25(self):
        self.assertEqual(len(PluginRunner().names()), 33)
        self.assertIn("keyword_watch", PluginRunner().names())
        self.assertIn("keyword_watch", BUILTIN_NAMES)
        self.assertIn("action bataein", kw.run(
            {"action": "bogus"}, session_memory=self.sm))
        self.assertEqual(
            kw.count_keyword(str(self.orders), "URGENT"), 1)
        self.assertIsNone(
            kw.count_keyword(str(self.dir / "nope.txt"), "x"))


if __name__ == "__main__":
    unittest.main()
