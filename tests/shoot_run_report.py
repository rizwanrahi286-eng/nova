"""Nova Run Report screenshot — real MainWindow, listening
state, "aaj ki report" reply in chat (1920 + 1366 responsive
check). Seeded with real routine / template automation /
trigger runs from today, so the report shows real local
records (summary, pending approval, next scheduled).

Run:
  LD_LIBRARY_PATH=$HOME/workspace/nova-v2/qtlibs \
  QT_QPA_PLATFORM=offscreen \
  ~/workspace/nova-v2/qt-shot-venv/bin/python \
  tests/shoot_run_report.py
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
from nova.plugins import (chain_templates, event_triggers,
                          first_run_greeting, routines,
                          template_automations)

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
    assert __version__ == "0.19.0", __version__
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
    sm = agent.session_memory()
    # Seed aaj ke asal runs (direct module calls — chat mein
    # sirf report wali command dikhegi).
    routines.create_routine(
        sm, "routine banao: roz subah 9 baje pulse check-in")
    routines.run_now(sm, "routine 1 chalao")
    chain_templates.save_template(
        sm, "invoice",
        "note mein '{message}' likho, calculator par "
        "{amount}+{tax} karo, phir mail mein note aur jawab "
        "bhej do")
    template_automations.create_automation(
        sm, "template invoice roz subah 9 baje chalao "
            "message=Assalamualaikum, amount=100, tax=17")
    # Send step approval par rukega — report mein pending
    # approval saaf dikhega.
    template_automations.run_now(
        sm, "template automation 1 chalao")
    orders = Path("/tmp/orders.txt")
    orders.write_text("order 1\n", encoding="utf-8")
    event_triggers.create_trigger(
        sm, "trigger banao: jab file '/tmp/orders.txt' change "
            "ho to reminder orders update hue")
    orders.write_text("order 1\norder 2\n", encoding="utf-8")
    st = orders.stat()
    os.utime(orders, ns=(st.st_atime_ns,
                         st.st_mtime_ns + 1_000_000))
    event_triggers.check_triggers(sm)
    reply = agent.handle_text("aaj ki report")
    assert "Nova Run Report" in reply, reply
    assert "total runs 3" in reply, reply
    assert "Approval pending hai" in reply, reply
    assert "Agla scheduled" in reply, reply
    # handle_text already emits the reply bubbles via the window.
    window._set_state("listening")
    settle(app, 0.5)
    bar = window.chat_area.verticalScrollBar()
    bar.setValue(bar.maximum())
    settle(app, 0.3)
    window.wave_bg.set_phase(3.1)
    path = SHOT_DIR / "day14-run-report.png"
    window.grab().save(str(path))
    print(f"saved {path}")
    window.resize(1366, 768)
    settle(app, 0.8)
    bar = window.chat_area.verticalScrollBar()
    # Report bubble viewport se lambi hai — header + summary
    # dikhane ke liye thoda upar scroll (tail scrollbar se).
    bar.setValue(max(0, bar.maximum() - 390))
    settle(app, 0.3)
    window._set_state("listening")
    window.wave_bg.set_phase(3.1)
    path2 = SHOT_DIR / "day14-run-report-1366.png"
    window.grab().save(str(path2))
    print(f"saved {path2}")
    window.close()
    print("SHOOT RUN REPORT: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
