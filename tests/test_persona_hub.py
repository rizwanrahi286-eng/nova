"""Persona Hub tests — Day 21 (2026-12-30, Hermes study patterns).

Run: python3 -m pytest tests/test_persona_hub.py -q
 or: python3 tests/test_persona_hub.py
"""

import sys
import tempfile
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from nova import __version__
from nova.config import Config
from nova.paths import NovaPaths
from nova.plugins import (BUILTIN_NAMES, PluginRunner, agent_inbox,
                          persona_hub as ph)

NOW = datetime(2026, 12, 30, 21, 0)


def _session(tmp):
    paths = NovaPaths(Path(tmp) / "nova-data")
    paths.ensure()
    config = Config(paths.config_file)
    config.load()
    return {"paths": paths, "config": config}, paths


def test_plugin_registered_and_version():
    assert "persona_hub" in BUILTIN_NAMES
    assert "persona_hub" in PluginRunner().names()
    assert len(BUILTIN_NAMES) == 34
    assert __version__ == "0.33.0"


def test_default_style_is_ceo():
    # Muhammad verdict 2026-12-30: pehla style CEO rakho.
    with tempfile.TemporaryDirectory() as tmp:
        session, _ = _session(tmp)
        assert ph.style(session) == "ceo"
        assert "reporting" in ph.greeting(session, NOW)
        # Style badalna ab bhi kaam karta hai.
        ph.set_style(session, "dost")
        assert ph.style(session) == "dost"
        ph.set_style(session, "ceo")
        assert ph.style(session) == "ceo"


def test_personality_styles_and_greeting():
    with tempfile.TemporaryDirectory() as tmp:
        session, _ = _session(tmp)
        out = ph.set_style(session, "butler")
        assert "Butler" in out and "sir" in out
        assert ph.style(session) == "butler"
        assert "Shaam bakhair" in ph.greeting(session, NOW.replace(hour=19))
        out = ph.set_style(session, "ceo")
        assert "CEO" in out
        assert "galat" not in ph.set_style(session, "dost").lower()
        assert "samajh nahi" in ph.set_style(session, "pirate")


def test_assistant_name():
    with tempfile.TemporaryDirectory() as tmp:
        session, _ = _session(tmp)
        assert ph.assistant_name(session) == "Nova"
        out = ph.set_name(session, "Jarvis")
        assert "Jarvis" in out
        assert ph.assistant_name(session) == "Jarvis"
        assert "Jarvis" in ph.greeting(session, NOW)


def test_voice_reply_modes():
    with tempfile.TemporaryDirectory() as tmp:
        session, _ = _session(tmp)
        assert ph.voice_mode(session) == "always"
        assert ph.should_speak(session, "chat")
        ph.set_voice_mode(session, "voice_only")
        assert not ph.should_speak(session, "chat")
        assert ph.should_speak(session, "voice")
        ph.set_voice_mode(session, "off")
        assert not ph.should_speak(session, "voice")
        assert session["config"].get("voice", "voice_replies") is False
        ph.set_voice_mode(session, "always")
        assert ph.should_speak(session, "chat")


def test_skill_note_needs_approval():
    with tempfile.TemporaryDirectory() as tmp:
        session, _ = _session(tmp)
        ph.record_task(session, "Invoice bhejna", NOW)
        ph.record_task(session, "Invoice bhejna", NOW)
        out = ph.record_task(session, "Invoice bhejna", NOW)
        assert "PENDING" in out and "Approval ke baghair" in out
        assert "pending" in ph.skill_list(session)
        # dobara record par duplicate note nahi banta
        ph.record_task(session, "Invoice bhejna", NOW)
        assert ph.skill_list(session).count("Invoice bhejna") == 1
        out = ph.run({"action": "skill_approve", "text": "1"},
                     session_memory=session)
        assert "active" in out
        assert "[active]" in ph.skill_list(session)


def test_skill_reject():
    with tempfile.TemporaryDirectory() as tmp:
        session, _ = _session(tmp)
        for _ in range(3):
            ph.record_task(session, "Report likhna", NOW)
        out = ph.run({"action": "skill_reject", "text": "1"},
                     session_memory=session)
        assert "reject" in out
        assert "[rejected]" in ph.skill_list(session)


def test_team_view_board():
    with tempfile.TemporaryDirectory() as tmp:
        session, _ = _session(tmp)
        agent_inbox.add_task(session, "Demo tayyar karo")
        agent_inbox.ask(session, "inbox 1 sawal: Demo kab bhejun? options: aaj | kal")
        for _ in range(3):
            ph.record_task(session, "Invoice bhejna", NOW)
        board = ph.team_view(session, NOW)
        assert "Team View" in board
        assert "Needs Input — aap ka jawab (1)" in board
        assert "Demo tayyar karo" in board
        assert "Skill note #1" in board
        assert "approval ka intezar" in board


def test_agent_routing_and_personality_instruction():
    with tempfile.TemporaryDirectory() as tmp:
        session, paths = _session(tmp)
        from nova.agent import Agent
        agent = Agent(paths=paths, config=session["config"])
        out = agent._answer("personality butler karo", "roman_urdu")
        assert "Butler" in out
        assert "butler" in agent.personality_instruction().lower()
        out = agent._answer("tumhara naam Jarvis rakho", "roman_urdu")
        assert "Jarvis" in out
        assert "Jarvis" in agent.personality_instruction()
        out = agent._answer("voice reply off karo", "roman_urdu")
        assert "off" in out
        assert not ph.should_speak(agent.session_memory(), "voice")
        out = agent._answer("team view dikhao", "roman_urdu")
        # Day 24: team view ab 7-agent cards board hai.
        assert "7-Agent Team Board" in out


if __name__ == "__main__":
    for name, fn in sorted(dict(globals()).items()):
        if name.startswith("test_"):
            fn()
            print(f"PASS {name}")
    print("all persona hub tests passed")
