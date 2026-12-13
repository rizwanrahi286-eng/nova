"""Smart Memory tests — Day 2 daily upgrade (2026-12-13).

Run: python3 -m pytest tests/test_smart_memory.py -q
 or: python3 tests/test_smart_memory.py
"""

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from nova.paths import NovaPaths
from nova.plugins import BUILTIN_NAMES, PluginRunner, smart_memory as sm


def _session(tmp):
    paths = NovaPaths(Path(tmp) / "nova-data")
    paths.ensure()
    return {"paths": paths}, paths


def test_plugin_registered():
    assert "smart_memory" in BUILTIN_NAMES
    assert "smart_memory" in PluginRunner().names()


def test_learn_roman_urdu_and_english():
    with tempfile.TemporaryDirectory() as tmp:
        session, _ = _session(tmp)
        assert "Yaad kar liya" in sm.learn(session, "Mera naam Muhammad hai")
        assert "Yaad kar liya" in sm.learn(session, "Main Umerkot mein rehta hoon")
        assert "Yaad kar liya" in sm.learn(session, "Mujhe chai pasand hai")
        assert "Yaad kar liya" in sm.learn(session, "I work as a web developer")
        profile = sm.profile_text(session)
        assert "muhammad" in profile and "umerkot" in profile
        assert "chai" in profile and "web developer" in profile


def test_single_value_updates_not_duplicates():
    with tempfile.TemporaryDirectory() as tmp:
        session, _ = _session(tmp)
        sm.learn(session, "Main Karachi mein rehta hoon")
        sm.learn(session, "Main Umerkot mein rehta hoon")
        rows = sm._load(session)
        cities = [r for r in rows if r["category"] == "city"]
        assert len(cities) == 1 and "umerkot" in cities[0]["fact"]


def test_secret_refused_and_question_not_learned():
    with tempfile.TemporaryDirectory() as tmp:
        session, _ = _session(tmp)
        msg = sm.learn(session, "Yaad rakho ke mera password abc123 hai")
        assert "secret" in msg and sm._load(session) == []
        assert sm.extract_facts("Mujhe chai pasand hai?") == []


def test_recall_honest_and_forget():
    with tempfile.TemporaryDirectory() as tmp:
        session, _ = _session(tmp)
        sm.learn(session, "Mujhe cricket pasand hai")
        assert "cricket" in sm.recall(session, "cricket")
        assert "kuch yaad nahi" in sm.recall(session, "football")
        assert "Bhool gaya" in sm.forget(session, "cricket")
        assert sm._load(session) == []


def test_agent_intents_route_to_smart_memory():
    with tempfile.TemporaryDirectory() as tmp:
        from nova.agent import Agent
        agent = Agent(paths=NovaPaths(Path(tmp) / "nova-data"))
        reply = agent.handle_text("Yaad rakho ke meri agency Weblitex hai")
        assert "Yaad kar liya" in reply, reply
        reply2 = agent.handle_text("Mere baare mein kya yaad hai")
        assert "Smart Memory" in reply2 and "weblitex" in reply2, reply2


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print(f"PASS {name}")
    print("ALL PASS")
