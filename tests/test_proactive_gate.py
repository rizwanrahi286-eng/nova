"""Proactive Gate tests — Day 23 daily upgrade (2026-12-31).

Run: python3 -m pytest tests/test_proactive_gate.py -q
 or: python3 tests/test_proactive_gate.py
"""

import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from nova import __version__
from nova.core.tasks import TaskStore
from nova.paths import NovaPaths
from nova.plugins import BUILTIN_NAMES, PluginRunner
from nova.plugins import proactive_gate as pg

NOW = datetime(2026, 12, 31, 8, 0)


def _session(tmp):
    paths = NovaPaths(Path(tmp) / "nova-data")
    paths.ensure()
    return {"paths": paths}, paths


def _seed_overdue(paths):
    store = TaskStore(paths.tasks_file)
    store.add("Invoice bhejna",
              due=(NOW - timedelta(days=1)).strftime("%Y-%m-%d"))


def test_plugin_registered_and_version():
    assert "proactive_gate" in BUILTIN_NAMES
    assert "proactive_gate" in PluginRunner().names()
    assert len(BUILTIN_NAMES) == 34
    assert __version__ == "0.33.0"


def test_login_rundown_once_per_day():
    with tempfile.TemporaryDirectory() as tmp:
        session, _ = _session(tmp)
        first = pg.login_check(session, NOW)
        assert "login rundown" in first and "Morning Rundown" in first
        # Dobara login usi din: repeat nahi.
        assert pg.login_check(session, NOW + timedelta(hours=2)) == ""
        # Agle din phir aati hai.
        nxt = pg.login_check(session, NOW + timedelta(days=1))
        assert "Morning Rundown" in nxt


def test_quiet_mode_login_only_when_urgent():
    with tempfile.TemporaryDirectory() as tmp:
        session, paths = _session(tmp)
        assert "quiet" in pg.set_mode(session, "quiet")
        assert pg.login_check(session, NOW) == ""
        # Date mark nahi hui — urgent aate hi usi din dikhti hai.
        _seed_overdue(paths)
        text = pg.login_check(session, NOW + timedelta(hours=1))
        assert "Urgent" in text and "Invoice bhejna" in text


def test_login_off_and_on():
    with tempfile.TemporaryDirectory() as tmp:
        session, _ = _session(tmp)
        assert "OFF" in pg.set_login(session, False)
        assert pg.login_check(session, NOW) == ""
        assert "ON" in pg.set_login(session, True)
        assert "Morning Rundown" in pg.login_check(session, NOW)


def test_nudge_cooldown_and_duplicate_guard():
    with tempfile.TemporaryDirectory() as tmp:
        session, paths = _session(tmp)
        _seed_overdue(paths)
        first = pg.nudge_check(session, NOW)
        assert "nudge" in first and "overdue" in first
        # Wohi urgent, cooldown (balanced 4h) ke andar: dobara nahi.
        assert pg.nudge_check(session, NOW + timedelta(hours=1)) == ""
        # Cooldown ke baad phir ja sakti hai.
        again = pg.nudge_check(session, NOW + timedelta(hours=5))
        assert "nudge" in again


def test_quiet_mode_never_nudges_active_shorter_cooldown():
    with tempfile.TemporaryDirectory() as tmp:
        session, paths = _session(tmp)
        _seed_overdue(paths)
        pg.set_mode(session, "quiet")
        assert pg.nudge_check(session, NOW) == ""
        pg.set_mode(session, "active")
        assert "nudge" in pg.nudge_check(session, NOW)
        assert pg.nudge_check(session,
                              NOW + timedelta(minutes=30)) == ""
        assert "nudge" in pg.nudge_check(
            session, NOW + timedelta(hours=2))


def test_bad_mode_refused_and_status():
    with tempfile.TemporaryDirectory() as tmp:
        session, _ = _session(tmp)
        assert "samajh nahi" in pg.set_mode(session, "turbo")
        assert pg.load_state(session)["mode"] == "balanced"
        status = pg.status_text(session)
        assert "balanced" in status and "Login rundown: ON" in status


def test_run_actions_and_agent_routing():
    with tempfile.TemporaryDirectory() as tmp:
        session, paths = _session(tmp)
        out = pg.run({"action": "set_mode", "text": "khamosh"},
                     session_memory=session)
        assert "quiet" in out
        out = pg.run({"action": "login_off"}, session_memory=session)
        assert "OFF" in out
        from nova.agent import Agent
        agent = Agent(paths=paths)
        assert "Proactive Gate" in agent.handle_text(
            "proactive gate status")
        assert "active" in agent.handle_text("nudge mode active")
        assert "ON" in agent.handle_text("login rundown on")


if __name__ == "__main__":
    for name, fn in sorted(dict(globals()).items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print(f"PASS {name}")
    print("ALL PASS")
