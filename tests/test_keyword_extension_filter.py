"""Nova Keyword Watch Extension Filter tests (Day 26,
2027-01-01, v0.32.0) — sirf chuni file types scan, baaki
ignore; blocked extension refusal; file mismatch refusal;
purana bina-filter behaviour barqarar; content kabhi save nahi.
"""

import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from nova import __version__
from nova.agent import Agent
from nova.paths import NovaPaths
from nova.plugins import BUILTIN_NAMES
from nova.plugins import keyword_watch as kw

NOW = datetime(2027, 1, 1, 10, 0)


class KeywordExtensionFilterTest(unittest.TestCase):
    def setUp(self):
        self.agent = Agent(paths=NovaPaths(
            Path(tempfile.mkdtemp())))
        self.sm = self.agent.session_memory()
        self.folder = Path(tempfile.mkdtemp()) / "orders"
        self.folder.mkdir()
        (self.folder / "a.txt").write_text(
            "order 1 urgent\n", encoding="utf-8")
        (self.folder / "b.md").write_text(
            "note urgent\n", encoding="utf-8")
        (self.folder / "c.log").write_text(
            "urgent urgent urgent\n", encoding="utf-8")

    def create(self, filt="sirf .txt .md files mein"):
        return kw.create_watch(
            self.sm,
            f"keyword watch banao: jab folder '{self.folder}' "
            f"mein 'urgent' aaye {filt} to reminder naya "
            "urgent order aaya", now=NOW)

    def test_version_and_counts(self):
        self.assertEqual(__version__, "0.33.0")
        self.assertEqual(len(BUILTIN_NAMES), 35)

    def test_filter_baseline_ignores_other_types(self):
        reply = self.create()
        self.assertIn("Extension filter: sirf .txt/.md", reply)
        self.assertIn("'urgent' 2 dafa hai", reply)  # .log ke 3 nahi
        self.assertEqual(kw.check_watches(self.sm, now=NOW), "")

    def test_ignored_type_new_keyword_never_fires(self):
        self.create()
        (self.folder / "c.log").write_text(
            "urgent " * 9, encoding="utf-8")
        (self.folder / "d.csv").write_text(
            "urgent\n", encoding="utf-8")
        self.assertEqual(kw.check_watches(self.sm, now=NOW), "")

    def test_matching_type_new_keyword_fires_once(self):
        self.create()
        (self.folder / "d.md").write_text(
            "urgent please\n", encoding="utf-8")
        out = kw.check_watches(self.sm, now=NOW)
        self.assertIn("fire hua", out)
        self.assertIn("1 naye occurrence", out)
        self.assertEqual(kw.check_watches(self.sm, now=NOW), "")

    def test_list_shows_filter_and_no_content_saved(self):
        self.create()
        self.assertIn("sirf .txt/.md", kw.list_text(self.sm))
        saved = json.dumps(kw.load_watches(self.sm))
        self.assertNotIn("order 1", saved)
        self.assertIn('".txt"', saved)

    def test_blocked_extension_refused(self):
        reply = self.create("sirf .exe files mein")
        self.assertIn("nahi chalta", reply)
        self.assertEqual(kw.load_watches(self.sm), [])

    def test_file_mismatch_refused_match_ok(self):
        bad = kw.create_watch(
            self.sm,
            f"keyword watch banao: jab file "
            f"'{self.folder / 'c.log'}' mein 'urgent' aaye "
            "sirf .txt files mein to reminder x", now=NOW)
        self.assertIn("match nahi karti", bad)
        self.assertEqual(kw.load_watches(self.sm), [])
        ok = kw.create_watch(
            self.sm,
            f"keyword watch banao: jab file "
            f"'{self.folder / 'a.txt'}' mein 'urgent' aaye "
            "sirf .txt files mein to reminder x", now=NOW)
        self.assertIn("ban gaya", ok)

    def test_no_filter_old_behaviour_and_agent_route(self):
        reply = self.agent.handle_text(
            f"keyword watch banao: jab folder '{self.folder}' "
            "mein 'urgent' aaye to reminder naya order")
        self.assertIn("'urgent' 5 dafa hai", reply)  # sab types
        self.assertNotIn("Extension filter", reply)

    def test_parse_forms(self):
        self.assertEqual(
            kw.parse_extensions("only .txt, .md files then x")[0],
            [".txt", ".md"])
        self.assertEqual(
            kw.parse_extensions("ext:log,csv")[0],
            [".log", ".csv"])
        self.assertEqual(
            kw.parse_extensions("reminder sirf urgent dekho"),
            (None, None))


if __name__ == "__main__":
    unittest.main()
