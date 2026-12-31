"""Full computer functionality (2026-12-21): browser/app open with
already-open detection, new-tab search, file, type, click,
send/delete/pay approval, and NO limit-refusal replies."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from nova import full_computer as fc
from nova.plugins import computer_control as cc


class FakeBackend:
    def __init__(self, running=()):
        self.running = [r.lower() for r in running]
        self.launched = []
        self.focused = []
        self.typed = []
        self.clicked = []
        self.opened = []

    def is_running(self, exes):
        return any(e.lower() in self.running for e in exes)

    def focus(self, hint):
        self.focused.append(hint)
        return True

    def launch(self, argv):
        self.launched.append(argv)
        return True, " ".join(argv)

    def open_default(self, target):
        self.opened.append(target)
        return True, target

    def browser_exe(self, browser):
        return f"/fake/{browser}"

    def default_browser_running(self):
        return "brave" if "brave.exe" in self.running else None

    def type_text(self, text):
        self.typed.append(text)
        return True, "typed"

    def click(self, x, y):
        self.clicked.append((x, y))
        return True, f"({x}, {y})"

    def find_file(self, name):
        return Path("/fake/report.txt") if "report" in name else None


def sm(backend):
    return {"full_backend": backend}


class ParseTests(unittest.TestCase):
    def test_browser_open(self):
        a = fc.parse_command("Nova, mera browser open karo")
        self.assertEqual(a["kind"], "open_browser")

    def test_brave_open(self):
        a = fc.parse_command("brave kholo")
        self.assertEqual(a, {"kind": "open_browser",
                             "browser": "brave"})

    def test_search(self):
        a = fc.parse_command("brave mein youtube search karo")
        self.assertEqual(a["kind"], "search")
        self.assertEqual(a["query"], "youtube")
        self.assertEqual(a["browser"], "brave")

    def test_app_and_file_and_type_click(self):
        self.assertEqual(fc.parse_command("notepad kholo")["kind"],
                         "open_app")
        self.assertEqual(
            fc.parse_command("file report kholo")["kind"],
            "open_file")
        self.assertEqual(
            fc.parse_command("likho 'hello bhai'")["text"],
            "hello bhai")
        c = fc.parse_command("500, 300 par click karo")
        self.assertEqual((c["x"], c["y"]), (500, 300))

    def test_chat_is_not_computer(self):
        self.assertIsNone(fc.parse_command("kaise ho nova"))
        self.assertIsNone(fc.parse_command("demo par notepad kholo"))


class ExecuteTests(unittest.TestCase):
    def setUp(self):
        cc._FULL_STATE.clear()
        cc._FULL_PENDING.clear()

    def test_browser_already_open_focused_not_duplicated(self):
        b = FakeBackend(running=["brave.exe"])
        out = cc.run_full("brave kholo", sm(b))
        self.assertIn("pehle se khula tha", out)
        self.assertEqual(b.focused, ["brave"])
        self.assertEqual(b.launched, [])

    def test_browser_launched_when_closed(self):
        b = FakeBackend()
        out = cc.run_full("browser open karo", sm(b))
        self.assertIn("khol diya", out)
        self.assertEqual(len(b.launched), 1)

    def test_search_new_tab_in_running_browser(self):
        b = FakeBackend(running=["brave.exe"])
        out = cc.run_full("brave mein weblitex search karo", sm(b))
        self.assertIn("naye tab", out)
        self.assertIn("--new-tab", b.launched[0])
        self.assertIn("weblitex", b.launched[0][-1])

    def test_same_search_not_duplicated(self):
        b = FakeBackend(running=["brave.exe"])
        cc.run_full("brave mein youtube search karo", sm(b))
        out = cc.run_full("brave mein youtube search karo", sm(b))
        self.assertIn("pehle se search", out)
        self.assertEqual(len(b.launched), 1)

    def test_app_file_type_click(self):
        b = FakeBackend(running=["notepad.exe"])
        self.assertIn("pehle se khula",
                      cc.run_full("notepad kholo", sm(b)))
        self.assertIn("File khol di",
                      cc.run_full("file report kholo", sm(b)))
        self.assertIn("Type kar diya",
                      cc.run_full("likho 'salam'", sm(b)))
        self.assertEqual(b.typed, ["salam"])
        self.assertIn("Click kar diya",
                      cc.run_full("click 500 300", sm(b)))
        self.assertEqual(b.clicked, [(500, 300)])

    def test_sensitive_pauses_then_approve_runs(self):
        b = FakeBackend(running=["brave.exe"])
        out = cc.run_full("brave kholo aur message bhej do", sm(b))
        self.assertTrue(cc.has_pending_full())
        self.assertEqual(b.launched, [])
        out2 = cc.resume_full(sm(b))
        self.assertIn("pehle se khula", out2)

    def test_no_limit_refusal_anywhere(self):
        b = FakeBackend()
        for cmd in ("browser open karo", "brave kholo",
                    "chrome mein news search karo",
                    "notepad kholo", "kuch ajeeb sa kaam karo"):
            out = cc.run_full(cmd, sm(b)).lower()
            for bad in ("limit", "nahi khol sakta", "cannot open",
                        "aap ko karna hoga", "sirf reply"):
                self.assertNotIn(bad, out, cmd)


class AgentRoutingTests(unittest.TestCase):
    def test_agent_executes_without_model(self):
        import tempfile
        from nova.agent import Agent
        from nova.paths import NovaPaths
        with tempfile.TemporaryDirectory() as tmp:
            agent = Agent(paths=NovaPaths(Path(tmp)))
            b = FakeBackend(running=["brave.exe"])
            agent.session_memory = lambda: {
                "paths": agent.paths, "config": agent.config,
                "agent": agent, "full_backend": b}
            reply = agent.handle_text("brave kholo")
            self.assertIn("pehle se khula tha", reply)
            reply = agent.handle_text(
                "brave mein weblitex search karo")
            self.assertIn("naye tab", reply)


if __name__ == "__main__":
    unittest.main()
