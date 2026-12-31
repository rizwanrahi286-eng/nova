"""Nova Event Triggers screenshot — real MainWindow, listening state,
triggers list reply in chat (1920 + 1366 responsive check).

Run:
  LD_LIBRARY_PATH=$HOME/workspace/nova-v2/qtlibs \
  QT_QPA_PLATFORM=offscreen \
  ~/workspace/nova-v2/qt-shot-venv/bin/python tests/shoot_event_triggers.py
"""

import os
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, "/home/hatch/workspace/nova-v2/nova-clean")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication

from nova.agent import Agent
from nova.auth import AccountStore
from nova.gui import window as window_mod
from nova.gui.window import FALLBACK_PICKS, MainWindow
from nova.paths import NovaPaths
from nova.plugins import first_run_greeting

SHOT_DIR = Path("/home/hatch/workspace/nova-v2/verify-stonic-front")
SHOT_DIR.mkdir(parents=True, exist_ok=True)


class FakeVoiceConversation:
    def __init__(self, api_key, system_instruction="", voice_name="Aoede",
                 mode="hands_free", **_kw):
        self.mode = mode
        self.state = "idle"
        self.is_active = False
        self.on_state = self.on_error = self.on_transcript = None
        self.on_level = self.on_text = None

    def start(self):
        self.is_active = True
        self.state = "listening"
        self.on_state("listening")

    def greet(self, prompt):
        return True

    def stop(self):
        self.is_active = False

    def set_mode(self, mode):
        self.mode = mode

    def set_ptt_pressed(self, pressed):
        pass

    def interrupt(self):
        pass

    def send_text(self, text):
        return True


def settle(app, seconds=0.9):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(0.05)
    app.processEvents()


def main() -> int:
    MainWindow._fetch_picks = staticmethod(lambda: list(FALLBACK_PICKS))
    window_mod.VoiceConversation = FakeVoiceConversation
    app = QApplication(sys.argv)
    agent = Agent(paths=NovaPaths(Path(tempfile.mkdtemp())))
    store = AccountStore(agent.paths.base / "account.json")
    store.create("Muhammad", "Rizwan", "m@example.com", "password123",
                 about="tester", country="Pakistan")
    agent.config.set("profile", "first_name", value="Muhammad")
    agent.config.set("profile", "last_name", value="Rizwan")
    agent.keystore.save_key("fake-key-for-demo-screenshot")
    first_run_greeting.mark_first_run_done(agent.session_memory())

    window = MainWindow(agent=agent, authenticated=True)
    window.resize(1920, 1080)
    window.show()
    settle(app, 1.6)
    assert window.wave_bg.motion_on(), "wave motion should be ON"
    window._set_state("listening")
    window.wave_bg.set_phase(3.1)
    watch_dir = Path(tempfile.mkdtemp())
    report = watch_dir / "report.txt"
    report.write_text("v1", encoding="utf-8")
    agent.handle_text(
        f"trigger banao: jab file '{report}' change ho to "
        "reminder report tayyar hai")
    agent.handle_text(
        f"trigger banao: jab folder '{watch_dir}' mein nayi "
        "file aaye to pulse check-in")
    reply = agent.handle_text("triggers dikhao")
    assert "Nova Event Triggers (2)" in reply, reply
    # handle_text already emits the reply bubble via the window.
    settle(app, 0.5)
    window.wave_bg.set_phase(3.1)
    path = SHOT_DIR / "day11-event-triggers.png"
    window.grab().save(str(path))
    print(f"saved {path}")
    window.resize(1366, 768)
    settle(app, 0.8)
    window.wave_bg.set_phase(3.1)
    path2 = SHOT_DIR / "day11-event-triggers-1366.png"
    window.grab().save(str(path2))
    print(f"saved {path2}")
    window.close()
    print("SHOOT EVENT TRIGGERS: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
