"""Home Dashboard tests — Day 25 (2026-12-31)."""
import sys, tempfile
from datetime import datetime
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from nova import __version__
from nova.config import Config
from nova.paths import NovaPaths
from nova.plugins import home_dashboard as hd

def _session(tmp):
    paths = NovaPaths(Path(tmp) / "nova-data"); paths.ensure()
    config = Config(paths.config_file); config.load()
    return {"paths": paths, "config": config}

def test_version():
    assert __version__ == "0.31.0"

def test_greeting_by_time():
    assert hd.greeting(datetime(2026, 12, 31, 8)) == "Subah bakhair"
    assert hd.greeting(datetime(2026, 12, 31, 15)) == "Dopahar bakhair"
    assert hd.greeting(datetime(2026, 12, 31, 19)) == "Shaam bakhair"
    assert hd.greeting(datetime(2026, 12, 31, 23)) == "Raat bakhair"

def test_dashboard_data_and_text_empty_day():
    with tempfile.TemporaryDirectory() as tmp:
        s = _session(tmp)
        d = hd.dashboard_data(s, datetime(2026, 12, 31, 9, 0))
        assert d["greeting"] == "Subah bakhair"
        assert "31 December 2026" in d["date_line"]
        assert d["urgent"] == 0
        text = hd.dashboard_text(s, datetime(2026, 12, 31, 9, 0))
        assert "Nova Home" in text and "Urgent kuch nahi" in text
        assert "Agenda" in text and "Background" in text

def test_dashboard_shows_team_decision_and_activity():
    with tempfile.TemporaryDirectory() as tmp:
        s = _session(tmp)
        d = hd.dashboard_data(s)
        # Team board seed: CEO faisla pending pehli dafa
        assert d["team_decision_pending"] is True
        assert any("Team:" in a["label"] for a in d["activity"])
        assert "team dikhao" in hd.dashboard_text(s)

def test_notes_summary_flags_followups():
    notes = ("Aaj client se meeting hui, website ka design pasand aaya. "
             "Kal unhein quotation bhejna hai. "
             "Payment confirm karna hai bank se. "
             "Office mein chai achi thi aur mausam saaf tha.")
    out = hd.notes_summary(notes)
    assert "Notes Summary" in out
    assert "Follow-up (2)" in out
    assert "quotation bhejna" in out
    assert "Payment confirm" in out

def test_notes_summary_short_and_no_followup():
    assert "bohat chhoti" in hd.notes_summary("hi")
    out = hd.notes_summary(
        "Aaj ka din acha guzra. Sab kaam waqt par ho gaya. "
        "Team khush thi aur mahaul pur-sukoon raha.")
    assert "koi line flag nahi" in out

def test_plugin_registered_and_routing():
    from nova.plugins import PluginRunner
    assert "home_dashboard" in PluginRunner().names()
    from nova.agent import Agent
    with tempfile.TemporaryDirectory() as tmp:
        paths = NovaPaths(Path(tmp) / "nova-data"); paths.ensure()
        agent = Agent(paths=paths)
        seen = []
        agent.on_home = seen.append
        out = agent.handle_text("home dashboard")
        assert "Nova Home" in out
        assert seen and "greeting" in seen[0]
        out = agent.handle_text(
            "notes summary: Meeting achi rahi aur design pasand aaya. "
            "Kal report bhejna hai client ko.")
        assert "Follow-up" in out and "report bhejna" in out

if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn(); print("PASS", name)
