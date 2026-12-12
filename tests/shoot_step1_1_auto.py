"""Step 1.1 — auto-listening screenshot runner.

Boots the REAL MainWindow offline exactly like a login: account
Muhammad Rizwan created, key saved, dashboard opens — voice
auto-starts by itself (fake core, no button press), Nova greets
by full name (transcript bubble), then settles into always
LISTENING. Saves 1920x1080:
  ~/workspace/nova-v2/verify-stonic-front/step1-1-auto-listening.png

Run:
  LD_LIBRARY_PATH=$HOME/workspace/nova-v2/qtlibs \
  QT_QPA_PLATFORM=offscreen \
  ~/workspace/nova-v2/qt-shot-venv/bin/python \
      tests/shoot_step1_1_auto.py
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

GREETING = ("Hello Muhammad Rizwan, kaise ho? Main aapki Nova hoon, "
            "aapki personal agent. Aaj kal kya kar rahe ho? "
            "Batayein, aaj main aapke liye kya kar sakti hoon?")


class FakeVoiceConversation:
    instances = []

    def __init__(self, api_key, system_instruction="",
                 voice_name="Aoede", mode="hands_free", **_kw):
        self.mode = mode
        self.state = "idle"
        self.is_active = False
        self.greetings = []
        self.on_state = self.on_error = self.on_transcript = None
        self.on_level = self.on_text = None
        FakeVoiceConversation.instances.append(self)

    def start(self):
        self.on_state("connecting")
        self.is_active = True
        self.state = "listening"
        self.on_state("listening")

    def greet(self, prompt):
        assert "Hello Muhammad Rizwan, kaise ho?" in prompt, prompt
        self.greetings.append(prompt)
        self.state = "thinking"
        self.on_state("thinking")
        return True

    def stop(self):
        self.is_active = False
        self.state = "closed"

    def set_mode(self, mode):
        self.mode = mode

    def set_ptt_pressed(self, pressed):
        pass

    def interrupt(self):
        self.state = "interrupted"

    def send_text(self, text):
        return True


def settle(app, seconds=0.9):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(0.05)
    app.processEvents()


def main() -> int:
    MainWindow._fetch_picks = staticmethod(
        lambda: list(FALLBACK_PICKS))
    window_mod.VoiceConversation = FakeVoiceConversation

    app = QApplication(sys.argv)
    agent = Agent(paths=NovaPaths(Path(tempfile.mkdtemp())))
    store = AccountStore(agent.paths.base / "account.json")
    store.create("Muhammad", "Rizwan", "m@example.com",
                 "password123", about="tester", country="Pakistan")
    assert store.login_error("m@example.com", "password123") is None
    agent.config.set("profile", "first_name", value="Muhammad")
    agent.config.set("profile", "last_name", value="Rizwan")
    agent.keystore.save_key("fake-key-for-step1-1-screenshot")
    first_run_greeting.mark_first_run_done(agent.session_memory())

    window = MainWindow(agent=agent, authenticated=True)
    window.resize(1920, 1080)
    window.show()
    # NO button press: auto-start timer fires, Nova greets first.
    settle(app, 1.6)
    assert FakeVoiceConversation.instances, "voice did not auto-start"
    fake = FakeVoiceConversation.instances[-1]
    assert fake.mode == "hands_free", fake.mode
    assert len(fake.greetings) == 1, fake.greetings
    assert window.hands_free_btn.isChecked()

    # Greeting spoken (transcript typed as spoken), then she is
    # always listening for his reply.
    fake.on_state("speaking")
    fake.on_transcript(GREETING, "model", True)
    fake.on_level(0.8, "model")
    settle(app, 0.5)
    assert window.state_chip.text() == "SPEAKING"
    fake.on_state("listening")
    fake.on_level(0.25, "mic")
    settle(app, 0.6)
    assert window.state_chip.text() == "LISTENING", \
        window.state_chip.text()
    assert "LISTENING" in window.status_line.text()

    # Fit: controls + hub inside, nothing cut/overlapping.
    for name, btn in (("mic", window.mic_btn),
                      ("hands_free", window.hands_free_btn),
                      ("interrupt", window.interrupt_btn),
                      ("terminate", window.terminate_btn),
                      ("ptt", window.ptt)):
        assert btn.isVisible(), f"{name} hidden"
        br = btn.mapTo(window, btn.rect().bottomRight())
        tl = btn.mapTo(window, btn.rect().topLeft())
        assert 0 <= tl.x() and br.x() <= window.width(), name
        assert 0 <= tl.y() and br.y() <= window.height(), name
        assert btn.fontMetrics().horizontalAdvance(btn.text()) \
            <= btn.width(), f"{name} text clipped"
    hub_br = window.hub.mapTo(window, window.hub.rect().bottomRight())
    assert hub_br.y() <= window.height() - 2, "hub clipped"
    assert window._centre_scroll.verticalScrollBar().maximum() == 0
    print(f"FIT OK {window.width()}x{window.height()}")

    path = SHOT_DIR / "step1-1-auto-listening.png"
    window.grab().save(str(path))
    print(f"saved {path}")
    window.close()
    print("SHOOT STEP1.1 AUTO: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
