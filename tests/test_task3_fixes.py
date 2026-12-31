"""Task3 fixes (2026-12-23, Muhammad's complaints list):

- fullscreen buttons removed (chatbot + Visual Hub)
- Notes tab responsive (scroll, no text overlap)
- professional custom font whole Nova (bundled Inter app-wide)
- Settings high-level (nav + search + cards, profile edit)
- professional painted line icons (no emoji/dingbats)
- Gesture responsive (tabs reachable at narrow widths, real page)
- Your World hover = single main border only
- realistic animated globe (textured Earth, smooth rotation)
- profile system: avatar click -> detail, edit in Settings
- practical working: browser/app/site commands execute in code,
  honest failure, typed-while-voice executes too
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from nova import full_computer as fc
from nova.plugins import computer_control as cc


_APP = None


def _app():
    global _APP
    from PyQt6.QtWidgets import QApplication
    if _APP is None:
        _APP = QApplication.instance() or QApplication(sys.argv)
    return _APP


def _agent():
    from nova.agent import Agent
    from nova.paths import NovaPaths
    from nova.auth import AccountStore
    agent = Agent(paths=NovaPaths(Path(tempfile.mkdtemp())))
    AccountStore(agent.paths.base / "account.json").create(
        "Muhammad", "Rizwan", "muhammad@example.com", "password123",
        about="Weblitex founder", country="Pakistan",
        timezone="Asia/Karachi")
    agent.config.set("profile", "first_name", value="Muhammad")
    agent.config.set("profile", "last_name", value="Rizwan")
    agent.config.set("voice", "auto_start", value=False)
    return agent


def _window(agent=None):
    _app()
    from nova.gui.theme import load_fonts
    load_fonts(_app())
    from nova.gui.window import FALLBACK_PICKS, MainWindow
    from nova.plugins import first_run_greeting
    agent = agent or _agent()
    first_run_greeting.mark_first_run_done(agent.session_memory())
    MainWindow._fetch_picks = staticmethod(lambda: list(FALLBACK_PICKS))
    win = MainWindow(agent=agent, authenticated=True)
    win.show()
    _app().processEvents()
    return win


class FakeBackend:
    def __init__(self, running=(), focus_ok=True, launch_ok=True):
        self.running = [r.lower() for r in running]
        self.focus_ok = focus_ok
        self.launch_ok = launch_ok
        self.launched, self.focused, self.opened = [], [], []

    def is_running(self, exes):
        return any(e.lower() in self.running for e in exes)

    def focus(self, hint):
        self.focused.append(hint)
        return self.focus_ok

    def launch(self, argv):
        self.launched.append(argv)
        return self.launch_ok, " ".join(argv)

    def open_default(self, target):
        self.opened.append(target)
        return True, target

    def browser_exe(self, browser):
        return f"/fake/{browser}"

    def default_browser_running(self):
        return "brave" if "brave.exe" in self.running else None

    def type_text(self, text):
        return True, "typed"

    def click(self, x, y):
        return True, f"({x}, {y})"

    def find_file(self, name):
        return None


class TestPracticalWorking(unittest.TestCase):
    def setUp(self):
        cc._FULL_STATE.clear()
        cc._FULL_PENDING.clear()

    def test_known_sites_open_in_browser(self):
        for cmd, url in (("youtube kholo", "youtube.com"),
                         ("gmail open karo", "mail.google.com"),
                         ("github kholo", "github.com")):
            a = fc.parse_command(cmd)
            self.assertEqual(a["kind"], "open_url", cmd)
            self.assertIn(url, a["url"], cmd)

    def test_known_apps_map_to_real_exes(self):
        b = FakeBackend()
        out = cc.run_full("calculator kholo", {"full_backend": b})
        self.assertIn("khol diya", out)
        self.assertEqual(b.launched, [["calc"]])
        b2 = FakeBackend()
        cc.run_full("vs code kholo", {"full_backend": b2})
        self.assertEqual(b2.launched, [["code"]])

    def test_honest_failure_not_fake_success(self):
        b = FakeBackend(running=["brave.exe"], focus_ok=False)
        out = cc.run_full("brave kholo", {"full_backend": b})
        self.assertNotIn("✅", out)
        self.assertIn("samne nahi la saka", out)
        b2 = FakeBackend(launch_ok=False)
        out2 = cc.run_full("notepad kholo", {"full_backend": b2})
        self.assertNotIn("✅", out2)
        self.assertIn("nahi khula", out2)

    def test_sensitive_approved_never_claims_done(self):
        b = FakeBackend()
        out = cc.run_full("message bhej do", {"full_backend": b})
        self.assertTrue(cc.has_pending_full())
        out2 = cc.resume_full({"full_backend": b})
        self.assertIn("execute NAHI hua", out2)
        self.assertNotIn("✅", out2)

    def test_typed_while_voice_executes_in_code(self):
        win = _window()
        b = FakeBackend(running=["brave.exe"])
        win.agent.session_memory = lambda: {
            "paths": win.agent.paths, "config": win.agent.config,
            "agent": win.agent, "full_backend": b}
        # Simulate a live voice session that must NOT receive it.
        sent = []
        win._voice = type("V", (), {
            "send_text": lambda self, t: sent.append(t) or True})()
        win.input.setText("brave kholo")
        win._send_typed()
        import time
        for _ in range(50):
            _app().processEvents()
            if b.focused:
                break
            time.sleep(0.05)
        self.assertEqual(sent, [], "model must not get the command")
        self.assertEqual(b.focused, ["brave"])
        win._voice = None
        win.close()


class TestProfileAndSettings(unittest.TestCase):
    def test_account_update_profile_and_password(self):
        from nova.auth import AccountStore
        agent = _agent()
        store = AccountStore(agent.paths.base / "account.json")
        prof = store.update_profile(
            "Muhammad", "Rizwan Ehsan", "Pakistan", "Founder",
            timezone="Asia/Karachi")
        self.assertEqual(prof["last_name"], "Rizwan Ehsan")
        self.assertEqual(prof["email"], "muhammad@example.com")
        self.assertTrue(store.verify("muhammad@example.com",
                                     "password123"))
        with self.assertRaises(ValueError):
            store.update_profile("", "x", "y", "z")
        with self.assertRaises(ValueError):
            store.change_password("wrong-pass", "newpassword1")
        store.change_password("password123", "newpassword1")
        self.assertTrue(store.verify("muhammad@example.com",
                                     "newpassword1"))

    def test_settings_high_level_and_profile_edit(self):
        _app()
        from nova.gui.overlays import SettingsOverlay
        agent = _agent()
        dlg = SettingsOverlay(None, agent, page="profile")
        dlg.show()
        _app().processEvents()
        self.assertEqual(dlg.current_page, "profile")
        self.assertEqual(len(dlg._nav_btns), 10)
        dlg._prof_last.setText("Rizwan Ehsan")
        dlg._save_profile()
        self.assertIn("saved", dlg.profile_status.text())
        self.assertEqual(agent.config.get("profile", "last_name"),
                         "Rizwan Ehsan")
        # Search finds settings and jumps.
        dlg._search.setText("camera")
        _app().processEvents()
        self.assertGreater(dlg._search_results.count(), 0)
        dlg.show_page("privacy")
        self.assertEqual(dlg.current_page, "privacy")
        dlg.close()

    def test_profile_overlay_detail(self):
        _app()
        from nova.gui.overlays import ProfileOverlay
        from PyQt6.QtWidgets import QLabel
        dlg = ProfileOverlay(None, _agent())
        dlg.show()
        _app().processEvents()
        texts = [w.text() for w in dlg.findChildren(QLabel)]
        self.assertTrue(any("Muhammad Rizwan" in t for t in texts))
        self.assertTrue(any("muhammad@example.com" in t for t in texts))
        self.assertTrue(any("Pakistan" in t for t in texts))
        dlg.close()


class TestFrontFixes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.win = _window()

    @classmethod
    def tearDownClass(cls):
        cls.win.close()

    def test_no_fullscreen_buttons(self):
        from PyQt6.QtWidgets import QPushButton
        texts = [b.text() for b in self.win.findChildren(QPushButton)]
        self.assertNotIn("⛶", texts)
        self.assertFalse(hasattr(self.win, "_right_expand"))
        self.assertFalse(hasattr(self.win, "_toggle_fullscreen"))
        self.assertFalse(hasattr(self.win, "_toggle_hub_size"))

    def test_avatar_is_profile_button(self):
        self.assertEqual(self.win.profile_avatar.text(), "M")
        self.assertIn("Muhammad", self.win.profile_avatar.toolTip())

    def test_professional_icons_and_font(self):
        from nova.gui.icons import ICON_NAMES, icon
        for name in ICON_NAMES:
            self.assertFalse(icon(name, "#FFFFFF", 18).isNull(), name)
        self.assertEqual(_app().font().family(), "Inter")
        self.assertFalse(self.win.call_entry.icon().isNull())
        self.assertFalse(self.win.hub_tab_gesture.icon().isNull())
        self.assertEqual(self.win.mic_btn.text(), "Start voice")

    def test_pick_card_hover_single_border(self):
        card = self.win.pick_cards[0]
        self.assertEqual(card.objectName(), "pick_card")
        style = card.styleSheet()
        self.assertIn("QFrame#pick_card:hover", style)
        self.assertIn("QFrame#pick_card QLabel", style)
        self.assertNotIn("QFrame:hover", style)

    def test_notes_scrolls_no_overlap(self):
        win = self.win
        win.resize(1366, 768)
        win._set_right_tab("notes")
        _app().processEvents()
        self.assertTrue(win.notes_scroll.isVisible())
        # Every notes label keeps at least its wrapped height.
        for lab in (win.team_body, win.tasks_body, win.notes_body):
            self.assertGreaterEqual(
                lab.height(), lab.fontMetrics().height())
        win._set_right_tab("voice")

    def test_gesture_responsive_narrow(self):
        win = self.win
        win.resize(1024, 700)
        _app().processEvents()
        self.assertTrue(win.hub_tabs.isVisible())
        self.assertTrue(win.hub_tab_gesture.isVisible())
        self.assertTrue(all(b.isVisible()
                            for b in win.hub_suggestions))
        win._set_hub_tab("gesture")
        _app().processEvents()
        self.assertEqual(win._hub_stack.currentIndex(), 1)
        self.assertIn("Camera", win.gesture_status.text())
        win._set_hub_tab("visual")
        win.resize(1366, 768)
        _app().processEvents()

    def test_mic_row_fits_1366(self):
        win = self.win
        win.resize(1366, 768)
        _app().processEvents()
        for btn in (win.mic_btn, win.hands_free_btn,
                    win.interrupt_btn, win.nova_sky_btn):
            br = btn.mapTo(win.right_panel, btn.rect().bottomRight())
            self.assertLessEqual(br.x(), win.right_panel.width() + 2,
                                 btn.text())
            tl = btn.mapTo(win.right_panel, btn.rect().topLeft())
            self.assertGreaterEqual(tl.x(), -2, btn.text())

    def test_realistic_globe(self):
        globe = self.win.globe
        self.assertIsNotNone(globe._earth_pixmap(230))
        before = globe.rotation_deg
        globe._advance()
        self.assertAlmostEqual(
            (globe.rotation_deg - before) % 360,
            globe.STEP_DEG)
        # Pakistan marker projects on the front at boot rotation.
        globe.set_rotation(globe.INITIAL_ROTATION_DEG)
        self.assertIsNotNone(
            globe._project(25, 67, globe.width() * 0.44))


if __name__ == "__main__":
    unittest.main()
