"""Morning Rundown tests — Day 20 daily upgrade (2026-12-30).

Run: python3 -m pytest tests/test_morning_rundown.py -q
 or: python3 tests/test_morning_rundown.py
"""

import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from nova import __version__
from nova.core.tasks import TaskStore
from nova.paths import NovaPaths
from nova.plugins import (BUILTIN_NAMES, PluginRunner, agent_inbox,
                          morning_rundown as mr, routines,
                          safety_guard)

NOW = datetime(2026, 12, 30, 8, 0)


def _session(tmp):
    paths = NovaPaths(Path(tmp) / "nova-data")
    paths.ensure()
    return {"paths": paths}, paths


def _seed_tasks(paths):
    store = TaskStore(paths.tasks_file)
    store.add("Invoice bhejna",
              due=(NOW - timedelta(days=2)).strftime("%Y-%m-%d"))
    store.add("Demo check", due=NOW.strftime("%Y-%m-%d"))
    store.add("Report likhna")


def test_plugin_registered_and_version():
    assert "morning_rundown" in BUILTIN_NAMES
    assert "morning_rundown" in PluginRunner().names()
    assert len(BUILTIN_NAMES) == 34
    assert __version__ == "0.33.0"


def test_quiet_when_nothing_urgent():
    with tempfile.TemporaryDirectory() as tmp:
        session, _ = _session(tmp)
        assert mr.nudge_text(session, NOW) == ""
        text = mr.rundown_text(session, NOW)
        assert "Koi urgent cheez nahi" in text
        assert "Morning Rundown" in text


def test_urgent_first_overdue_and_focus():
    with tempfile.TemporaryDirectory() as tmp:
        session, paths = _session(tmp)
        _seed_tasks(paths)
        text = mr.rundown_text(session, NOW)
        assert "Urgent (1)" in text
        assert "Overdue:" in text and "Invoice bhejna" in text
        assert "Aaj ka focus" in text
        assert "Aaj due: 1" in text
        assert text.index("Urgent") < text.index("Aaj ka focus")
        assert "1 overdue" in mr.nudge_text(session, NOW)


def test_pending_approval_and_inbox_needs_input():
    with tempfile.TemporaryDirectory() as tmp:
        session, _ = _session(tmp)
        safety_guard.request_approval(
            session, "message bhejo client ko", "send")
        agent_inbox.add_task(session, "Poster banana")
        agent_inbox.ask(session, "inbox 1: rang kaun sa?")
        text = mr.rundown_text(session, NOW)
        assert "Approval pending" in text
        assert "jawab chahiye" in text
        nudge = mr.nudge_text(session, NOW)
        assert "approval pending" in nudge
        assert "inbox sawal" in nudge
        # Rundown khud approval consume nahi karti.
        assert safety_guard.pending(session) is not None


def test_working_and_next_scheduled():
    with tempfile.TemporaryDirectory() as tmp:
        session, _ = _session(tmp)
        agent_inbox.add_task(session, "Video render")
        agent_inbox.set_status(session, "inbox 1", "working")
        routines.create_routine(
            session, "roz subah 9 baje pulse check-in", now=NOW)
        text = mr.rundown_text(session, NOW)
        assert "Chal raha hai (1)" in text
        assert "Agla scheduled" in text
        assert "Pulse check-in" in text


def test_rundown_routine_kind_runs():
    with tempfile.TemporaryDirectory() as tmp:
        session, paths = _session(tmp)
        _seed_tasks(paths)
        msg = routines.create_routine(
            session, "roz subah 8 baje morning rundown", now=NOW)
        assert "Morning Rundown" in msg
        saved = routines.load_routines(session)
        assert saved[-1]["kind"] == "rundown"
        out = routines.run_now(session, f"routine {saved[-1]['id']}",
                               now=NOW)
        assert "Morning Rundown" in out


def test_run_actions_and_status():
    with tempfile.TemporaryDirectory() as tmp:
        session, _ = _session(tmp)
        assert "khamosh" in mr.run(
            {"action": "quiet_check"}, session_memory=session)
        assert "Morning Rundown on hai" in mr.run(
            {"action": "status"}, session_memory=session)
        assert "Morning Rundown" in mr.run(
            {"action": "rundown"}, session_memory=session)


def test_agent_routing():
    from nova.agent import Agent
    with tempfile.TemporaryDirectory() as tmp:
        agent = Agent(paths=NovaPaths(Path(tmp) / "nova-data"))
        reply = agent.handle_text("morning rundown")
        assert "Morning Rundown" in reply
        reply = agent.handle_text("quiet check")
        assert "Quiet check" in reply


if __name__ == "__main__":
    import traceback
    tests = [(n, f) for n, f in sorted(globals().items())
             if n.startswith("test_") and callable(f)]
    failed = 0
    for name, fn in tests:
        try:
            fn()
            print(f"PASS {name}")
        except Exception:
            failed += 1
            print(f"FAIL {name}")
            traceback.print_exc()
    print(f"{len(tests) - failed}/{len(tests)} passed")
    raise SystemExit(1 if failed else 0)
