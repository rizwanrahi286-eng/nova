"""Nova Keyword Watch folder mode tests (Day 17, 2026-12-28,
v0.23.0) — poora folder watch: baseline kul ginti, nayi file
mein keyword fire, secret/binary/bari files skip, sub-folder
nahi, khaali folder refusal, pause/resume re-baseline, content
kabhi save nahi, agent command 'folder watch', plugin count
barqarar 27/56."""

import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from nova.agent import Agent
from nova.paths import NovaPaths
from nova.plugins import BUILTIN_NAMES
from nova.plugins import keyword_watch as kw

NOW = datetime(2026, 12, 28, 10, 0)


class KeywordFolderWatchTest(unittest.TestCase):
    def setUp(self):
        self.agent = Agent(paths=NovaPaths(
            Path(tempfile.mkdtemp())))
        self.sm = self.agent.session_memory()
        self.folder = Path(tempfile.mkdtemp()) / "orders"
        self.folder.mkdir()
        (self.folder / "a.txt").write_text(
            "order 1 urgent\n", encoding="utf-8")
        (self.folder / "b.txt").write_text(
            "order 2 normal\norder 3 URGENT\n", encoding="utf-8")

    def create(self, extra="reminder naya urgent order aaya"):
        return kw.create_watch(
            self.sm,
            f"keyword watch banao: jab folder '{self.folder}' "
            f"mein 'urgent' aaye to {extra}", now=NOW)

    def test_folder_baseline_old_never_fires(self):
        reply = self.create()
        self.assertIn("Keyword watch #1 ban gaya", reply)
        self.assertIn("2 text files", reply)
        self.assertIn("'urgent' 2 dafa hai", reply)
        self.assertIn("sub-folders nahi", reply)
        self.assertEqual(kw.check_watches(self.sm, now=NOW), "")

    def test_new_file_keyword_fires_once(self):
        self.create()
        (self.folder / "c.txt").write_text(
            "order 4 urgent please\n", encoding="utf-8")
        out = kw.check_watches(self.sm, now=NOW)
        self.assertIn("fire hua", out)
        self.assertIn("1 naye occurrence", out)
        self.assertIn("folder 'orders'", out)
        self.assertIn("Reminder:", out)
        self.assertEqual(kw.check_watches(self.sm, now=NOW), "")

    def test_secret_binary_big_skipped_not_counted(self):
        (self.folder / "secret-notes.txt").write_text(
            "urgent urgent urgent\n", encoding="utf-8")
        (self.folder / "bin.dat").write_bytes(b"\x00urgent")
        (self.folder / "big.txt").write_bytes(
            b"urgent " + b"x" * (2 * 1024 * 1024))
        reply = self.create()
        self.assertIn("'urgent' 2 dafa hai", reply)
        self.assertIn("3 file(s) skip", reply)
        # Secret file mein aur keyword — fire nahi.
        (self.folder / "secret-notes.txt").write_text(
            "urgent " * 9, encoding="utf-8")
        self.assertEqual(kw.check_watches(self.sm, now=NOW), "")

    def test_subfolder_not_scanned(self):
        self.create()
        sub = self.folder / "andar"
        sub.mkdir()
        (sub / "d.txt").write_text("urgent\n", encoding="utf-8")
        self.assertEqual(kw.check_watches(self.sm, now=NOW), "")

    def test_empty_folder_refused_plainly(self):
        empty = Path(tempfile.mkdtemp()) / "khaali"
        empty.mkdir()
        reply = kw.create_watch(
            self.sm,
            f"keyword watch banao: jab folder '{empty}' mein "
            "'urgent' aaye to reminder x", now=NOW)
        self.assertIn("koi text file nahi", reply)
        self.assertEqual(kw.load_watches(self.sm), [])

    def test_pause_resume_rebaselines_folder(self):
        self.create()
        kw.run({"action": "pause", "text": "keyword watch 1 "
                "pause karo"}, session_memory=self.sm)
        (self.folder / "c.txt").write_text(
            "urgent\n", encoding="utf-8")
        self.assertEqual(kw.check_watches(self.sm, now=NOW), "")
        kw.run({"action": "resume", "text": "keyword watch 1 "
                "resume karo"}, session_memory=self.sm)
        # Pause ke doran aaya keyword late fire nahi.
        self.assertEqual(kw.check_watches(self.sm, now=NOW), "")
        (self.folder / "d.txt").write_text(
            "urgent\n", encoding="utf-8")
        self.assertIn("fire hua",
                      kw.check_watches(self.sm, now=NOW))

    def test_content_never_stored_and_list_label(self):
        (self.folder / "a.txt").write_text(
            "urgent private-detail-xyz\n", encoding="utf-8")
        self.create()
        (self.folder / "c.txt").write_text(
            "urgent\n", encoding="utf-8")
        kw.check_watches(self.sm, now=NOW)
        stored = kw._file(self.sm).read_text(encoding="utf-8")
        self.assertNotIn("private-detail-xyz", stored)
        data = json.loads(stored)
        self.assertEqual(data["watches"][0]["scope"], "folder")
        self.assertIn("folder 'orders'", kw.list_text(self.sm))
        self.assertIn("folder 'orders'",
                      kw.history_text(self.sm))

    def test_agent_folder_watch_command_and_counts(self):
        reply = self.agent.handle_text(
            f"folder watch banao: jab folder '{self.folder}' "
            "mein 'urgent' aaye to reminder naya order")
        self.assertIn("Keyword watch #1 ban gaya", reply)
        self.assertEqual(len(BUILTIN_NAMES), 34)


if __name__ == "__main__":
    unittest.main()
