"""Proactive Pulse tests — Day 1 daily upgrade (2026-12-12).

Run: python3 -m pytest tests/test_proactive_pulse.py -q
 or: python3 tests/test_proactive_pulse.py
"""

import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from nova.core.tasks import TaskStore
from nova.paths import NovaPaths
from nova.plugins import BUILTIN_NAMES, PluginRunner, proactive_pulse as pulse

NOW = datetime(2026, 12, 12, 21, 0)


def _session(tmp):
    paths = NovaPaths(Path(tmp) / "nova-data")
    paths.ensure()
    return {"paths": paths}, paths


def _seed(paths):
    store = TaskStore(paths.tasks_file)
    overdue = store.add("Client ko invoice bhejna",
                        due=(NOW - timedelta(days=3)).strftime("%Y-%m-%d"))
    today = store.add("Distribution demo check",
                      due=NOW.strftime("%Y-%m-%d"))
    doing = store.add("Nova voice test")
    store.set_status(doing["id"], "doing")
    done = store.add("Purana kaam")
    store.set_status(done["id"], "done")
    return overdue, today, doing, done


def test_plugin_registered():
    assert "proactive_pulse" in BUILTIN_NAMES
    assert "proactive_pulse" in PluginRunner().names()


def test_scan_ranks_overdue_first_and_ignores_done():
    with tempfile.TemporaryDirectory() as tmp:
        session, paths = _session(tmp)
        overdue, today, doing, done = _seed(paths)
        result = pulse.scan(session, NOW)
        titles = [r["title"] for r in result["ranked"]]
        assert titles[0] == overdue["title"], titles
        assert titles[1] == today["title"], titles
        assert done["title"] not in titles
        assert len(result["overdue"]) == 1
        assert len(result["due_today"]) == 1
        assert result["focus"][0]["reasons"]


def test_pulse_text_and_activity_log():
    with tempfile.TemporaryDirectory() as tmp:
        session, paths = _session(tmp)
        _seed(paths)
        text = pulse.pulse_text(session, NOW)
        assert "Nova Pulse" in text and "Overdue: 1" in text
        assert "Aaj ka focus" in text
        feed = pulse.activity_feed(session)
        assert len(feed) == 1 and feed[0]["overdue"] == 1
        assert "Activity" in pulse.activity_text(session)


def test_snooze_excludes_alert_but_counts_it():
    with tempfile.TemporaryDirectory() as tmp:
        session, paths = _session(tmp)
        overdue, *_ = _seed(paths)
        msg = pulse.snooze_task(session, overdue["id"], hours=4, now=NOW)
        assert "snooze" in msg
        result = pulse.scan(session, NOW + timedelta(hours=1))
        assert all(r["id"] != overdue["id"] for r in result["ranked"])
        assert len(result["snoozed"]) == 1
        # After the snooze expires the alert returns.
        later = pulse.scan(session, NOW + timedelta(hours=5))
        assert any(r["id"] == overdue["id"] for r in later["ranked"])


def test_empty_pulse_is_honest():
    with tempfile.TemporaryDirectory() as tmp:
        session, _paths = _session(tmp)
        text = pulse.pulse_text(session, NOW)
        assert "koi open task nahi" in text
        assert "khaali" in pulse.focus_text(session, NOW)


def test_agent_intent_routes_to_pulse():
    with tempfile.TemporaryDirectory() as tmp:
        from nova.agent import Agent
        paths = NovaPaths(Path(tmp) / "nova-data")
        agent = Agent(paths=paths)
        _seed(paths)
        reply = agent.handle_text("Nova pulse check karo")
        assert "Nova Pulse" in reply, reply
        reply2 = agent.handle_text("aaj focus kya hai")
        assert "focus" in reply2.lower(), reply2


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print(f"PASS {name}")
    print("ALL PASS")
