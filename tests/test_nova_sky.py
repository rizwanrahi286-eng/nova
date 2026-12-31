"""Nova Sky rebuild tests (2026-12-22): activation phrases,
overlay states/bubbles/approval, responsive layout."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from nova.nova_sky import parse_sky_command


def test_activation_phrases():
    for text in ("Hey Nova activate Sky", "open Sky",
                 "Nova Sky kholo", "activate nova sky",
                 "sky kholo", "Nova, open sky"):
        r = parse_sky_command(text)
        assert r and r["action"] == "activate", text


def test_activation_with_task():
    r = parse_sky_command("Hey Nova activate Sky aur brave kholo")
    assert r["action"] == "activate"
    assert "brave" in r["task"]


def test_deactivate():
    for text in ("close Sky", "Sky band karo", "stop nova sky"):
        r = parse_sky_command(text)
        assert r and r["action"] == "deactivate", text


def test_non_sky_ignored():
    assert parse_sky_command("brave kholo") is None
    assert parse_sky_command("aasman sky blue hai") is None


def test_overlay_states_and_approval():
    from PyQt6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from nova.gui.nova_sky import NovaSkyOverlay
    sky = NovaSkyOverlay()
    sky.resize(1366, 768)
    sky.show()
    app.processEvents()
    for state in ("listening", "working", "approval", "done"):
        sky.set_state(state)
        assert sky._state == state
    sky.add_bubble("user", "brave kholo")
    sky.add_bubble("nova", "Brave khol diya.")
    decided = []
    sky.show_approval("Send: email bhejun?", decided.append)
    assert sky._approval.isVisible()
    sky._decide(True)
    assert decided == [True]
    assert not sky._approval.isVisible()
    sky.move_cursor(500, 300, "Yahan click karungi")
    assert sky._cursor_visible
    # Responsive: pill/input/bubbles inside both sizes.
    for w, h in ((1366, 768), (1920, 1080)):
        sky.resize(w, h)
        app.processEvents()
        assert sky._pill.right() <= w
        assert sky._input.geometry().right() <= w
        assert sky._bubbles.geometry().right() <= w
    sky.close_sky()
