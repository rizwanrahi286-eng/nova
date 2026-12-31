"""Agent Motion UI tests (v0.18.0, 2026-12-24 reel).

Reel ideas in Nova's own code: inspectable agent run, tool-call
cards, approval pause, thinking orb, border beam, crafted
transitions with placement rules. No React library code.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from nova.agent_motion import (TRANSITIONS, AgentRun,
                               effect_for_wait, transition)


def test_placement_rules():
    assert effect_for_wait(0.5) == "none"
    assert effect_for_wait(1.99) == "none"
    assert effect_for_wait(2.0) == "orb"
    assert effect_for_wait(3.0) == "orb"
    assert effect_for_wait(3.01) == "orb+beam"


def test_transition_catalogue():
    assert len(TRANSITIONS) == 12
    names = [t.name for t in TRANSITIONS]
    assert len(set(names)) == 12
    for name in ("card-resize", "success-check", "error-shake",
                 "panel-reveal", "text-swap"):
        t = transition(name)
        assert 0 < t.duration_ms <= 500
        assert t.effective_ms(reduced_motion=True) == 0
    try:
        transition("nope")
        raise AssertionError("unknown transition accepted")
    except KeyError:
        pass


def test_run_lifecycle_and_tool_card():
    run = AgentRun.plan("Brave kholo",
                        ["Samajhna", "Tool chalana", "Jawab"])
    run.start_next()
    run.complete_step(True)
    tool = run.add_tool("agent.handle_text", "Nova Sky command")
    assert tool.one_line().startswith("… agent.handle_text")
    run.finish(True)
    assert run.orb_state == "done"
    assert [s.status for s in run.steps] == ["done"] * 3
    assert tool.status == "done"
    assert "✓ agent.handle_text" in tool.one_line()
    assert "3/3 steps" in run.summary_line()


def test_approval_pauses_and_resolves():
    run = AgentRun.plan("Email bhejo", ["Likho", "Bhejo"])
    run.start_next()
    run.request_approval("Send: email bhejun?")
    assert run.orb_state == "approval"
    assert run.current_step().status == "approval"
    run.resolve_approval(False)
    assert run.current_step().status == "skipped" or \
        run.steps[0].status == "skipped"
    assert run.approval_text == ""


def test_illegal_step_move_refused():
    run = AgentRun.plan("X", ["A"])
    run.start_next()
    run.finish(True)
    try:
        run.steps[0].move("running")
        raise AssertionError("done step reopened")
    except ValueError:
        pass


def test_sky_panel_shows_real_run():
    from PyQt6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from nova.gui.nova_sky import NovaSkyOverlay
    sky = NovaSkyOverlay()
    for w, h in ((1366, 768), (1920, 1080)):
        sky.resize(w, h)
        sky.show()
        app.processEvents()
        sky.start_agent_run("brave kholo aur weblitex search karo")
        app.processEvents()
        assert sky.agent_run is not None
        assert sky._run_panel.isVisible()
        geo = sky._run_panel.geometry()
        assert geo.left() >= 0 and geo.right() <= w
        assert geo.bottom() <= h
        assert sky._run_panel.orb.state == "working"
        sky.show_approval("Send: email bhejun?", lambda ok: None)
        assert sky.agent_run.orb_state == "approval"
        sky._decide(True)
        assert sky.agent_run.orb_state == "working"
        sky.finish_agent_run(True)
        assert sky.agent_run.orb_state == "done"
        assert sky._run_panel.beam_on is False  # finished = calm
    sky.close_sky()
