"""Step 1 voice — screenshot runner (listening + speaking).

Boots the REAL MainWindow offline (fallback picks, first-run done,
fake key) with a fake VoiceConversation injected, drives the UI
into:
  1. listening — user transcript bubble + real mic level, and
  2. speaking  — Nova transcript bubble + real model level,
at 1920x1080, saving:
  ~/workspace/nova-v2/verify-stonic-front/step1-voice-listening.png
  ~/workspace/nova-v2/verify-stonic-front/step1-voice-speaking.png
Then resizes to 1366x768, checks fit (voice controls + hub inside,
nothing cut/overlapping, no centre scrollbar) and saves
step1-voice-1366.png.

Compare against the Stonic reference front
(~/workspace/user/media_library/image/image-b3f05861.png): same
layout/panels/figure/hub, slim voice row above the input, centre
Terminate/PTT row visible while voice is live.

Run:
  LD_LIBRARY_PATH=$HOME/workspace/nova-v2/qtlibs \
  QT_QPA_PLATFORM=offscreen \
  ~/workspace/nova-v2/qt-shot-venv/bin/python tests/shoot_step1_voice.py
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
from nova.gui import window as window_mod
from nova.gui.window import FALLBACK_PICKS, MainWindow
from nova.paths import NovaPaths
from nova.plugins import first_run_greeting

SHOT_DIR = Path("/home/hatch/workspace/nova-v2/verify-stonic-front")
SHOT_DIR.mkdir(parents=True, exist_ok=True)


class FakeVoiceConversation:
    """Minimal contract fake so the shoot is fully offline."""

    instances = []

    def __init__(self, api_key, system_instruction="",
                 voice_name="Aoede", mode="hands_free", **_kw):
        self.mode = mode
        self.state = "idle"
        self.is_active = False
        self.on_state = self.on_error = self.on_transcript = None
        self.on_level = self.on_text = None
        FakeVoiceConversation.instances.append(self)

    def start(self):
        self.on_state("connecting")
        self.is_active = True
        self.state = "listening"
        self.on_state("listening")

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


def check_fit(window, tag):
    """Voice controls + hub fully inside; nothing cut/overlapping."""
    assert window._mic_row.isVisible(), f"[{tag}] mic row hidden"
    assert window._ctl_row.isVisible(), f"[{tag}] ctl row hidden"
    for name, btn in (("mic", window.mic_btn),
                      ("hands_free", window.hands_free_btn),
                      ("interrupt", window.interrupt_btn),
                      ("terminate", window.terminate_btn),
                      ("ptt", window.ptt)):
        assert btn.isVisible(), f"[{tag}] {name} hidden"
        br = btn.mapTo(window, btn.rect().bottomRight())
        tl = btn.mapTo(window, btn.rect().topLeft())
        assert 0 <= tl.x() and br.x() <= window.width(), \
            f"[{tag}] {name} overflows horizontally"
        assert 0 <= tl.y() and br.y() <= window.height(), \
            f"[{tag}] {name} overflows vertically"
        assert btn.fontMetrics().horizontalAdvance(btn.text()) \
            <= btn.width(), f"[{tag}] {name} text clipped"
    hub_br = window.hub.mapTo(window, window.hub.rect().bottomRight())
    assert hub_br.y() <= window.height() - 2, f"[{tag}] hub clipped"
    bar = window._centre_scroll.verticalScrollBar()
    assert bar.maximum() == 0, \
        f"[{tag}] centre scrollbar (max {bar.maximum()})"
    pill_br = window.status_pill.mapTo(
        window, window.status_pill.rect().bottomRight())
    panel_br = window.figure_panel.mapTo(
        window, window.figure_panel.rect().bottomRight())
    assert pill_br.y() <= panel_br.y(), \
        f"[{tag}] status pill escapes figure panel"
    print(f"FIT OK [{tag}] {window.width()}x{window.height()}")


def main() -> int:
    MainWindow._fetch_picks = staticmethod(
        lambda: list(FALLBACK_PICKS))
    window_mod.VoiceConversation = FakeVoiceConversation

    app = QApplication(sys.argv)
    agent = Agent(paths=NovaPaths(Path(tempfile.mkdtemp())))
    agent.keystore.save_key("fake-key-for-step1-screenshots")
    first_run_greeting.mark_first_run_done(agent.session_memory())
    window = MainWindow(agent=agent, authenticated=True)
    window.resize(1920, 1080)
    window.show()
    settle(app)

    # Start voice from the always-visible slim row (hands-free on).
    window.hands_free_btn.setChecked(True)
    window.mic_btn.click()
    settle(app, 0.6)
    fake = FakeVoiceConversation.instances[-1]
    assert window.state_chip.text() == "LISTENING", \
        window.state_chip.text()

    # 1) Listening: user transcript bubble + mic level.
    fake.on_transcript("Assalam alaikum Nova, aaj ka plan batao",
                       "user", True)
    fake.on_level(0.75, "mic")
    settle(app, 0.5)
    check_fit(window, "listening@1920x1080")
    path = SHOT_DIR / "step1-voice-listening.png"
    window.grab().save(str(path))
    print(f"saved {path}")

    # 2) Speaking: Nova transcript bubble + model level.
    fake.on_state("speaking")
    fake.on_transcript(
        "Wa alaikum assalam Muhammad! Aaj ka plan simple hai — "
        "pehle EY course, phir Weblitex ke clients.",
        "model", True)
    fake.on_level(0.85, "model")
    settle(app, 0.5)
    assert window.state_chip.text() == "SPEAKING"
    check_fit(window, "speaking@1920x1080")
    path = SHOT_DIR / "step1-voice-speaking.png"
    window.grab().save(str(path))
    print(f"saved {path}")

    # 3) Smaller screen fit: 1366x768, voice still live.
    window.resize(1366, 768)
    settle(app, 1.0)
    assert (window.width(), window.height()) == (1366, 768)
    check_fit(window, "speaking@1366x768")
    path = SHOT_DIR / "step1-voice-1366.png"
    window.grab().save(str(path))
    print(f"saved {path}")

    window.close()
    print("SHOOT STEP1 VOICE: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
