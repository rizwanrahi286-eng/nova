"""Nova Agent Inbox tests (v0.21.0, Alma-inspired own code)."""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nova.paths import NovaPaths
from nova.plugins import agent_inbox as ai


def sm():
    return {"paths": NovaPaths(Path(tempfile.mkdtemp()))}


def test_add_and_inbox_order():
    s = sm()
    assert "add ho gaya" in ai.run(
        {"action": "add", "text": "inbox kaam add karo: poster"},
        session_memory=s)
    ai.run({"action": "add", "text": "inbox kaam add karo: caption"},
           session_memory=s)
    ai.run({"action": "ask",
            "text": "inbox 2 sawal: bhej dun? options: Bhejo | Ruko"},
           session_memory=s)
    out = ai.run({"action": "list"}, session_memory=s)
    assert out.index("Needs Input") < out.index("Working")
    assert "[1] Bhejo" in out and "[2] Ruko" in out


def test_answer_by_number_and_word():
    s = sm()
    ai.run({"action": "add", "text": "inbox kaam add karo: poster"},
           session_memory=s)
    ai.run({"action": "ask", "text": "inbox 1 sawal: bhej dun?"},
           session_memory=s)
    out = ai.run({"action": "answer", "text": "inbox 1 jawab 1"},
                 session_memory=s)
    assert "Approve" in out and "Working" in out
    # dobara jawab nahi — wait nahi kar raha
    assert "wait nahi" in ai.run(
        {"action": "answer", "text": "inbox 1 jawab 2"},
        session_memory=s)


def test_queue_surfaces_on_done():
    s = sm()
    ai.run({"action": "add", "text": "inbox kaam add karo: poster"},
           session_memory=s)
    ai.run({"action": "queue",
            "text": "inbox 1 queue: phir caption likho"},
           session_memory=s)
    out = ai.run({"action": "done", "text": "inbox 1 done"},
                 session_memory=s)
    assert "caption likho" in out
    assert "Working" in ai.run({"action": "list"}, session_memory=s)


def test_prompt_apps():
    s = sm()
    assert "save ho gaya" in ai.run(
        {"action": "prompt_save",
         "text": "prompt app save karo daily report: nova report"},
        session_memory=s)
    assert "daily report" in ai.run(
        {"action": "prompt_list"}, session_memory=s)
    assert "nova report" in ai.run(
        {"action": "prompt_run",
         "text": "prompt app chalao daily report"},
        session_memory=s)
    assert "nahi mila" in ai.run(
        {"action": "prompt_run", "text": "prompt app chalao xyz"},
        session_memory=s)


def test_export_history_clear():
    s = sm()
    ai.run({"action": "add", "text": "inbox kaam add karo: poster"},
           session_memory=s)
    ai.run({"action": "done", "text": "inbox 1 done"},
           session_memory=s)
    assert "export ho gaya" in ai.run(
        {"action": "export"}, session_memory=s)
    assert "history" in ai.run({"action": "history"},
                               session_memory=s)
    assert "saaf" in ai.run({"action": "clear_done"},
                            session_memory=s)
    assert "khali" in ai.run({"action": "list"}, session_memory=s)


def test_agent_routing():
    from nova.agent import Agent
    agent = Agent(paths=NovaPaths(Path(tempfile.mkdtemp())))
    assert "add ho gaya" in agent.handle_text(
        "inbox kaam add karo: poster banana")
    assert "Needs Input" in agent.handle_text(
        "inbox 1 sawal: poster bhej dun? options: Bhejo | Ruko")
    assert "Bhejo" in agent.handle_text("inbox 1 jawab 1")
    assert "Agent Inbox" in agent.handle_text("agent inbox")
    assert "save ho gaya" in agent.handle_text(
        "prompt app save karo daily report: nova report")


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
            print("PASS", name)
    print("ALL PASS")
