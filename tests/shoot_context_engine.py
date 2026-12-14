"""Nova Smart Memory screenshot — real MainWindow, real pulse reply in chat.

Run:
  LD_LIBRARY_PATH=$HOME/workspace/nova-v2/qtlibs \
  QT_QPA_PLATFORM=offscreen \
  ~/workspace/nova-v2/qt-shot-venv/bin/python tests/shoot_pulse.py
"""

import os
import sys
import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, "/home/hatch/workspace/nova-v2/nova-clean")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication

from nova.agent import Agent
from nova.auth import AccountStore
from nova.core.tasks import TaskStore
from nova.gui import window as window_mod
from nova.gui.window import FALLBACK_PICKS, MainWindow
from nova.paths import NovaPaths
from nova.plugins import first_run_greeting

SHOT_DIR = Path("/home/hatch/workspace/nova-v2/verify-stonic-front")
SHOT_DIR.mkdir(parents=True, exist_ok=True)


class FakeVoiceConversation:
    instances = []

    def __init__(self, api_key, system_instruction="", voice_name="Aoede",
                 mode="hands_free", **_kw):
        self.mode = mode
        self.state = "idle"
        self.is_active = False
        self.on_state = self.on_error = self.on_transcript = None
        self.on_level = self.on_text = None
        FakeVoiceConversation.instances.append(self)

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
    agent.keystore.save_key("fake-key-for-pulse-screenshot")
    first_run_greeting.mark_first_run_done(agent.session_memory())

    # Real tasks for the real pulse scan.
    tasks = TaskStore(agent.paths.tasks_file)
    now = datetime.now()
    tasks.add("Client ko invoice bhejna",
              due=(now - timedelta(days=2)).strftime("%Y-%m-%d"))
    tasks.add("Distribution demo check",
              due=now.strftime("%Y-%m-%d"))
    doing = tasks.add("Nova voice laptop test")
    tasks.set_status(doing["id"], "doing")

    window = MainWindow(agent=agent, authenticated=True)
    window.resize(1920, 1080)
    window.show()
    settle(app, 1.4)
    agent.handle_text("Mera naam Muhammad hai")
    agent.handle_text("Main Umerkot mein rehta hoon")
    agent.handle_text("Mujhe web development pasand hai")
    reply = agent.handle_text("Nova check-in")
    assert "Aaj ka focus" in reply and "invoice" in reply, reply
    assert "muhammad" in agent.context_instruction("invoice")
    settle(app, 0.8)
    path = SHOT_DIR / "day3-context-engine.png"
    window.grab().save(str(path))
    print(f"saved {path}")
    print(reply)
    window.close()
    print("SHOOT CONTEXT ENGINE: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
