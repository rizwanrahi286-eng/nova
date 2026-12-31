"""Nova Agent Inbox screenshot — real MainWindow, listening state,
"agent inbox" reply in chat (1920 + 1366 responsive check).
Seeded with real tasks: one Needs Input with choices, one
Working with a queued next instruction, one Done.

Run:
  LD_LIBRARY_PATH=$HOME/workspace/nova-v2/qtlibs \
  QT_QPA_PLATFORM=offscreen \
  ~/workspace/nova-v2/qt-shot-venv/bin/python \
  tests/shoot_agent_inbox.py
"""

import os
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, "/home/hatch/workspace/nova-v2/nova-clean")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication

from nova import __version__
from nova.agent import Agent
from nova.auth import AccountStore
from nova.gui import window as window_mod
from nova.gui.window import FALLBACK_PICKS, MainWindow
from nova.paths import NovaPaths
from nova.plugins import first_run_greeting

SHOT_DIR = Path("/home/hatch/workspace/nova-v2/verify-stonic-front")
SHOT_DIR.mkdir(parents=True, exist_ok=True)


class FakeVoiceConversation:
    def __init__(self, api_key, system_instruction="",
                 voice_name="Aoede", mode="hands_free", **_kw):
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
    assert __version__ == "0.21.0", __version__
    MainWindow._fetch_picks = staticmethod(lambda: list(FALLBACK_PICKS))
    window_mod.VoiceConversation = FakeVoiceConversation
    app = QApplication(sys.argv)
    agent = Agent(paths=NovaPaths(Path(tempfile.mkdtemp())))
    store = AccountStore(agent.paths.base / "account.json")
    store.create("Muhammad", "Rizwan", "m@example.com",
                 "password123", about="tester", country="Pakistan")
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
    # Seed asal inbox: Needs Input (choices ke saath), Working
    # (queue ke saath), Done — chat wali "agent inbox" command
    # asal sorted inbox dikhayegi.
    assert "add ho gaya" in agent.handle_text(
        "inbox kaam add karo: poster banana")
    assert "Needs Input" in agent.handle_text(
        "inbox 1 sawal: poster bhej dun? options: Bhejo | Ruko")
    assert "add ho gaya" in agent.handle_text(
        "inbox kaam add karo: caption likhna")
    assert "queue" in agent.handle_text(
        "inbox 2 queue: phir hashtags add karo")
    assert "add ho gaya" in agent.handle_text(
        "inbox kaam add karo: daily report")
    assert "Done" in agent.handle_text("inbox 3 done")
    reply = agent.handle_text("agent inbox")
    assert "Needs Input" in reply and "[1] Bhejo" in reply, reply
    window._set_state("listening")
    settle(app, 0.5)
    bar = window.chat_area.verticalScrollBar()
    bar.setValue(bar.maximum())
    settle(app, 0.3)
    window.wave_bg.set_phase(3.1)
    path = SHOT_DIR / "day16-agent-inbox.png"
    window.grab().save(str(path))
    print(f"saved {path}")
    window.resize(1366, 768)
    settle(app, 0.8)
    bar = window.chat_area.verticalScrollBar()
    bar.setValue(bar.maximum())
    settle(app, 0.3)
    window._set_state("listening")
    window.wave_bg.set_phase(3.1)
    path2 = SHOT_DIR / "day16-agent-inbox-1366.png"
    window.grab().save(str(path2))
    print(f"saved {path2}")
    window.close()
    print("SHOOT AGENT INBOX: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
