"""Nova front v6 — screenshot + fit-check runner.

Boots the dashboard (after auth, the way run_gui does it) and, for
each --sizes entry, resizes, lets the deferred responsive settle
passes run, asserts the v6 fit contract (hub 01-04 inside, no centre
scrollbar, pick cards not squeezed, no pill/Terminate overlap) and
saves a grab into ~/workspace/nova-v2/verify-stonic-front/.

DPI scaling: run with QT_SCALE_FACTOR=1.25/1.5 in the environment and
pass the LOGICAL size (1536x864 / 1280x720 for a 1920x1080 physical
screen); the grab comes out at 1920x1080 physical px.

  QT_QPA_PLATFORM=offscreen <venv>/bin/python tests/shoot_front_v6.py
      [--sizes 1366x768,1920x1080,2560x1440] [--tag v6] [--check-only]
      [--with-auth]  (with-auth also grabs the sign-up card at the
      first size — used for the 150% run)

Run: QT_QPA_PLATFORM=offscreen <venv>/bin/python tests/shoot_front_v6.py
"""
import argparse
import os
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, "/home/hatch/workspace/nova-v2/nova-clean")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication

from nova.agent import Agent
from nova.gui.window import MainWindow
from nova.paths import NovaPaths

SHOT_DIR = Path("/home/hatch/workspace/nova-v2/verify-stonic-front")
SHOT_DIR.mkdir(parents=True, exist_ok=True)


def check_fits(window, w_px, h_px, tag=""):
    """The v6 fit contract; raises AssertionError on any violation."""
    bar = window._centre_scroll.verticalScrollBar()
    assert bar.maximum() == 0, (
        f"[{tag}] centre scrollbar at {w_px}x{h_px} (max {bar.maximum()})")
    assert not bar.isVisible(), f"[{tag}] centre scrollbar visible"
    for i, btn in enumerate(window.hub_suggestions):
        assert btn.isVisible(), f"[{tag}] hub line {i + 1} hidden"
        br = btn.mapTo(window, btn.rect().bottomRight())
        assert br.y() <= window.height() - 2, (
            f"[{tag}] hub line {i + 1} clipped at {w_px}x{h_px}")
        assert btn.height() >= btn.fontMetrics().height(), (
            f"[{tag}] hub line {i + 1} squeezed")
    hub_br = window.hub.mapTo(window, window.hub.rect().bottomRight())
    assert hub_br.y() <= window.height() - 2, f"[{tag}] hub clipped"
    pill_br = window.status_pill.mapTo(
        window, window.status_pill.rect().bottomRight())
    term_top = window.terminate_btn.mapTo(
        window, window.terminate_btn.rect().topLeft())
    assert pill_br.y() <= term_top.y(), (
        f"[{tag}] status pill overlaps Terminate row")
    for c in window.pick_cards:
        assert c.height() >= c.sizeHint().height() - 2, (
            f"[{tag}] pick card squeezed: {c.height()} < "
            f"{c.sizeHint().height()}")
    for name, btn in window.rail_buttons.items():
        assert btn.fontMetrics().horizontalAdvance(btn.text()) \
            <= btn.width() - 8, (
            f"[{tag}] rail {name} text clipped: '{btn.text()}' in a "
            f"{btn.width()}px button")
        assert name in btn.text(), f"[{tag}] rail {name} lost its name"
    for tab in (window.tab_voice, window.tab_notes):
        assert tab.fontMetrics().horizontalAdvance(tab.text()) \
            <= tab.width() - 4, (
            f"[{tag}] right tab '{tab.text()}' clipped")
    return True


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sizes", default="1366x768,1920x1080,2560x1440")
    ap.add_argument("--tag", default="v6")
    ap.add_argument("--check-only", action="store_true")
    ap.add_argument("--with-auth", action="store_true")
    args = ap.parse_args()
    sizes = [tuple(int(v) for v in s.split("x"))
             for s in args.sizes.split(",") if s.strip()]
    scale = os.environ.get("QT_SCALE_FACTOR", "1")

    app = QApplication(sys.argv)
    if args.with_auth:
        from nova.gui.auth_window import AuthWindow
        agent_a = Agent(paths=NovaPaths(Path(tempfile.mkdtemp())))
        auth = AuthWindow(agent_a)
        auth.show()
        app.processEvents()
        w_px, h_px = sizes[0]
        auth.resize(w_px, h_px)
        # Pump the event loop in small steps (not one long sleep):
        # the card's 700ms entrance animation only advances while
        # the loop runs, and the grab must catch its settled state.
        for _ in range(15):
            time.sleep(0.1)
            app.processEvents()
        name = f"front-{args.tag}-auth-{w_px}x{h_px}.png"
        auth.grab().save(str(SHOT_DIR / name))
        print(f"auth shot: {name} "
              f"({auth.grab().width()}x{auth.grab().height()} px)")
        auth.close()

    agent = Agent(paths=NovaPaths(Path(tempfile.mkdtemp())))
    agent.keystore.save_key("AIzaTestKey1234567890")
    # Front tests: no auto voice (Step 1.1) in these boots.
    agent.config.set("voice", "auto_start", value=False)
    window = MainWindow(agent=agent, authenticated=True)
    window.show()
    app.processEvents()
    time.sleep(0.8)
    app.processEvents()
    for w_px, h_px in sizes:
        window.resize(w_px, h_px)
        for _ in range(10):
            time.sleep(0.1)
            app.processEvents()
        assert (window.width(), window.height()) == (w_px, h_px), (
            f"window did not resize to {w_px}x{h_px}")
        check_fits(window, w_px, h_px, tag=f"{args.tag}@{scale}x")
        grab = window.grab()
        name = f"front-{args.tag}-{w_px}x{h_px}.png"
        if not args.check_only:
            grab.save(str(SHOT_DIR / name))
        print(f"OK {w_px}x{h_px} (scale {scale}x, grab "
              f"{grab.width()}x{grab.height()} px)"
              + ("" if args.check_only else f" -> {name}"))
    window.close()
    print("SHOOT V6: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
