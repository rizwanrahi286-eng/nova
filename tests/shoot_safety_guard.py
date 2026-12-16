"""Nova Safety Guard screenshot — real MainWindow, real approval gate
+ approval modal over the dashboard.

Run:
  LD_LIBRARY_PATH=$HOME/workspace/nova-v2/qtlibs \
  QT_QPA_PLATFORM=offscreen \
  ~/workspace/nova-v2/qt-shot-venv/bin/python tests/shoot_safety_guard.py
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
from nova.gui.overlays import ApprovalOverlay
from nova.gui.window import FALLBACK_PICKS, MainWindow
from nova.paths import NovaPaths
from nova.plugins import first_run_greeting, safety_guard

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
    agent.keystore.save_key("fake-key-for-safety-screenshot")
    first_run_greeting.mark_first_run_done(agent.session_memory())

    window = MainWindow(agent=agent, authenticated=True)
    window.resize(1920, 1080)
    window.show()
    settle(app, 1.4)
    # Real gate: sensitive command pauses for approval.
    reply = agent.handle_text("client ko invoice email bhej do")
    assert "sensitive" in reply, reply
    pend = safety_guard.pending(agent.session_memory())
    assert pend and pend["category"] == "send", pend
    settle(app, 0.6)
    # Real approval modal over the dashboard (non-exec: shown, not run).
    modal = ApprovalOverlay(window, pend["text"], pend["category"])
    modal.show()
    settle(app, 0.6)
    path = SHOT_DIR / "day5-safety-guard.png"
    window.grab().save(str(path))
    print(f"saved {path}")
    # The modal is its own window: grab it separately.
    modal_path = SHOT_DIR / "day5-approval-modal.png"
    modal.grab().save(str(modal_path))
    print(f"saved {modal_path}")
    modal.close()
    # Reject path + timeline, for the record.
    reply2 = agent.handle_text("nahi karo")
    assert "cancel" in reply2, reply2
    print(agent.handle_text("nova timeline"))
    window.close()
    print("SHOOT SAFETY GUARD: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
