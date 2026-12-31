"""Memory Profile v2 tests — Day 12 daily upgrade (2026-12-23).

Run: python3 -m pytest tests/test_memory_profile.py -q
"""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from nova.paths import NovaPaths
from nova.plugins import BUILTIN_NAMES, PluginRunner
from nova.plugins import context_engine, memory_profile as mp
from nova.plugins import smart_memory as sm


def _session(tmp):
    paths = NovaPaths(Path(tmp) / "nova-data")
    paths.ensure()
    return {"paths": paths}


def _seed(session):
    sm.learn(session, "Mera naam Muhammad hai")
    sm.learn(session, "Main Umerkot mein rehta hoon")
    sm.learn(session, "Mujhe chai pasand hai")


def test_plugin_registered():
    assert "memory_profile" in BUILTIN_NAMES
    assert "memory_profile" in PluginRunner().names()


def test_topics_grouped_with_ids():
    with tempfile.TemporaryDirectory() as tmp:
        s = _session(tmp); _seed(s)
        out = mp.topics_text(s)
        assert "Memory Profile v2" in out and "[Naam]" in out
        assert "[Shehar]" in out and "[Pasand]" in out
        assert "learning ON" in out


def test_correct_fact_in_place():
    with tempfile.TemporaryDirectory() as tmp:
        s = _session(tmp); _seed(s)
        out = mp.correct(s, "umerkot -> Karachi")
        assert "Theek kar diya" in out
        rows = sm._load(s)
        assert len(rows) == 3
        city = [r for r in rows if r["category"] == "city"][0]
        assert "Karachi" in city["fact"] and city["corrections"] == 1
        assert "nahi mila" in mp.correct(s, "lahore -> Multan")


def test_mute_excluded_from_context():
    with tempfile.TemporaryDirectory() as tmp:
        s = _session(tmp); _seed(s)
        assert "chai" in context_engine.context_instruction(s)
        assert "Muted" in mp.run({"action": "mute", "query": "chai"}, session_memory=s)
        ctx = context_engine.context_instruction(s)
        assert "chai" not in ctx and "umerkot" in ctx
        assert "Unmuted" in mp.run({"action": "unmute", "query": "chai"}, session_memory=s)
        assert "chai" in context_engine.context_instruction(s)


def test_pause_blocks_learning_resume_restores():
    with tempfile.TemporaryDirectory() as tmp:
        s = _session(tmp)
        assert "PAUSED" in mp.set_paused(s, True)
        out = sm.learn(s, "Mujhe coffee pasand hai")
        assert "paused" in out and sm._load(s) == []
        assert "ON" in mp.set_paused(s, False)
        assert "Yaad kar liya" in sm.learn(s, "Mujhe coffee pasand hai")


def test_export_import_roundtrip_and_secret_refused():
    with tempfile.TemporaryDirectory() as tmp:
        s = _session(tmp); _seed(s)
        exported = mp.export_text(s)
        payload = exported.split("\n", 1)[1]
        with tempfile.TemporaryDirectory() as tmp2:
            s2 = _session(tmp2)
            out = mp.import_text(s2, payload)
            assert "3 naye facts" in out and len(sm._load(s2)) == 3
            again = mp.import_text(s2, payload)
            assert "0 naye facts" in again  # duplicates skip
            bad = json.dumps({"facts": [
                {"category": "note", "fact": "mera password abc hai"}]})
            out = mp.import_text(s2, bad)
            assert "1 secret refused" in out and len(sm._load(s2)) == 3
        assert "sahi JSON nahi" in mp.import_text(s, "not json")


def test_health_and_secret_correction_refused():
    with tempfile.TemporaryDirectory() as tmp:
        s = _session(tmp); _seed(s)
        out = mp.health_text(s)
        assert "3 facts" in out and "Duplicates: 0" in out
        assert "secret" in mp.correct(s, "chai -> mera password xyz")
