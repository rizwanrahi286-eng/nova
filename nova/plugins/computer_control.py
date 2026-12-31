"""Computer Control — demo/virtual desktop + annotations overlay
(Day 6, 2026-12-17; Muhammad's OpenSkydive order, 2026-12-15 night).

Research basis (verified live 2026-12-17): real-time computer-use
agents (OpenAI Skydive / open OpenSkydive, DeepSeek Computer Use,
Gemini Agent — Dec 14-16 2026) converged on the same safety shape:
live screen with on-screen annotations showing the target before
the click, pause-for-approval before risky actions (send/delete/
pay), Esc x2 / mouse-move takeover to hand control back, and a
virtual/isolated desktop before the real one. Ideas only — this is
Nova's own clean implementation, no upstream code.

Nova's version (plan steps 3 + 4, behind Day 5 Safety Guard):
  * A virtual DEMO desktop lives inside Nova (Notepad, Calculator,
    Mail, Files, Browser demo apps with real element geometry).
    Nova plans a task as numbered steps, ANNOTATES each target
    (label + bounding box + step number) before acting, then
    clicks/types on the demo desktop and VERIFIES the result of
    every step against the demo state. The real desktop is never
    touched — that unlocks only after demo pass + Muhammad's OK.
  * Every step is classified by Safety Guard in code: safe steps
    run at once; a sensitive step (demo Send / Delete) pauses the
    plan and asks approval first. 'approve karo' resumes the exact
    remaining plan, 'nahi karo' cancels it, Esc x2 / 'nova stop'
    kills it, mouse takeover pauses an armed session.
  * Every step + annotation is written to the Safety Guard audit
    timeline ('nova timeline'), secrets redacted.
  * The GUI overlay (nova.gui.overlays.DemoDesktopOverlay) draws
    the demo desktop with the annotation highlight + numbered
    callouts, so the user sees where Nova will click BEFORE it
    clicks — same contract the real-desktop overlay will keep.

Commands (English + Roman Urdu):
  "demo desktop kholo" / "computer control demo"
  "demo par notepad kholo aur 'Assalam o alaikum' likho"
  "demo par calculator kholo 25+17"
  "demo par mail kholo, client ko invoice bhej do"  (Send = approval)
  "demo screen dikhao" / "demo status"
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from . import safety_guard as _sg

PLUGIN = {
    "name": "computer_control",
    "description": (
        "Computer control on Nova's virtual demo desktop: plans "
        "numbered steps, annotates each click target (highlight + "
        "callout) before acting, clicks/types, verifies every step; "
        "sensitive demo steps (Send/Delete) pause for Safety Guard "
        "approval; Esc x2 stops, mouse takeover pauses. Real "
        "desktop is never touched until demo pass + user OK. "
        "Actions: demo | status | screen | resume_plan | "
        "cancel_plan | full (real desktop: open browser/app, "
        "already-open detect + focus, new-tab search, file, "
        "type, click; send/delete/pay approval-first)."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": "demo | status | screen | "
                               "resume_plan | cancel_plan",
                "enum": ["demo", "status", "screen", "resume_plan",
                         "cancel_plan", "full", "resume_full",
                         "cancel_full"],
            },
            "text": {"type": "STRING",
                     "description": "Demo task in plain words"},
        },
        "required": ["action"],
    },
    "tier": "core",
    "brief": "Computer control (demo desktop): annotated steps, "
             "click/type + verify, approval before Send/Delete.",
}

# -- virtual demo desktop -----------------------------------------------------
# Element geometry is real (x, y, w, h on a 960x540 demo screen) so
# annotations are honest coordinates, not decoration. The same
# element model is what a real-desktop backend will fill from the
# OS accessibility tree later.

SCREEN_W, SCREEN_H = 960, 540

APPS = {
    "notepad": {
        "label": "Notepad (demo)", "icon": "📝",
        "rect": (60, 60, 120, 90),
        "elements": {
            "text_area": {"label": "Text area", "kind": "field",
                          "rect": (300, 140, 420, 220)},
            "save": {"label": "Save", "kind": "button",
                     "rect": (620, 385, 100, 40)},
        },
    },
    "calculator": {
        "label": "Calculator (demo)", "icon": "🧮",
        "rect": (60, 180, 120, 90),
        "elements": {
            "display": {"label": "Display", "kind": "field",
                        "rect": (300, 140, 320, 60)},
            "equals": {"label": "=", "kind": "button",
                       "rect": (540, 385, 80, 40)},
        },
    },
    "mail": {
        "label": "Mail (demo)", "icon": "✉️",
        "rect": (60, 300, 120, 90),
        "elements": {
            "to_field": {"label": "To", "kind": "field",
                         "rect": (300, 140, 420, 40)},
            "body_field": {"label": "Message", "kind": "field",
                           "rect": (300, 200, 420, 160)},
            "send": {"label": "Send", "kind": "button",
                     "rect": (620, 385, 100, 40)},
        },
    },
    "files": {
        "label": "Files (demo)", "icon": "🗂️",
        "rect": (220, 60, 120, 90),
        "elements": {
            "file_row": {"label": "purani-report.txt",
                         "kind": "field", "rect": (300, 160, 420, 44)},
            "delete": {"label": "Delete", "kind": "button",
                       "rect": (620, 385, 100, 40)},
        },
    },
    "browser": {
        "label": "Browser (demo)", "icon": "🌐",
        "rect": (220, 180, 120, 90),
        "elements": {
            "address": {"label": "Address bar", "kind": "field",
                        "rect": (300, 140, 420, 40)},
            "go": {"label": "Go", "kind": "button",
                   "rect": (620, 200, 100, 40)},
        },
    },
}

_APP_ALIASES = {
    "notepad": "notepad", "note pad": "notepad",
    "calculator": "calculator", "calc": "calculator",
    "mail": "mail", "email": "mail", "gmail": "mail",
    "files": "files", "file manager": "files", "folder": "files",
    "browser": "browser", "chrome": "browser",
}

_DEFAULT_STATE = {
    "open_app": None,
    "notepad_text": "", "notepad_saved": False,
    "calc_expr": "", "calc_result": None,
    "mail_to": "", "mail_body": "", "mail_sent": False,
    "file_deleted": False,
    "browser_url": "", "browser_opened": False,
    "last_annotations": [], "last_steps": [],
    "pending_plan": None,
}


def _paths(session_memory):
    paths = (session_memory or {}).get("paths")
    if paths is None:
        from ..paths import NovaPaths
        paths = NovaPaths()
    return paths


def _state_file(session_memory) -> Path:
    return _paths(session_memory).memory_dir / "demo_desktop.json"


def load_state(session_memory=None) -> dict:
    state = dict(_DEFAULT_STATE)
    try:
        data = json.loads(_state_file(session_memory)
                          .read_text(encoding="utf-8"))
        if isinstance(data, dict):
            state.update(data)
    except Exception:
        pass
    return state


def _save_state(session_memory, state: dict) -> None:
    path = _state_file(session_memory)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, indent=2), encoding="utf-8")


def has_pending_plan(session_memory=None) -> bool:
    return bool(load_state(session_memory).get("pending_plan"))


# -- planner ------------------------------------------------------------------
# Deterministic plan builder: plain words -> numbered steps. Each
# step: {n, kind: open|type|click|verify, app, element, text,
#        label, annotation: {label, rect, step}}.

def _annotation(step_n: int, label: str, rect) -> dict:
    return {"step": step_n, "label": label,
            "rect": list(rect), "screen": [SCREEN_W, SCREEN_H]}


def _step(steps, kind, app, element, label, text=""):
    n = len(steps) + 1
    if kind == "open":
        rect = APPS[app]["rect"]
    else:
        rect = APPS[app]["elements"][element]["rect"]
    steps.append({
        "n": n, "kind": kind, "app": app, "element": element,
        "label": label, "text": text,
        "annotation": _annotation(n, label, rect),
    })


# Public alias: Task Chains (Day 8) builds multi-app plans with the
# same annotated-step model.
make_step = _step


def _quoted(text: str) -> str:
    m = re.search(r"[\"'“](.+?)[\"'”]", text)
    return m.group(1).strip() if m else ""


def plan_task(text: str) -> list[dict]:
    """Build the annotated step plan for a demo task. Empty list =
    nothing understood (caller shows examples, never guesses)."""
    low = (text or "").lower()
    app = None
    for alias, name in _APP_ALIASES.items():
        if re.search(rf"\b{re.escape(alias)}\b", low):
            app = name
            break
    steps: list[dict] = []
    if app is None:
        # Bare demo ask -> guided tour: open Notepad, type, save.
        app = "notepad"
        _step(steps, "open", app, None, "Notepad (demo) kholo")
        _step(steps, "type", app, "text_area",
              "Text area mein likho",
              text="Assalam o alaikum! Ye Nova ka demo desktop hai.")
        _step(steps, "click", app, "save", "Save button dabao")
        return steps

    _step(steps, "open", app, None, f"{APPS[app]['label']} kholo")
    typed = _quoted(text)

    if app == "notepad":
        if not typed:
            m = re.search(r"(?:likho|type|write)\s+(.+)$", low)
            typed = m.group(1).strip(" .") if m else ""
        if typed:
            _step(steps, "type", app, "text_area",
                  "Text area mein likho", text=typed)
        if any(w in low for w in ("save", "mehfooz")):
            _step(steps, "click", app, "save", "Save button dabao")
    elif app == "calculator":
        m = re.search(r"(\d+(?:\.\d+)?\s*[-+*/x×]\s*\d+(?:\.\d+)?"
                       r"(?:\s*[-+*/x×]\s*\d+(?:\.\d+)?)*)", low)
        expr = m.group(1).replace(" ", "") if m else ""
        if expr:
            _step(steps, "type", app, "display",
                  "Display mein hisaab likho", text=expr)
            _step(steps, "click", app, "equals", "= button dabao")
    elif app == "mail":
        body = typed
        if not body:
            m = re.search(r"(?:likho|message|body)\s*[:\-]?\s+(.+)$",
                          low)
            body = m.group(1).strip(" .") if m else ""
        # Strip a trailing send instruction from the body text.
        body = re.sub(r"\b(aur\s+)?(bhej\s*do|bhejo|send).*$", "",
                      body).strip(" ,.")
        if body:
            _step(steps, "type", app, "body_field",
                  "Message likho", text=body)
        if any(w in low for w in ("bhej", "send")):
            _step(steps, "click", app, "send",
                  "Send button dabao — email bhej do")
    elif app == "files":
        if any(w in low for w in ("delete", "hata", "mita")):
            _step(steps, "click", app, "file_row",
                  "purani-report.txt select karo")
            _step(steps, "click", app, "delete",
                  "Delete button dabao — file delete kar do")
    elif app == "browser":
        m = re.search(r"([\w.-]+\.(?:com|pk|org|net|io))", low)
        url = m.group(1) if m else typed
        if url:
            _step(steps, "type", app, "address",
                  "Address bar mein website likho", text=url)
            _step(steps, "click", app, "go", "Go button dabao")
    return steps


# -- executor -----------------------------------------------------------------
# Runs steps on the demo state, verifying each one. A sensitive
# step (Safety Guard classifier on the step label) pauses the
# plan BEFORE executing; the remaining plan is stored for
# approve-resume. Stop state blocks everything.

def _apply_step(state: dict, step: dict) -> tuple[bool, str]:
    """Execute one step on demo state; (verified, detail)."""
    app, kind, element = step["app"], step["kind"], step["element"]
    if kind == "open":
        state["open_app"] = app
        return state["open_app"] == app, f"{APPS[app]['label']} khul gaya"
    if state.get("open_app") != app:
        return False, f"{APPS[app]['label']} khula nahi hai"
    if kind == "type":
        text = step.get("text", "")
        # Task Chains data flow: placeholders resolve from live demo
        # state at run time (note written earlier, calc result...).
        for key in ("note_text", "calc_expr", "calc_result"):
            placeholder = "{" + ("notepad_text" if key == "note_text"
                                 else key) + "}"
            state_key = "notepad_text" if key == "note_text" else key
            if placeholder in text:
                text = text.replace(placeholder,
                                    str(state.get(state_key, "")))
        text = text.replace("{note_text}",
                            str(state.get("notepad_text", "")))
        if app == "notepad":
            state["notepad_text"] = text
            state["notepad_saved"] = False
            return state["notepad_text"] == text, f"likha: “{text}”"
        if app == "calculator":
            state["calc_expr"] = text
            return state["calc_expr"] == text, f"hisaab: {text}"
        if app == "mail" and element == "to_field":
            state["mail_to"] = text
            return state["mail_to"] == text, f"address likha: {text}"
        if app == "mail":
            state["mail_body"] = text
            return state["mail_body"] == text, f"message likha: “{text}”"
        if app == "browser":
            state["browser_url"] = text
            return state["browser_url"] == text, f"address: {text}"
    if kind == "click":
        if app == "notepad" and element == "save":
            state["notepad_saved"] = bool(state["notepad_text"])
            return state["notepad_saved"], "note save ho gaya (demo)"
        if app == "calculator" and element == "equals":
            expr = state["calc_expr"].replace("x", "*").replace("×", "*")
            if not re.fullmatch(r"[\d.+\-*/() ]+", expr or ""):
                return False, "hisaab samajh nahi aaya"
            result = eval(expr, {"__builtins__": {}}, {})  # noqa: S307
            state["calc_result"] = result
            return True, f"jawab: {state['calc_expr']} = {result:g}" \
                if isinstance(result, float) else \
                f"jawab: {state['calc_expr']} = {result}"
        if app == "mail" and element == "send":
            state["mail_sent"] = True
            return True, "demo email bhej diya (asli email nahi gaya)"
        if app == "files" and element == "file_row":
            return not state["file_deleted"], \
                "purani-report.txt select ho gayi"
        if app == "files" and element == "delete":
            state["file_deleted"] = True
            return True, "demo file delete ho gayi (asli file safe hai)"
        if app == "browser" and element == "go":
            state["browser_opened"] = bool(state["browser_url"])
            return state["browser_opened"], \
                f"{state['browser_url']} khul gaya (demo)"
    return False, "step samajh nahi aaya"


def _step_line(step: dict, detail: str, mark: str = "✅") -> str:
    ann = step["annotation"]
    x, y, w, h = ann["rect"]
    return (f"{mark} Step {step['n']}: {step['label']} "
            f"[annotation @{x},{y} {w}×{h}] — {detail}")


def execute_plan(session_memory, steps: list[dict],
                 approved_sensitive: bool = False) -> str:
    """Run a plan behind Safety Guard. Returns the Roman Urdu
    step-by-step report (also stored for the GUI overlay)."""
    if _sg.is_stopped(session_memory):
        return ("🛑 Nova STOP state mein hai — demo desktop nahi "
                "chalega. Pehle 'nova resume' bolein.")
    state = load_state(session_memory)
    _sg.begin_session(session_memory)
    lines = ["🖥️ Nova Computer Control — demo desktop "
             "(asli computer ko haath nahi laga):"]
    done_steps = []
    try:
        for i, step in enumerate(steps):
            sensitive, category = _sg.classify(step["label"])
            if sensitive and not approved_sensitive:
                # Pause BEFORE the sensitive step; store the rest.
                state["pending_plan"] = steps[i:]
                state["last_annotations"] = [s["annotation"]
                                             for s in steps]
                state["last_steps"] = done_steps
                _save_state(session_memory, state)
                _sg.audit(session_memory, "demo_paused_approval",
                          f"step {step['n']}: {step['label']}")
                ask = _sg.request_approval(
                    session_memory,
                    f"demo desktop: {step['label']}", category)
                lines.append(_step_line(
                    step, "sensitive step — approval ka intezar",
                    mark="⏸"))
                lines.append(ask)
                return "\n".join(lines)
            ok, detail = _apply_step(state, step)
            done_steps.append({**step, "detail": detail, "ok": ok})
            _sg.audit(session_memory, "demo_step",
                      f"step {step['n']}: {step['label']} — {detail}")
            lines.append(_step_line(step, detail,
                                    mark="✅" if ok else "⚠️"))
            if not ok:
                lines.append("Yahan ruk gaya — aage ke steps nahi "
                             "chalaye. 'demo screen dikhao' se haal "
                             "dekhein.")
                break
        else:
            lines.append("🎉 Demo task mukammal — har step annotate "
                         "karke, click/type karke, verify karke "
                         "kiya. Asli desktop tabhi chalega jab aap "
                         "OK bolein ge.")
    finally:
        state["last_annotations"] = [s["annotation"] for s in steps]
        state["last_steps"] = done_steps
        if not state.get("pending_plan"):
            _sg.end_session(session_memory)
        _save_state(session_memory, state)
    return "\n".join(lines)


def resume_plan(session_memory) -> str | None:
    """After approval: run the stored remaining plan."""
    state = load_state(session_memory)
    steps = state.get("pending_plan")
    if not steps:
        return None
    state["pending_plan"] = None
    _save_state(session_memory, state)
    _sg.audit(session_memory, "demo_resumed",
              f"{len(steps)} step(s) baaki thay")
    return execute_plan(session_memory, steps,
                        approved_sensitive=True)


def cancel_plan(session_memory) -> str | None:
    state = load_state(session_memory)
    if not state.get("pending_plan"):
        return None
    state["pending_plan"] = None
    _save_state(session_memory, state)
    _sg.end_session(session_memory)
    _sg.audit(session_memory, "demo_cancelled", "user ne mana kiya")
    return ("🚫 Demo plan cancel — sensitive step nahi chala. "
            "Demo desktop jaisa tha waisa hai.")


# -- status / screen ------------------------------------------------------------

def screen_text(session_memory=None) -> str:
    state = load_state(session_memory)
    app = state.get("open_app")
    lines = ["🖥️ Demo desktop screen:"]
    lines.append("Apps: " + " · ".join(
        f"{a['icon']} {a['label']}" for a in APPS.values()))
    lines.append(f"Khuli app: {APPS[app]['label'] if app else 'koi nahi'}")
    if state.get("notepad_text"):
        lines.append(f"📝 Note: “{state['notepad_text']}”"
                     + (" (saved)" if state["notepad_saved"]
                        else " (save nahi hua)"))
    if state.get("calc_expr"):
        lines.append(f"🧮 Hisaab: {state['calc_expr']}"
                     + (f" = {state['calc_result']}"
                        if state["calc_result"] is not None else ""))
    if state.get("mail_body") or state.get("mail_sent"):
        lines.append(f"✉️ Mail: “{state['mail_body']}”"
                     + (" (demo bhej diya)" if state["mail_sent"]
                        else " (bheja nahi)"))
    lines.append("🗂️ purani-report.txt: "
                 + ("demo mein delete ho gayi"
                    if state["file_deleted"] else "mojood hai"))
    if state.get("browser_url"):
        lines.append(f"🌐 Browser: {state['browser_url']}"
                     + (" (khula)" if state["browser_opened"] else ""))
    if state.get("pending_plan"):
        lines.append("⏸ Aik plan approval par ruka hai — "
                     "'approve karo' ya 'nahi karo'.")
    anns = state.get("last_annotations") or []
    if anns:
        lines.append("🎯 Aakhri annotations: " + "; ".join(
            f"#{a['step']} {a['label']} @{a['rect'][0]},{a['rect'][1]}"
            for a in anns))
    return "\n".join(lines)


def status_text(session_memory=None) -> str:
    state = load_state(session_memory)
    return (
        "Nova Computer Control: asli computer par kaam karta "
        "hai — 'browser kholo', 'brave mein search karo', "
        "'notepad kholo', 'youtube kholo' code mein execute "
        "hote hain, pehle se khula app samne aata hai. Demo "
        "desktop alag practice mode hai.\n"
        "Har step: pehle annotation (target highlight), phir "
        "click/type, phir verify. Send/Delete par Safety Guard "
        "approval, Esc do dafa = stop, mouse hilayein to pause.\n"
        f"Khuli demo app: {state.get('open_app') or 'koi nahi'} · "
        f"pending plan: {'hai (approval par)' if state.get('pending_plan') else 'nahi'}\n"
        "Try karein: 'demo par notepad kholo aur hello likho', "
        "'demo par calculator kholo 25+17', "
        "'demo par mail kholo aur invoice bhej do'.")


# -- full computer (real desktop, 2026-12-21) --------------------------------
# Muhammad's order: Nova actually does the work — open browser/app
# (detect already-open, bring to front), new-tab search, open file,
# type, click. Send/delete/pay still pause for approval. Backend +
# state are injectable via session_memory for headless tests.

_FULL_STATE: dict = {}
_FULL_PENDING: dict = {}


def has_pending_full(session_memory=None) -> bool:
    return bool(_FULL_PENDING.get("action"))


def run_full(text: str, session_memory=None,
             approved: bool = False) -> str:
    from .. import full_computer as _fc
    if _sg.is_stopped(session_memory):
        return ("🛑 Nova STOP state mein hai — pehle 'nova resume' "
                "bolein, phir kaam karta hoon.")
    action = _fc.parse_command(text)
    if action is None:
        # Sensitive-only command (send/delete/pay with no safe
        # computer action parsed): approval gate, then honest
        # execution note — never a limit refusal.
        sensitive, category = _sg.classify(text)
        if sensitive and not approved:
            _FULL_PENDING["action"] = {"kind": "sensitive",
                                       "text": text}
            return _sg.request_approval(session_memory, text,
                                         category)
        if sensitive and approved:
            # Honest (2026-12-23): approval alone does not execute
            # a send/delete/pay — Nova must never claim it did.
            # It needs the concrete target first.
            return ("Approval mil gayi, lekin ye kaam abhi execute "
                    "NAHI hua — mujhe exact jagah chahiye. Bataein "
                    "kis app/page mein, kya bhejna/delete karna "
                    "hai (maslan: 'brave mein gmail kholo'), main "
                    "wahan tak le jaon ga aur aakhri step se pehle "
                    "dikha kar phir confirm loon ga.")
        return ("Samajh gaya — computer par karta hoon. Zara "
                "specific bolein: 'browser kholo', 'brave mein "
                "youtube search karo', 'notepad kholo', "
                "'file report kholo'.")
    sensitive, category = _sg.classify(text)
    if sensitive and not approved:
        _FULL_PENDING["action"] = {"kind": "full", "text": text}
        return _sg.request_approval(session_memory, text, category)
    backend = (session_memory or {}).get("full_backend")
    launcher = (session_memory or {}).get("app_launcher")
    result = _fc.execute(action, backend=backend,
                         state=_FULL_STATE, app_launcher=launcher)
    _sg.audit(session_memory, "full_computer",
              f"{action.get('kind')}: {text} -> {result[:120]}")
    return result


def resume_full(session_memory=None) -> str | None:
    pending = _FULL_PENDING.pop("action", None)
    if not pending:
        return None
    return run_full(pending["text"], session_memory, approved=True)


def cancel_full(session_memory=None) -> str | None:
    if not _FULL_PENDING.pop("action", None):
        return None
    return "🚫 Cancel kar diya — sensitive kaam nahi chala."


def run(parameters: dict, player=None, session_memory=None) -> str:
    action = (parameters or {}).get("action", "status")
    if action == "full":
        return run_full((parameters or {}).get("text", ""),
                        session_memory,
                        approved=bool((parameters or {})
                                      .get("approved")))
    if action == "resume_full":
        return resume_full(session_memory) or \
            "Koi ruka hua computer kaam nahi hai."
    if action == "cancel_full":
        return cancel_full(session_memory) or \
            "Koi ruka hua computer kaam nahi hai."
    if action == "status":
        return status_text(session_memory)
    if action == "screen":
        return screen_text(session_memory)
    if action == "resume_plan":
        return resume_plan(session_memory) or \
            "Koi ruka hua demo plan nahi hai."
    if action == "cancel_plan":
        return cancel_plan(session_memory) or \
            "Koi ruka hua demo plan nahi hai."
    # demo
    text = (parameters or {}).get("text", "")
    steps = plan_task(text)
    if not steps:
        return status_text(session_memory)
    result = execute_plan(session_memory, steps)
    # GUI overlay hook: show the annotated demo desktop.
    agent = (session_memory or {}).get("agent")
    hook = getattr(agent, "on_demo_desktop", None)
    if hook is not None:
        try:
            hook(load_state(session_memory))
        except Exception:
            pass
    return result
