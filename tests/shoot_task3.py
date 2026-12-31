"""Task3 fixes screenshot runner (2026-12-23).

Boots the dashboard offline with a local test account and saves
1920 + 1366 grabs (dashboard, notes, gesture, profile, settings)
into ~/workspace/nova-v2/verify-stonic-front/.

Run:
  LD_LIBRARY_PATH=$HOME/workspace/nova-v2/qtlibs \
  QT_QPA_PLATFORM=offscreen \
  ~/workspace/nova-v2/qt-shot-venv/bin/python tests/shoot_task3.py
"""
import os
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication

from nova.agent import Agent
from nova.auth import AccountStore
from nova.gui.overlays import ProfileOverlay, SettingsOverlay
from nova.gui.theme import load_fonts
from nova.gui.window import FALLBACK_PICKS, MainWindow
from nova.paths import NovaPaths
from nova.plugins import first_run_greeting

SHOT_DIR = Path("/home/hatch/workspace/nova-v2/verify-stonic-front")
SHOT_DIR.mkdir(parents=True, exist_ok=True)


def settle(app, secs=0.45):
    end = time.time() + secs
    while time.time() < end:
        app.processEvents()
        time.sleep(0.03)
    app.processEvents()


def main() -> int:
    MainWindow._fetch_picks = staticmethod(
        lambda: list(FALLBACK_PICKS))
    app = QApplication(sys.argv)
    load_fonts(app)
    agent = Agent(paths=NovaPaths(Path(tempfile.mkdtemp())))
    AccountStore(agent.paths.base / "account.json").create(
        "Muhammad", "Rizwan", "muhammad@example.com", "password123",
        about="Weblitex founder — web aur AI services",
        country="Pakistan", timezone="Asia/Karachi")
    agent.config.set("profile", "first_name", value="Muhammad")
    agent.config.set("profile", "last_name", value="Rizwan")
    agent.keystore.save_key("<redacted>")
    first_run_greeting.mark_first_run_done(agent.session_memory())
    agent.config.set("voice", "auto_start", value=False)
    window = MainWindow(agent=agent, authenticated=True)
    window.show()
    for w_px, h_px, tag in ((1920, 1080, "1920"), (1366, 768, "1366")):
        window.resize(w_px, h_px)
        window._set_right_tab("voice")
        window._set_hub_tab("visual")
        settle(app)
        window.grab().save(str(SHOT_DIR / f"task3-dashboard-{tag}.png"))
        window._set_right_tab("notes")
        settle(app, 0.25)
        window.grab().save(str(SHOT_DIR / f"task3-notes-{tag}.png"))
        window._set_right_tab("voice")
        window._set_hub_tab("gesture")
        settle(app, 0.25)
        window.grab().save(str(SHOT_DIR / f"task3-gesture-{tag}.png"))
        window._set_hub_tab("visual")
    # Hover state on the first Your World card (single border).
    window.resize(1920, 1080)
    settle(app)
    card = window.pick_cards[0]
    from PyQt6.QtCore import QEvent, QPointF, Qt
    from PyQt6.QtGui import QEnterEvent
    app.sendEvent(card, QEnterEvent(QPointF(10, 10), QPointF(10, 10),
                                    QPointF(10, 10)))
    card.setAttribute(Qt.WidgetAttribute.WA_UnderMouse, True)
    settle(app, 0.2)
    window.grab().save(str(SHOT_DIR / "task3-hover-1920.png"))
    # Profile detail + Settings (profile / voice pages).
    prof = ProfileOverlay(window, agent)
    prof.show()
    settle(app, 0.25)
    prof.grab().save(str(SHOT_DIR / "task3-profile.png"))
    prof.close()
    for page in ("profile", "voice", "privacy"):
        dlg = SettingsOverlay(window, agent, page=page)
        dlg.show()
        settle(app, 0.25)
        dlg.grab().save(str(SHOT_DIR / f"task3-settings-{page}.png"))
        dlg.close()
    print("saved task3 screenshots to", SHOT_DIR)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
