"""Nova front v7 — screenshot + fit-check runner.

Boots the dashboard (after auth, the way run_gui does it) and, for
each --sizes entry, resizes, lets the deferred responsive settle
passes run, asserts the v7 fit contract (hub 01-04 inside, no centre
scrollbar, pick cards not squeezed, IDLE right panel empty, no
mic/Terminate row in idle, status pill inside the figure panel) and
saves a grab into ~/workspace/nova-v2/verify-stonic-front/.

The boot is OFFLINE by design: the live picks fetch is patched to
return the built-in fallback picks (the real no-network behaviour),
and the first-run greeting is marked done first — so the grab shows
the approved front-v7 mockup state: the exact three fallback picks
(Pakistan IT exports / AI software margins / Godzilla Minus Zero)
and an empty IDLE chat board (SYSTEM READY, no capability bullets).

DPI scaling: run with QT_SCALE_FACTOR=1.25/1.5 in the environment and
pass the LOGICAL size (1536x864 / 1280x720 for a 1920x1080 physical
screen); the grab comes out at 1920x1080 physical px and is saved as
front-v7-real-1920-125.png / front-v7-real-1920-150.png.

  QT_QPA_PLATFORM=offscreen <venv>/bin/python tests/shoot_front_v7.py
      [--sizes 1366x768,1920x1080,2560x1440] [--tag v7-real]
      [--check-only]

Run: QT_QPA_PLATFORM=offscreen <venv>/bin/python tests/shoot_front_v7.py
"""
import argparse
import os
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, "/home/hatch/workspace/nova-v2/nova-clean")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication, QLabel

from nova.agent import Agent
from nova.gui.window import FALLBACK_PICKS, HUB_SUGGESTIONS, MainWindow
from nova.paths import NovaPaths
from nova.plugins import first_run_greeting

SHOT_DIR = Path("/home/hatch/workspace/nova-v2/verify-stonic-front")
SHOT_DIR.mkdir(parents=True, exist_ok=True)


def check_fits(window, w_px, h_px, tag=""):
    """The v7 fit contract; raises AssertionError on any violation."""
    bar = window._centre_scroll.verticalScrollBar()
    assert bar.maximum() == 0, (
        f"[{tag}] centre scrollbar at {w_px}x{h_px} (max {bar.maximum()})")
    assert not bar.isVisible(), f"[{tag}] centre scrollbar visible"
    # Hub suggestions: the exact four mockup lines, fully inside.
    texts = [t for t in HUB_SUGGESTIONS]
    for i, btn in enumerate(window.hub_suggestions):
        assert btn.isVisible(), f"[{tag}] hub line {i + 1} hidden"
        br = btn.mapTo(window, btn.rect().bottomRight())
        assert br.y() <= window.height() - 2, (
            f"[{tag}] hub line {i + 1} clipped at {w_px}x{h_px}")
        assert btn.height() >= btn.fontMetrics().height(), (
            f"[{tag}] hub line {i + 1} squeezed")
        assert texts[i] in btn.text(), (
            f"[{tag}] hub line {i + 1} is not the mockup line: "
            f"{btn.text()!r}")
    hub_br = window.hub.mapTo(window, window.hub.rect().bottomRight())
    assert hub_br.y() <= window.height() - 2, f"[{tag}] hub clipped"
    # Status pill must sit inside the figure panel (it never
    # overlaps the Terminate/PTT row — which is hidden in idle).
    pill_br = window.status_pill.mapTo(
        window, window.status_pill.rect().bottomRight())
    panel_br = window.figure_panel.mapTo(
        window, window.figure_panel.rect().bottomRight())
    assert pill_br.y() <= panel_br.y(), (
        f"[{tag}] status pill escapes the figure panel")
    assert not window._ctl_row.isVisible(), \
        f"[{tag}] Terminate/PTT row visible in idle"
    assert window._mic_row.isVisible(), \
        f"[{tag}] mic row hidden in idle (Step 1: always reachable)"
    # IDLE right panel: SYSTEM READY, no chat bubbles at all.
    assert window.state_chip.text() == "SYSTEM READY", (
        f"[{tag}] state chip is {window.state_chip.text()!r}, not idle")
    assert window.chat_layout.count() == 1, (
        f"[{tag}] chat board not empty in idle "
        f"({window.chat_layout.count()} items)")
    # Pick cards: the exact three fallback picks, never squeezed.
    titles = []
    for c in window.pick_cards:
        assert c.height() >= c.sizeHint().height() - 2, (
            f"[{tag}] pick card squeezed: {c.height()} < "
            f"{c.sizeHint().height()}")
        labels = [w.text() for w in c.findChildren(QLabel)]
        titles.append(labels[0] if labels else "")
    assert titles == [p["title"] for p in FALLBACK_PICKS], (
        f"[{tag}] pick cards are not the mockup three: {titles}")
    # Rail buttons: full text fits inside the button (the 1366px /
    # 150% screenshots clipped MEMORY/CHARACTER/SETTING).
    for name, btn in window.rail_buttons.items():
        assert btn.fontMetrics().horizontalAdvance(btn.text()) \
            <= btn.width() - 8, (
            f"[{tag}] rail {name} text clipped: '{btn.text()}' in a "
            f"{btn.width()}px button")
        assert name in btn.text(), f"[{tag}] rail {name} lost its name"
    # Right-panel header: VOICE/NOTES tabs fully readable, never
    # squeezed until the text clips at the panel edge.
    for tab in (window.tab_voice, window.tab_notes):
        assert tab.fontMetrics().horizontalAdvance(tab.text()) \
            <= tab.width() - 4, (
            f"[{tag}] right tab '{tab.text()}' clipped")
    # Rail, figure, globe and input all visible and inside.
    for name, widget in (("rail", window.rail_frame),
                         ("figure", window.figure),
                         ("globe", window.globe),
                         ("input", window.input)):
        assert widget.isVisible(), f"[{tag}] {name} hidden"
        br = widget.mapTo(window, widget.rect().bottomRight())
        assert br.x() <= window.width(), \
            f"[{tag}] {name} overflows right"
        assert br.y() <= window.height(), \
            f"[{tag}] {name} overflows bottom"
    return True


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sizes", default="1366x768,1920x1080,2560x1440")
    ap.add_argument("--tag", default="v7-real")
    ap.add_argument("--check-only", action="store_true")
    args = ap.parse_args()
    sizes = [tuple(int(v) for v in s.split("x"))
             for s in args.sizes.split(",") if s.strip()]
    scale = float(os.environ.get("QT_SCALE_FACTOR", "1"))

    # Offline boot (see the module docstring): the live picks fetch
    # returns the fallback picks, exactly as a no-network boot does.
    MainWindow._fetch_picks = staticmethod(
        lambda: list(FALLBACK_PICKS))

    app = QApplication(sys.argv)
    agent = Agent(paths=NovaPaths(Path(tempfile.mkdtemp())))
    agent.keystore.save_key("<redacted>")
    # No first-run greeting / capabilities bubbles: the grab must
    # show the IDLE board (SYSTEM READY, empty chat).
    first_run_greeting.mark_first_run_done(agent.session_memory())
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
        if scale != 1:
            # Physical grab is 1920 wide: name it by the physical
            # width + the scale (front-v7-real-1920-125.png).
            name = f"front-{args.tag}-1920-{int(scale * 100)}.png"
        else:
            name = f"front-{args.tag}-{w_px}.png"
        if not args.check_only:
            grab.save(str(SHOT_DIR / name))
        print(f"OK {w_px}x{h_px} (scale {scale}x, grab "
              f"{grab.width()}x{grab.height()} px)"
              + ("" if args.check_only else f" -> {name}"))
    window.close()
    print("SHOOT V7: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
