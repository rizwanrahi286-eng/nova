"""7-Agent Team Board tests — Day 24 (2026-12-31)."""
import sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from nova import __version__
from nova.config import Config
from nova.paths import NovaPaths
from nova.plugins import persona_hub as ph

def _session(tmp):
    paths = NovaPaths(Path(tmp) / "nova-data"); paths.ensure()
    config = Config(paths.config_file); config.load()
    return {"paths": paths, "config": config}

def test_version():
    assert __version__ == "0.32.0"

def test_seven_cards_seeded_ceo_decision_pending():
    with tempfile.TemporaryDirectory() as tmp:
        data = ph.team_board_data(_session(tmp))
        assert [c["name"] for c in data["cards"]] == [
            "CEO", "Product Manager", "Designer", "Developer",
            "Tester", "Marketer", "Support"]
        assert data["cards"][0]["state"] == "faisla_chahiye"
        assert data["decision_pending"] is True
        text = ph.team_board(_session(tmp))
        assert "Approval gate" in text and "team approve" in text

def test_approve_gate_releases_developer():
    with tempfile.TemporaryDirectory() as tmp:
        s = _session(tmp)
        out = ph.run({"action": "team_approve"}, session_memory=s)
        assert "approve ho gaya" in out
        data = ph.team_board_data(s)
        assert data["decision_pending"] is False
        dev = [c for c in data["cards"] if c["key"] == "developer"][0]
        assert dev["state"] == "working"

def test_reject_and_no_pending():
    with tempfile.TemporaryDirectory() as tmp:
        s = _session(tmp)
        ph.run({"action": "team_reject"}, session_memory=s)
        assert ph.team_board_data(s)["decision_pending"] is False
        assert "Koi faisla pending nahi" in ph.run(
            {"action": "team_approve"}, session_memory=s)

def test_agent_update_persists_and_validates():
    with tempfile.TemporaryDirectory() as tmp:
        s = _session(tmp)
        ph.run({"action": "agent_update",
                "text": "tester|working|Click test chal raha"},
               session_memory=s)
        card = [c for c in ph.team_board_data(s)["cards"]
                if c["key"] == "tester"][0]
        assert card["state"] == "working"
        assert "Click test" in card["summary"]
        assert "Agent nahi mila" in ph.agent_update(s, "x|done|y")
        assert "State options" in ph.agent_update(s, "ceo|bad|y")

def test_agent_routing_team_dikhao():
    from nova.agent import Agent
    with tempfile.TemporaryDirectory() as tmp:
        paths = NovaPaths(Path(tmp) / "nova-data"); paths.ensure()
        agent = Agent(paths=paths)
        seen = []
        agent.on_team = seen.append
        out = agent.handle_text("team dikhao")
        assert "7-Agent Team Board" in out
        assert seen and len(seen[0]["cards"]) == 7
        out = agent.handle_text("agent status")
        assert "CEO" in out

if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn(); print("PASS", name)
