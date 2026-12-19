"""Task Chains — multi-app kaam aik hi goal mein (Day 8, 2026-12-19).

Research basis (verified live 2026-12-19): Dec 2026 assistants moved
from single tasks to cross-app "agentic workspaces" — Google's Gemini
agent/minis (9 Dec) coordinate multi-step work across Gmail/Drive/
Docs, Gartner's "coworking agents" (8 Dec) take an outcome and ask
approval before external messages, Claude Duet prepares work across
connected apps and pauses before send/payment/delete. The shared
shape: one goal -> steps across apps -> data carried between apps ->
approval before the consequential step -> durable state so a paused
or interrupted run resumes instead of restarting (and never sends
twice). Ideas only — Nova's own clean implementation.

Nova's version, on the Day 6 demo desktop behind Day 5 Safety Guard:
  * One sentence becomes a chain across demo apps, e.g. note likho
    -> calculator hisaab -> mail mein note + jawab bhej do. Data
    flows between apps ({note_text}, {calc_result} placeholders are
    resolved at run time from live demo state, never guessed).
  * Every step is annotated + verified by Computer Control; the
    sensitive step (demo Send) pauses the WHOLE chain for approval.
  * Checkpoint: chain record (id, goal, apps, progress, status) is
    persisted locally, so 'chain status' survives a restart and a
    paused chain resumes exactly where it stopped.
  * Duplicate guard: re-running the exact same completed chain is
    refused (no double-send) unless the user says 'dobara'.
  * 'chain history' lists past chains; every transition is written
    to the Safety Guard audit timeline. Real desktop untouched.

Commands (English + Roman Urdu):
  "task chain chalao: note mein 'Invoice ready hai' likho,
   calculator par 25+17 karo, phir mail mein note aur jawab bhej do"
  "chain status" / "chain history"
"""

from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path

from . import computer_control as _cc
from . import safety_guard as _sg

PLUGIN = {
    "name": "task_chains",
    "description": (
        "Multi-app task chains on Nova's demo desktop: one goal "
        "runs across apps (note -> calculator -> mail) carrying "
        "data between them, annotated + verified per step, pauses "
        "for Safety Guard approval before Send, checkpointed so it "
        "resumes after restart, duplicate completed chains refused "
        "(no double-send). Actions: run | status | history."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": "run | status | history",
                "enum": ["run", "status", "history"],
            },
            "text": {"type": "STRING",
                     "description": "Chain goal in plain words"},
            "force": {"type": "BOOLEAN",
                      "description": "Re-run even if identical "
                                     "chain already completed"},
        },
        "required": ["action"],
    },
    "tier": "core",
    "brief": "Task Chains: multi-app goal (note -> hisaab -> mail), "
             "checkpoint + approval + no double-send.",
}

_EXPR = re.compile(r"(\d+(?:\.\d+)?\s*[-+*/x×]\s*\d+(?:\.\d+)?"
                   r"(?:\s*[-+*/x×]\s*\d+(?:\.\d+)?)*)")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")


# -- persisted chain records ---------------------------------------------------

def _file(session_memory) -> Path:
    return _cc._paths(session_memory).memory_dir / "task_chains.json"


def load_chains(session_memory=None) -> list[dict]:
    try:
        data = json.loads(_file(session_memory)
                          .read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(
                data.get("chains"), list):
            return data["chains"]
    except Exception:
        pass
    return []


def _save_chains(session_memory, chains: list[dict]) -> None:
    path = _file(session_memory)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"chains": chains[-20:]}, indent=2),
                    encoding="utf-8")


def _fingerprint(text: str) -> str:
    norm = re.sub(r"[^a-z0-9 ]+", " ", (text or "").lower())
    norm = re.sub(r"\s+", " ", norm).strip()
    norm = norm.replace(" dobara", "").strip()
    return hashlib.sha256(norm.encode()).hexdigest()[:12]


# -- planner -------------------------------------------------------------------

def plan_chain(text: str) -> list[dict]:
    """Plain words -> one annotated multi-app step list. Empty list
    when fewer than two demo apps are involved (never guesses)."""
    low = (text or "").lower()
    steps: list[dict] = []

    if ("notepad" in low or "note" in low) and \
            any(w in low for w in ("mail", "email", "gmail")):
        # Flagship chain: note -> (calculator) -> mail, data carried.
        note = _cc._quoted(text) or "Invoice ready hai"
        _cc.make_step(steps, "open", "notepad", None,
                      "Notepad (demo) kholo")
        _cc.make_step(steps, "type", "notepad", "text_area",
                      "Note likho", text=note)
        _cc.make_step(steps, "click", "notepad", "save",
                      "Save button dabao")
        m = _EXPR.search(low)
        if m and any(w in low for w in ("calculator", "calc",
                                        "hisaab", "hisab")):
            _cc.make_step(steps, "open", "calculator", None,
                          "Calculator (demo) kholo")
            _cc.make_step(steps, "type", "calculator", "display",
                          "Display mein hisaab likho",
                          text=m.group(1).replace(" ", ""))
            _cc.make_step(steps, "click", "calculator", "equals",
                          "= button dabao")
        _cc.make_step(steps, "open", "mail", None, "Mail (demo) kholo")
        em = _EMAIL.search(text or "")
        if em:
            _cc.make_step(steps, "type", "mail", "to_field",
                          "To field mein address likho", text=em.group(0))
        body = "Assalam o alaikum, note: {note_text}."
        if m and any(w in low for w in ("calculator", "calc",
                                        "hisaab", "hisab")):
            body += " Hisaab {calc_expr} = {calc_result}."
        _cc.make_step(steps, "type", "mail", "body_field",
                      "Message likho (note + hisaab khud aa jayega)",
                      text=body)
        if any(w in low for w in ("bhej", "send")):
            _cc.make_step(steps, "click", "mail", "send",
                          "Send button dabao — email bhej do")
        return steps

    # Generic chain: 'phir / then / ;' segments, each naming an app.
    for seg in re.split(r"\bphir\b|\bthen\b|;", low):
        if not any(re.search(rf"\b{re.escape(a)}\b", seg)
                   for a in _cc._APP_ALIASES):
            continue
        for s in _cc.plan_task(seg):
            _cc.make_step(steps, s["kind"], s["app"], s["element"],
                          s["label"], text=s.get("text", ""))
    if len({s["app"] for s in steps}) < 2:
        return []
    return steps


# -- executor ------------------------------------------------------------------

def _apps_line(steps: list[dict]) -> str:
    seen: list[str] = []
    for s in steps:
        label = _cc.APPS[s["app"]]["label"].replace(" (demo)", "")
        if label not in seen:
            seen.append(label)
    return " → ".join(seen)


def run_chain(session_memory, text: str, force: bool = False) -> str:
    steps = plan_chain(text)
    if not steps:
        return ("🔗 Task Chain ke liye kam az kam do apps chahiyein. "
                "Try karein: 'task chain chalao: note mein "
                "\"Invoice ready hai\" likho, calculator par 25+17 "
                "karo, phir mail mein note aur jawab bhej do'.")
    fp = _fingerprint(text)
    chains = load_chains(session_memory)
    for c in reversed(chains):
        if c.get("fingerprint") != fp:
            continue
        if c.get("status") == "paused_approval":
            return (f"⏸ Yehi chain (#{c['id']}) pehle se approval "
                    "par ruki hai — 'approve karo' se wahin se aage "
                    "barhegi, 'nahi karo' se cancel. Dobara shuru "
                    "nahi ki, taake kuch do dafa na ho.")
        if c.get("status") == "completed" and not force:
            _sg.audit(session_memory, "chain_duplicate_blocked",
                      f"chain #{c['id']} pehle mukammal thi")
            return (f"🛡️ Yehi chain (#{c['id']}) pehle mukammal ho "
                    "chuki hai — dobara nahi chalayi, taake mail do "
                    "dafa na jaye. Sach mein phir chahiye to "
                    "'dobara' keh kar bolein.")
        break

    record = {
        "id": (chains[-1]["id"] + 1) if chains else 1,
        "fingerprint": fp,
        "goal": (text or "")[:200],
        "apps": _apps_line(steps),
        "total_steps": len(steps),
        "done_steps": 0,
        "status": "running",
        "created": time.strftime("%Y-%m-%d %H:%M"),
    }
    chains.append(record)
    _save_chains(session_memory, chains)
    _sg.audit(session_memory, "chain_started",
              f"chain #{record['id']}: {record['apps']} "
              f"({len(steps)} steps)")

    result = _cc.execute_plan(session_memory, steps)
    state = _cc.load_state(session_memory)
    if state.get("pending_plan"):
        record["status"] = "paused_approval"
        record["done_steps"] = len(steps) - len(state["pending_plan"])
        _sg.audit(session_memory, "chain_paused",
                  f"chain #{record['id']} step "
                  f"{record['done_steps'] + 1} par approval ke liye ruki")
    elif "mukammal" in result:
        record["status"] = "completed"
        record["done_steps"] = len(steps)
        _sg.audit(session_memory, "chain_completed",
                  f"chain #{record['id']} mukammal")
    else:
        record["status"] = "stopped"
        record["done_steps"] = len(state.get("last_steps") or [])
        _sg.audit(session_memory, "chain_stopped",
                  f"chain #{record['id']} ruk gayi")
    _save_chains(session_memory, chains)

    header = (f"🔗 Nova Task Chain #{record['id']} — "
              f"{record['apps']} ({len(steps)} steps, checkpoint "
              "save hai; 'chain status' kabhi bhi poochein):")
    return header + "\n" + result


def on_approved(session_memory) -> str:
    """After Safety Guard approval resumes the demo plan, close the
    paused chain record. Returns a line for the reply ('' if none)."""
    chains = load_chains(session_memory)
    for c in reversed(chains):
        if c.get("status") == "paused_approval":
            if _cc.has_pending_plan(session_memory):
                return ""
            c["status"] = "completed"
            c["done_steps"] = c.get("total_steps", c["done_steps"])
            _save_chains(session_memory, chains)
            _sg.audit(session_memory, "chain_completed",
                      f"chain #{c['id']} approval ke baad mukammal")
            return (f"🔗 Task Chain #{c['id']} ({c['apps']}) "
                    "mukammal — checkpoint band kar diya.")
    return ""


def on_rejected(session_memory) -> str:
    chains = load_chains(session_memory)
    for c in reversed(chains):
        if c.get("status") == "paused_approval":
            c["status"] = "cancelled"
            _save_chains(session_memory, chains)
            _sg.audit(session_memory, "chain_cancelled",
                      f"chain #{c['id']} user ne cancel ki")
            return (f"🔗 Task Chain #{c['id']} cancel — sensitive "
                    "step nahi chala, kuch bheja nahi gaya.")
    return ""


# -- status / history ------------------------------------------------------------

def status_text(session_memory=None) -> str:
    chains = load_chains(session_memory)
    if not chains:
        return ("🔗 Abhi koi Task Chain nahi chali. Try karein: "
                "'task chain chalao: note mein \"Invoice ready hai\" "
                "likho, calculator par 25+17 karo, phir mail mein "
                "note aur jawab bhej do'.")
    c = chains[-1]
    return (f"🔗 Aakhri Task Chain #{c['id']} — {c['apps']}\n"
            f"Status: {c['status']} · steps {c['done_steps']}/"
            f"{c['total_steps']} · shuru {c['created']}\n"
            f"Goal: {c['goal']}")


def history_text(session_memory=None) -> str:
    chains = load_chains(session_memory)
    if not chains:
        return status_text(session_memory)
    lines = ["🔗 Task Chain history (aakhri 5):"]
    for c in chains[-5:][::-1]:
        lines.append(f"#{c['id']} [{c['status']}] {c['apps']} — "
                     f"{c['done_steps']}/{c['total_steps']} steps, "
                     f"{c['created']}")
    return "\n".join(lines)


def run(parameters: dict, player=None, session_memory=None) -> str:
    action = (parameters or {}).get("action", "status")
    if action == "status":
        return status_text(session_memory)
    if action == "history":
        return history_text(session_memory)
    text = (parameters or {}).get("text", "")
    result = run_chain(session_memory, text,
                       force=bool((parameters or {}).get("force")))
    agent = (session_memory or {}).get("agent")
    hook = getattr(agent, "on_demo_desktop", None)
    if hook is not None:
        try:
            hook(_cc.load_state(session_memory))
        except Exception:
            pass
    return result
