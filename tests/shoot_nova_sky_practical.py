"""Nova Sky practical + Awareness recording (2026-12-21).

Real MainWindow (offscreen Qt), real agent, real demo desktop.
Fake voice only (no mic/Gemini in this machine). Scenes are
grabbed after each real task, captioned, and encoded to MP4.

Run:
  LD_LIBRARY_PATH=$HOME/workspace/nova-v2/qtlibs \
  QT_QPA_PLATFORM=offscreen \
  ~/workspace/nova-v2/qt-shot-venv/bin/python \
      tests/shoot_nova_sky_practical.py
"""
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, "/home/hatch/workspace/nova-v2/nova-clean")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image, ImageDraw, ImageFont
from PyQt6.QtWidgets import QApplication

from nova.agent import Agent
from nova.auth import AccountStore
from nova.gui import window as window_mod
from nova.gui.overlays import DemoDesktopOverlay
from nova.gui.window import FALLBACK_PICKS, MainWindow
from nova.paths import NovaPaths
from nova.plugins import computer_control, first_run_greeting

OUT = Path("/home/hatch/workspace/nova-v2")
FRAMES = OUT / "nova-sky-practical-frames-20261221"
FRAMES.mkdir(parents=True, exist_ok=True)
W, H = 1600, 900


class FakeVoiceConversation:
    def __init__(self, api_key, system_instruction="", voice_name="Aoede",
                 mode="hands_free", **_kw):
        self.mode, self.state, self.is_active = mode, "idle", False
        self.on_state = self.on_error = self.on_transcript = None
        self.on_level = self.on_text = None

    def start(self):
        self.is_active, self.state = True, "listening"
        if self.on_state:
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


def settle(app, seconds=0.7):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(0.04)
    app.processEvents()


def font(size):
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


scenes = []  # (png path, caption, seconds)


def capture(app, widget, name, caption, seconds=3.0):
    settle(app, 0.6)
    raw = FRAMES / f"{name}-raw.png"
    widget.grab().save(str(raw))
    img = Image.open(raw).convert("RGB")
    canvas = Image.new("RGB", (W, H), (5, 5, 8))
    img.thumbnail((W, H - 110))
    canvas.paste(img, ((W - img.width) // 2, 0))
    d = ImageDraw.Draw(canvas)
    d.rectangle([0, H - 110, W, H], fill=(8, 18, 32))
    d.rectangle([0, H - 110, W, H - 106], fill=(0, 200, 240))
    d.text((36, H - 82), caption, font=font(34), fill=(255, 255, 255))
    out = FRAMES / f"{name}.png"
    canvas.save(out)
    scenes.append((out, caption, seconds))
    print("scene", name, caption)
    return out


def close_overlays(app):
    for w in app.topLevelWidgets():
        if isinstance(w, DemoDesktopOverlay):
            w.close()
    settle(app, 0.3)


def overlay(app):
    settle(app, 0.6)
    for w in app.topLevelWidgets():
        if isinstance(w, DemoDesktopOverlay) and w.isVisible():
            return w
    return None


def main():
    MainWindow._fetch_picks = staticmethod(lambda: list(FALLBACK_PICKS))
    window_mod.VoiceConversation = FakeVoiceConversation
    app = QApplication(sys.argv)
    agent = Agent(paths=NovaPaths(Path(tempfile.mkdtemp())))
    store = AccountStore(agent.paths.base / "account.json")
    store.create("Muhammad", "Rizwan", "m@example.com", "password123",
                 about="tester", country="Pakistan")
    agent.config.set("profile", "first_name", value="Muhammad")
    agent.config.set("profile", "last_name", value="Rizwan")
    agent.keystore.save_key("fake-key-for-demo-recording")
    agent._model_tried = True  # no real Gemini here: local brain only
    agent._model = None
    first_run_greeting.mark_first_run_done(agent.session_memory())

    window = MainWindow(agent=agent, authenticated=True)
    window.resize(W, H)
    window.show()
    settle(app, 1.2)

    # 1 dashboard + Awareness ON (real engine)
    assert agent.awareness.enabled
    capture(app, window, "01-dashboard-awareness-on",
            "1. Nova dashboard — Awareness ON (real engine)", 3)

    # 2 stuck message -> Awareness suggestion in reply
    reply = agent.handle_text("mera code error de raha hai, atak gaya hun")
    assert "Awareness" in reply, reply
    capture(app, window, "02-awareness-suggestion",
            "2. Atak gaye? Awareness khud madad suggest karti hai", 3.5)

    # 3 Awareness OFF via top-bar toggle = privacy, context cleared
    window.awareness_btn.setChecked(False)
    settle(app)
    assert not agent.awareness.enabled
    assert agent.awareness.snapshot()["events"] == 0
    capture(app, window, "03-awareness-off-privacy",
            "3. Awareness OFF — privacy mode, context clear", 3.5)

    # 4 back ON
    window.awareness_btn.setChecked(True)
    settle(app)
    assert agent.awareness.enabled
    capture(app, window, "04-awareness-on-again",
            "4. Awareness dobara ON — context watch chal rahi hai", 3)

    # 5 Nova Sky button -> annotated demo desktop (Notepad task)
    window.nova_sky_btn.click()
    ov = overlay(app)
    assert ov is not None, "Nova Sky overlay nahi khula"
    capture(app, ov, "05-nova-sky-notepad",
            "5. Nova Sky: Notepad khola, likha, Save — har step annotate", 4)
    close_overlays(app)

    # 6 calculator task
    reply = agent.handle_text("demo par calculator kholo 25+17")
    assert "42" in reply, reply
    ov = overlay(app)
    capture(app, ov or window, "06-nova-sky-calculator",
            "6. Nova Sky task: Calculator 25+17 = 42 verify", 4)
    close_overlays(app)

    # 7 mail send = sensitive, approval pause
    reply = agent.handle_text(
        "demo par mail kholo, message likho invoice tayyar hai "
        "aur bhej do")
    state = computer_control.load_state(agent.session_memory())
    assert state.get("pending_plan"), reply
    ov = overlay(app)
    capture(app, ov or window, "07-mail-approval-pause",
            "7. Mail Send par ruk gayi — pehle aapki approval", 4)
    close_overlays(app)
    capture(app, window, "08-approval-ask",
            "8. Safety Guard: bhejun ya nahi? Aap faisla karein", 3.5)

    # 9 approve -> resumes, demo mail sent
    reply = agent.handle_text("approve karo")
    state = computer_control.load_state(agent.session_memory())
    assert state.get("mail_sent"), reply
    ov = overlay(app)
    capture(app, ov or window, "09-mail-sent-after-approval",
            "9. Approve ke baad hi demo mail bheja gaya", 4)
    close_overlays(app)

    # 10 final status
    reply = agent.handle_text("awareness status")
    assert "Awareness ON" in reply, reply
    capture(app, window, "10-final-status",
            "10. Awareness ON + Nova Sky practical — mukammal", 3.5)

    # contact sheet of screenshots
    thumbs = []
    for path, _cap, _s in scenes:
        im = Image.open(path)
        im.thumbnail((520, 293))
        thumbs.append(im)
    sheet = Image.new("RGB", (520 * 2, 293 * 5), (5, 5, 8))
    for i, im in enumerate(thumbs):
        sheet.paste(im, ((i % 2) * 520, (i // 2) * 293))
    sheet_path = OUT / "nova-sky-practical-screenshots-20261221.png"
    sheet.save(sheet_path)
    print("sheet", sheet_path)

    # encode MP4 (concat demuxer, per-scene durations)
    list_file = FRAMES / "concat.txt"
    with open(list_file, "w") as f:
        for path, _cap, secs in scenes:
            f.write(f"file '{path}'\nduration {secs}\n")
        f.write(f"file '{scenes[-1][0]}'\n")
    mp4 = OUT / "nova-sky-practical-20261221.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i",
         str(list_file), "-vf", "fps=30,format=yuv420p",
         "-c:v", "libx264", "-preset", "medium", "-crf", "20",
         str(mp4)], check=True, capture_output=True, text=True)
    print("mp4", mp4, mp4.stat().st_size)
    window.close()
    print("SHOOT NOVA SKY PRACTICAL: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
