"""Routine Suggestions tests (Day 16, v0.22.0) — suggest-only,
evidence-based mashware, accept sirf safe pulse/reminder,
template accept auto-schedule nahi, dismiss persisted."""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nova.paths import NovaPaths
from nova.plugins import agent_inbox as ai
from nova.plugins import chain_templates as ct
from nova.plugins import routine_suggestions as rs
from nova.plugins import routines as rt
from nova.plugins import template_automations as ta


def sm():
    return {"paths": NovaPaths(Path(tempfile.mkdtemp()))}


def seed_template(s, runs=3):
    ct.save_template(
        s, "invoice",
        "note mein '{message}' likho, calculator par "
        "{amount}+{tax} karo, phir mail mein note aur jawab "
        "bhej do")
    templates = ct.load_templates(s)
    templates[0]["runs"] = runs
    templates[0]["last_run"] = "2026-12-26 10:00"
    ct._save_all(s, templates)


def test_suggest_only_creates_nothing():
    s = sm()
    out = rs.run({"action": "list"}, session_memory=s)
    assert "Pulse check-in" in out and "nova report" in out
    assert "Wajah (evidence)" in out
    assert "suggest-only" in out
    # dekhne se kuch create nahi hua — na routine, na file
    assert rt.load_routines(s) == []
    assert ta.load_automations(s) == []
    assert not rs._file(s).exists()


def test_pulse_accept_creates_and_duplicate_guard():
    s = sm()
    out = rs.run({"action": "accept",
                  "text": "mashwara 1 accept karo"},
                 session_memory=s)
    assert "accept ho gaya" in out and "Routine #1" in out
    routines = rt.load_routines(s)
    assert len(routines) == 1 and routines[0]["kind"] == "pulse"
    assert routines[0]["schedule"]["hour"] == 9
    # pulse mashwara ab list mein nahi; dobara accept number 1
    # ab report reminder hai — pulse duplicate kabhi nahi banta
    keys = [x["key"] for x in rs.build_suggestions(s)]
    assert "pulse_morning" not in keys
    rs.accept(s, "mashwara 1 accept karo")  # evening report
    kinds = [r["kind"] for r in rt.load_routines(s)]
    assert kinds.count("pulse") == 1
    # direct duplicate guard: pulse pehle se hai to accept refuse
    data = rs._load(s)
    assert "duplicate nahi" in rs.accept(
        s, "mashwara 1 accept karo") or \
        len(rt.load_routines(s)) == 2


def test_evening_report_accept():
    s = sm()
    rt.create_routine(s, "roz subah 9 baje pulse check-in")
    out = rs.run({"action": "list"}, session_memory=s)
    assert "shaam 8 baje" in out and "Pulse check-in" not in \
        out.split("Wajah")[0]
    rs.run({"action": "accept", "text": "mashwara 1 accept karo"},
           session_memory=s)
    routines = rt.load_routines(s)
    reminder = [r for r in routines if r["kind"] == "reminder"]
    assert len(reminder) == 1
    assert reminder[0]["schedule"]["hour"] == 20
    assert "nova report" in reminder[0]["payload"]
    assert rs.build_suggestions(s) == []


def test_dismiss_persisted_never_returns():
    s = sm()
    out = rs.run({"action": "dismiss",
                  "text": "mashwara 1 dismiss karo"},
                 session_memory=s)
    assert "dismiss ho gaya" in out
    assert "dobara nahi aayega" in out
    # nayi load par bhi dismissed mashwara wapas nahi aata
    keys = [x["key"] for x in rs.build_suggestions(s)]
    assert "pulse_morning" not in keys
    assert "evening_report" in keys
    assert rt.load_routines(s) == []  # dismiss se kuch bana nahi


def test_template_evidence_and_accept_no_auto_schedule():
    s = sm()
    rt.create_routine(s, "roz subah 9 baje pulse check-in")
    rt.create_routine(s, "roz shaam 8 baje reminder nova report "
                         "chalao")
    seed_template(s, runs=3)
    out = rs.run({"action": "list"}, session_memory=s)
    assert "invoice" in out and "3 dafa" in out
    assert "template invoice roz subah 9 baje chalao" in out
    assert "message=..." in out and "amount=..." in out
    out = rs.run({"action": "accept",
                  "text": "mashwara 1 accept karo"},
                 session_memory=s)
    assert "khud schedule NAHI" in out
    assert "kuch create nahi hua" in out
    assert ta.load_automations(s) == []  # auto-schedule NAHI
    # mashwara ab bhi hai jab tak user khud automation na banaye
    keys = [x["key"] for x in rs.build_suggestions(s)]
    assert "template:invoice" in keys


def test_template_below_two_runs_or_automated_no_suggestion():
    s = sm()
    seed_template(s, runs=1)
    keys = [x["key"] for x in rs.build_suggestions(s)]
    assert "template:invoice" not in keys  # evidence kamzor
    seed_template(s, runs=5)
    ta.create_automation(
        s, "template invoice roz subah 9 baje chalao "
           "message=ready, amount=100, tax=17")
    keys = [x["key"] for x in rs.build_suggestions(s)]
    assert "template:invoice" not in keys  # automation pehle se


def test_prompt_app_suggestion_and_accept():
    s = sm()
    ai.prompt_save(s, "prompt app save karo daily report: "
                      "nova report")
    out = rs.run({"action": "list"}, session_memory=s)
    assert "Prompt App 'daily report'" in out
    assert "prompt app chalao daily report" in out
    n = [x["key"] for x in rs.build_suggestions(s)].index(
        "prompt_app:daily report") + 1
    rs.run({"action": "accept",
            "text": f"mashwara {n} accept karo"},
           session_memory=s)
    routines = rt.load_routines(s)
    assert any(r["kind"] == "reminder"
               and "daily report" in r["payload"]
               for r in routines)
    keys = [x["key"] for x in rs.build_suggestions(s)]
    assert "prompt_app:daily report" not in keys


def test_history():
    s = sm()
    assert "khali" in rs.run({"action": "history"},
                             session_memory=s)
    rs.run({"action": "dismiss",
            "text": "mashwara 1 dismiss karo"}, session_memory=s)
    rs.run({"action": "accept",
            "text": "mashwara 1 accept karo"}, session_memory=s)
    out = rs.run({"action": "history"}, session_memory=s)
    assert "dismiss" in out and "accept" in out
    assert "Dismissed mashware: 1" in out


def test_bad_number_plain_refusal():
    s = sm()
    assert "Konsa mashwara" in rs.accept(s, "mashwara 9 accept karo")
    assert "Konsa mashwara" in rs.dismiss(s, "mashwara 9 dismiss karo")
    assert rt.load_routines(s) == []


def test_agent_routing():
    from nova.agent import Agent
    agent = Agent(paths=NovaPaths(Path(tempfile.mkdtemp())))
    out = agent.handle_text("routine mashwara")
    assert "Routine Mashware" in out and "Pulse" in out
    out = agent.handle_text("routine suggestions")
    assert "Routine Mashware" in out
    # accept generic routine block se hijack nahi hota
    out = agent.handle_text("mashwara 1 accept karo")
    assert "accept ho gaya" in out and "Routine #1" in out
    out = agent.handle_text("mashwara 1 dismiss karo")
    assert "dismiss ho gaya" in out
    assert "history" in agent.handle_text("suggestions history")
    # purani routine routing na tooti
    out = agent.handle_text("routines dikhao")
    assert "Nova Routines" in out
    out = agent.handle_text("routine history")
    assert "history" in out.lower()
    out = agent.handle_text(
        "routine banao: har jumma shaam 7 baje reminder report "
        "bhejni hai")
    assert "ban gayi" in out


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
            print("PASS", name)
    print("ALL PASS")
