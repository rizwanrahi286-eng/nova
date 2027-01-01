"""Nova Nova Home screenshot — real MainWindow, asal fallback
trace (pehla model fail = red qadam, dusra model sambhalta hai),
"trace dikhao" par glowing nodes board (1920 + 1366).

Run:
  LD_LIBRARY_PATH=$HOME/workspace/nova-v2/qtlibs \
  QT_QPA_PLATFORM=offscreen \
  ~/workspace/nova-v2/qt-shot-venv/bin/python \
  tests/shoot_proactive_gate.py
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
from nova.gemini_client import GeminiError
from nova.gui import window as window_mod
from nova.gui.window import FALLBACK_PICKS, MainWindow
from nova.paths import NovaPaths
from nova.plugins import first_run_greeting, trace_view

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


def seed_fallback_trace(agent):
    """Asal code path: pehla model fail, fallback sambhalta hai."""
    class Failing:
        model = "gemini-3.5-flash-lite"
        api_key = "fake-key-for-demo-screenshot"

        def generate(self, prompt, system=""):
            raise GeminiError("model unavailable (demo)")

    class Ok:
        def __init__(self, api_key, model=""):
            self.model = model

        def generate(self, prompt, system=""):
            return "Aaj ka plan: leads, demo, report."

    import nova.agent as agent_mod
    agent._model = Failing()
    agent._model_tried = True
    real = agent_mod.GeminiText
    agent_mod.GeminiText = Ok
    try:
        reply = agent._model_answer("aaj ka plan batao", "roman_urdu")
    finally:
        agent_mod.GeminiText = real
    assert "plan" in reply, reply
    row = trace_view.last_trace(agent.session_memory())
    assert row and row["fallback_used"], row


def main() -> int:
    assert __version__ == "0.32.0", __version__
    MainWindow._fetch_picks = staticmethod(lambda: list(FALLBACK_PICKS))
    window_mod.VoiceConversation = FakeVoiceConversation
    app = QApplication(sys.argv)
    agent = Agent(paths=NovaPaths(Path(tempfile.mkdtemp())))
    store = AccountStore(agent.paths.base / "account.json")
    store.create("Demo", "User", "demo@example.com",
                 "password123", about="tester", country="Pakistan")
    agent.config.set("profile", "first_name", value="Demo")
    agent.config.set("profile", "last_name", value="User")
    agent.keystore.save_key("fake-key-for-demo-screenshot")
    first_run_greeting.mark_first_run_done(agent.session_memory())

    from datetime import datetime, timedelta
    from nova.core.tasks import TaskStore
    store = TaskStore(agent.paths.tasks_file)
    today = datetime.now()
    store.add("Invoice bhejna",
              due=(today - timedelta(days=1)).strftime("%Y-%m-%d"))
    store.add("Demo check", due=today.strftime("%Y-%m-%d"))
    window = MainWindow(agent=agent, authenticated=True)
    window.resize(1920, 1080)
    window.show()
    settle(app, 2.4)
    window._set_state("listening")
    folder = Path(tempfile.mkdtemp()) / "orders"
    folder.mkdir()
    (folder / "a.txt").write_text("order 1 urgent\n", encoding="utf-8")
    (folder / "b.md").write_text("note urgent\n", encoding="utf-8")
    (folder / "c.log").write_text("urgent urgent urgent\n", encoding="utf-8")
    reply = agent.handle_text(
        f"keyword watch banao: jab folder '{folder}' mein "
        "'urgent' aaye sirf .txt .md files mein to reminder "
        "naya urgent order aaya")
    assert "Extension filter: sirf .txt/.md" in reply, reply
    assert "'urgent' 2 dafa hai" in reply, reply
    (folder / "c.log").write_text("urgent " * 9, encoding="utf-8")
    (folder / "d.md").write_text("urgent please\n", encoding="utf-8")
    reply2 = agent.handle_text("keyword watch check")
    assert "fire hua" in reply2 and "1 naye" in reply2, reply2
    window._set_state("listening")
    settle(app, 0.6)
    bar = window.chat_area.verticalScrollBar()
    bar.setValue(max(0, bar.maximum() - int(bar.pageStep()*0.55)))
    settle(app, 0.3)
    window.wave_bg.set_phase(3.1)
    path = SHOT_DIR / "day26-keyword-extension-filter.png"
    window.grab().save(str(path))
    print(f"saved {path}")
    window.resize(1366, 768)
    settle(app, 0.8)
    bar = window.chat_area.verticalScrollBar()
    bar.setValue(max(0, bar.maximum() - int(bar.pageStep()*1.55)))
    settle(app, 0.3)
    window._set_state("listening")
    window.wave_bg.set_phase(3.1)
    path2 = SHOT_DIR / "day26-keyword-extension-filter-1366.png"
    window.grab().save(str(path2))
    print(f"saved {path2}")
    window.close()
    print("SHOOT KEYWORD EXTENSION FILTER: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
