"""Trace View tests — Day 22 (2026-12-30, Kalmex reel khayal).

Run: python3 -m pytest tests/test_trace_view.py -q
 or: python3 tests/test_trace_view.py
"""

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from nova import __version__
from nova.agent import Agent
from nova.config import Config
from nova.gemini_client import FALLBACK_TEXT_MODEL, GeminiError
from nova.paths import NovaPaths
from nova.plugins import BUILTIN_NAMES, PluginRunner
from nova.plugins import evidence_guard as eg
from nova.plugins import trace_view as tv


def _session(tmp):
    paths = NovaPaths(Path(tmp) / "nova-data")
    paths.ensure()
    config = Config(paths.config_file)
    config.load()
    return {"paths": paths, "config": config}, paths


def test_plugin_registered_and_version():
    assert "trace_view" in BUILTIN_NAMES
    assert "trace_view" in PluginRunner().names()
    assert len(BUILTIN_NAMES) == 34
    assert __version__ == "0.32.0"


def test_trace_records_steps_and_evidence():
    with tempfile.TemporaryDirectory() as tmp:
        session, _ = _session(tmp)
        trace = tv.Trace(session, "aaj ka plan batao")
        trace.step("sawal", "Sawal mila")
        trace.step("model", "Model ne jawab diya",
                   model="gemini-3.5-flash-lite")
        row = trace.finish("done", "plan tayyar hai")
        assert row["outcome"] == "done"
        assert row["fallback_used"] is False
        assert tv.last_trace(session)["id"] == row["id"]
        # Evidence Guard mein wohi saboot entry.
        entries = eg.entries(session)
        assert any(e["target"] == f"trace:{row['id']}"
                   and e["outcome"] == "done" and e["proof"]
                   for e in entries)
        board = tv.render_text(row)
        assert "●" in board and "gemini-3.5-flash-lite" in board


def test_failed_step_red_and_fallback_flag():
    with tempfile.TemporaryDirectory() as tmp:
        session, _ = _session(tmp)
        trace = tv.Trace(session, "calendar dekho")
        trace.step("model", "Pehla model jawab nahi de saka",
                   status="failed", model="gemini-3.5-flash-lite")
        trace.step("fallback", "Dusre model ne kaam sambhala",
                   model=FALLBACK_TEXT_MODEL)
        row = trace.finish("done", "jawab mil gaya")
        assert row["fallback_used"] is True
        board = tv.render_text(row)
        assert "🔴" in board and "fallback hua" in board
        assert FALLBACK_TEXT_MODEL in board


def test_secret_redacted_in_trace():
    with tempfile.TemporaryDirectory() as tmp:
        session, _ = _session(tmp)
        trace = tv.Trace(session, "key AIzaSyABCDEFGHIJKLMNOP1234 hai")
        row = trace.finish("done", "ok")
        assert "AIzaSyABCDEFGHIJKLMNOP1234" not in str(row)


class _FailingModel:
    model = "gemini-3.5-flash-lite"
    api_key = "test-key-not-real"

    def generate(self, prompt, system=""):
        raise GeminiError("model unavailable test")


def test_agent_fallback_actually_sambhalta_hai(monkeypatch=None):
    with tempfile.TemporaryDirectory() as tmp:
        _, paths = _session(tmp)
        agent = Agent(paths=paths)
        agent._model = _FailingModel()
        agent._model_tried = True

        class _OkFallback:
            def __init__(self, api_key, model=""):
                self.model = model

            def generate(self, prompt, system=""):
                return "fallback jawab"

        import nova.agent as agent_mod
        real = agent_mod.GeminiText
        agent_mod.GeminiText = _OkFallback
        try:
            trace = tv.Trace(agent.session_memory(), "sawal")
            agent._trace = trace
            answer = agent._generate_with_fallback("sawal")
            row = trace.finish("done", answer)
        finally:
            agent_mod.GeminiText = real
            agent._trace = None
        assert answer == "fallback jawab"
        kinds = [(s["kind"], s["status"]) for s in row["steps"]]
        assert ("model", "failed") in kinds
        assert ("fallback", "done") in kinds
        assert row["fallback_used"] is True


def test_both_models_fail_trace_failed():
    with tempfile.TemporaryDirectory() as tmp:
        _, paths = _session(tmp)
        agent = Agent(paths=paths)
        agent._model = _FailingModel()
        agent._model_tried = True

        class _FailFallback:
            def __init__(self, api_key, model=""):
                self.model = model

            def generate(self, prompt, system=""):
                raise GeminiError("fallback bhi band")

        import nova.agent as agent_mod
        real = agent_mod.GeminiText
        agent_mod.GeminiText = _FailFallback
        try:
            trace = tv.Trace(agent.session_memory(), "sawal")
            agent._trace = trace
            try:
                agent._generate_with_fallback("sawal")
                raise AssertionError("error aana chahiye tha")
            except GeminiError:
                pass
            row = trace.finish("failed", "dono band")
        finally:
            agent_mod.GeminiText = real
            agent._trace = None
        assert row["outcome"] == "failed"
        assert ("fallback", "failed") in [
            (s["kind"], s["status"]) for s in row["steps"]]


def test_agent_routing_trace_dikhao():
    with tempfile.TemporaryDirectory() as tmp:
        _, paths = _session(tmp)
        agent = Agent(paths=paths)
        trace = tv.Trace(agent.session_memory(), "plan batao")
        trace.step("model", "Model ne jawab diya",
                   model="gemini-3.5-flash-lite")
        trace.finish("done", "plan tayyar")
        seen = []
        agent.on_trace = seen.append
        reply = agent.handle_text("trace dikhao")
        assert "Trace" in reply and "plan batao" in reply
        assert seen and seen[0]["question"] == "plan batao"
        reply2 = agent.handle_text("asal mein kya kiya")
        assert "Trace" in reply2
        reply3 = agent.handle_text("trace list")
        assert "Pichli traces" in reply3


def test_empty_status_honest():
    with tempfile.TemporaryDirectory() as tmp:
        session, _ = _session(tmp)
        out = tv.run({"action": "last"}, session_memory=session)
        assert "abhi koi trace record nahi" in out


if __name__ == "__main__":
    for name, fn in sorted(dict(globals()).items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print(f"PASS {name}")
    print("All trace view tests passed.")
