"""Chain Templates — aik dafa banao, har dafa naye values se chalao
(Day 10, 2026-12-21).

Research basis (verified live 2026-12-21): Dec 2026 assistants all
moved to reusable saved work — ChatGPT retired custom GPTs on
11 Dec 2026 in favour of plugins/skills, Google is replacing Gems
with skills (Nov 2026 onwards), Claude Projects hold standing
instructions, and the Agent Skills format became an open standard.
The shared gap (verified in the same research): none of them has
native fill-in fields — a saved skill knows its instructions, but
the user still types every run's details freehand, and nothing
asks for a missing input before starting. Ideas only — Nova's own
clean implementation.

Nova's version, on Day 8 Task Chains + Day 5 Safety Guard:
  * Save any multi-app chain once as a named template with
    {variables} (and optional {var=default}):
    "template banao invoice: note mein '{message}' likho,
     calculator par {amount}+{tax} karo, phir mail mein note
     aur jawab bhej do"
  * Run it with fresh values in one breath:
    "template invoice chalao message=Invoice ready hai,
     amount=100, tax=17"
  * Missing variable = Nova asks plainly and runs NOTHING —
    never guesses a value, never half-runs a chain.
  * Re-saving a name bumps its version (v2, v3...), run count
    and last-run are tracked, every change is audit-logged.
  * "aakhri chain ko template banao naam daily-report" turns
    the last completed/paused chain into a template.
  * Export/import as portable JSON (the open-skills idea):
    share a template as text, import it on another Nova.
  * Secrets refused in templates; a template's Send step still
    pauses for Safety Guard approval, and the Task Chain
    duplicate guard still blocks an identical re-run unless
    the user says 'dobara'. Real desktop untouched.

Commands (English + Roman Urdu):
  "template banao <naam>: <chain with {variables}>"
  "templates dikhao" / "template <naam> dikhao"
  "template <naam> chalao key=value, key2=value2"
  "template <naam> delete karo" / "template <naam> export karo"
  "template import karo {json}"
  "aakhri chain ko template banao naam <naam>"
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

from . import computer_control as _cc
from . import safety_guard as _sg
from . import task_chains as _tc

PLUGIN = {
    "name": "chain_templates",
    "description": (
        "Reusable Task Chain templates with fill-in {variables} "
        "and {var=default}: save a multi-app chain once, run it "
        "with fresh values in one sentence, missing values are "
        "asked for (never guessed, nothing half-runs), versioned "
        "re-saves, run counts, save-last-chain, portable JSON "
        "export/import, secrets refused, Send still pauses for "
        "Safety Guard approval. Actions: save | list | show | "
        "run | delete | export | import | save_last."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": "save | list | show | run | "
                               "delete | export | import | "
                               "save_last",
                "enum": ["save", "list", "show", "run", "delete",
                         "export", "import", "save_last"],
            },
            "text": {"type": "STRING",
                     "description": "Template command in plain "
                                    "words (name, body, values)"},
        },
        "required": ["action"],
    },
    "tier": "core",
    "brief": "Chain Templates: chain aik dafa save, {variables} "
             "se har dafa naya run — missing value par poochta hai.",
}

_VAR = re.compile(r"\{([a-zA-Z_][a-zA-Z0-9_]*)(?:=([^}]*))?\}")
_NAME = r"([a-zA-Z0-9][a-zA-Z0-9_-]*)"
# Reserved placeholders Task Chains resolves from live demo state.
_RESERVED = {"note_text", "calc_result", "calc_expr"}
_SECRET = re.compile(
    r"(password|passwd|api[_ ]?key|secret|token|otp)\s*[:=]\s*\S+",
    re.IGNORECASE)


# -- persisted templates ---------------------------------------------------------

def _file(session_memory) -> Path:
    return _cc._paths(session_memory).memory_dir / "chain_templates.json"


def load_templates(session_memory=None) -> list[dict]:
    try:
        data = json.loads(_file(session_memory)
                          .read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(
                data.get("templates"), list):
            return data["templates"]
    except Exception:
        pass
    return []


def _save_all(session_memory, templates: list[dict]) -> None:
    path = _file(session_memory)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"templates": templates[-50:]},
                               indent=2), encoding="utf-8")


def _find(templates: list[dict], name: str) -> dict | None:
    low = (name or "").strip().lower()
    return next((t for t in templates
                 if t["name"].lower() == low), None)


# -- variables -------------------------------------------------------------------

def variables(body: str) -> list[dict]:
    """[{name, default}] in first-use order; reserved excluded."""
    seen: dict[str, str | None] = {}
    for m in _VAR.finditer(body or ""):
        name = m.group(1)
        if name in _RESERVED:
            continue
        if name not in seen or (seen[name] is None
                                and m.group(2) is not None):
            seen[name] = m.group(2)
    return [{"name": n, "default": d} for n, d in seen.items()]


def render(body: str, values: dict) -> tuple[str, list[str]]:
    """Fill {variables}; returns (text, missing_names)."""
    missing: list[str] = []

    def sub(m: re.Match) -> str:
        name, default = m.group(1), m.group(2)
        if name in _RESERVED:
            return m.group(0)
        if name in values and str(values[name]).strip():
            return str(values[name]).strip()
        if default is not None:
            return default
        if name not in missing:
            missing.append(name)
        return m.group(0)

    return _VAR.sub(sub, body or ""), missing


def parse_values(text: str) -> dict:
    """'message=Invoice ready hai, amount=100' -> dict. Values
    may contain spaces; commas separate pairs."""
    values: dict[str, str] = {}
    for pair in (text or "").split(","):
        m = re.match(r"\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*=\s*(.+?)\s*$",
                     pair)
        if m:
            values[m.group(1)] = m.group(2).strip(" '\"")
    return values


# -- save / manage ---------------------------------------------------------------

def _validate(body: str) -> str:
    """'' when the body is a runnable chain, else a plain refusal."""
    if _SECRET.search(body or ""):
        return ("🛡️ Template mein secret (password/key/token) "
                "save nahi karta — woh hamesha aap ke paas "
                "rahega. Secret hata kar phir banao.")
    sample, _ = render(body, {v["name"]: "1"
                              for v in variables(body)})
    if not _tc.plan_chain(sample):
        return ("🧩 Ye template chain nahi ban rahi — kam az "
                "kam do demo apps chahiyein. Try karein: "
                "'template banao invoice: note mein "
                "\"{message}\" likho, calculator par "
                "{amount}+{tax} karo, phir mail mein note aur "
                "jawab bhej do'.")
    return ""


def save_template(session_memory, name: str, body: str) -> str:
    name = (name or "").strip()
    body = (body or "").strip()
    if not name or not body:
        return ("🧩 Template ka naam aur chain dono chahiyein. "
                "Try karein: 'template banao invoice: note mein "
                "\"{message}\" likho, calculator par "
                "{amount}+{tax} karo, phir mail mein note aur "
                "jawab bhej do'.")
    refusal = _validate(body)
    if refusal:
        return refusal
    templates = load_templates(session_memory)
    existing = _find(templates, name)
    var_line = ", ".join(
        "{" + v["name"] + ("=" + v["default"]
                           if v["default"] is not None else "")
        + "}" for v in variables(body)) or "koi variable nahi"
    if existing is not None:
        existing["body"] = body
        existing["version"] = int(existing.get("version", 1)) + 1
        existing["updated"] = time.strftime("%Y-%m-%d %H:%M")
        _save_all(session_memory, templates)
        _sg.audit(session_memory, "template_updated",
                  f"template {name} v{existing['version']}")
        return (f"🧩 Template '{name}' update ho gaya — ab "
                f"v{existing['version']}. Variables: {var_line}.\n"
                f"Chalane ke liye: 'template {name} chalao "
                "key=value, ...'.")
    record = {
        "name": name, "body": body, "version": 1, "runs": 0,
        "created": time.strftime("%Y-%m-%d %H:%M"),
        "updated": time.strftime("%Y-%m-%d %H:%M"),
        "last_run": None,
    }
    templates.append(record)
    _save_all(session_memory, templates)
    _sg.audit(session_memory, "template_saved",
              f"template {name} v1 ({var_line})")
    return (f"🧩 Template '{name}' save ho gaya (v1). "
            f"Variables: {var_line}.\n"
            f"Chalane ke liye: 'template {name} chalao "
            "key=value, ...' — missing value par mein poochunga, "
            "guess kabhi nahi karunga.")


def list_text(session_memory=None) -> str:
    templates = load_templates(session_memory)
    if not templates:
        return ("🧩 Abhi koi template nahi. Try karein: "
                "'template banao invoice: note mein "
                "\"{message}\" likho, calculator par "
                "{amount}+{tax} karo, phir mail mein note aur "
                "jawab bhej do'.")
    lines = [f"🧩 Nova Chain Templates ({len(templates)}):"]
    for t in templates:
        vars_ = ", ".join(v["name"] for v in variables(t["body"]))
        lines.append(f"• {t['name']} (v{t['version']}, "
                     f"{t['runs']} runs) — variables: "
                     f"{vars_ or 'koi nahi'}")
    return "\n".join(lines)


def show_text(session_memory, name: str) -> str:
    t = _find(load_templates(session_memory), name)
    if t is None:
        return (f"🧩 Template '{name}' nahi mila.\n"
                + list_text(session_memory))
    vars_ = ", ".join(
        v["name"] + (f" (default: {v['default']})"
                     if v["default"] is not None else "")
        for v in variables(t["body"])) or "koi nahi"
    return (f"🧩 Template '{t['name']}' v{t['version']} — "
            f"{t['runs']} runs, aakhri: {t['last_run'] or 'kabhi nahi'}\n"
            f"Variables: {vars_}\nChain: {t['body']}")


def delete_template(session_memory, name: str) -> str:
    templates = load_templates(session_memory)
    t = _find(templates, name)
    if t is None:
        return (f"🧩 Template '{name}' nahi mila.\n"
                + list_text(session_memory))
    _save_all(session_memory,
              [x for x in templates if x["name"] != t["name"]])
    _sg.audit(session_memory, "template_deleted",
              f"template {t['name']}")
    return f"🧩 Template '{t['name']}' delete ho gaya."


def export_text(session_memory, name: str) -> str:
    t = _find(load_templates(session_memory), name)
    if t is None:
        return (f"🧩 Template '{name}' nahi mila.\n"
                + list_text(session_memory))
    payload = {"nova_template": 1, "name": t["name"],
               "body": t["body"], "version": t["version"]}
    return ("🧩 Template export (ye JSON kisi aur Nova mein "
            "'template import karo <json>' se chalega):\n"
            + json.dumps(payload, ensure_ascii=False))


def import_template(session_memory, text: str) -> str:
    start = (text or "").find("{")
    if start < 0:
        return ("🧩 Import ke liye template JSON chahiyein — "
                "'template <naam> export karo' se milta hai.")
    try:
        data = json.loads(text[start:])
    except Exception:
        return "🧩 Ye JSON samajh nahi aaya — export wala poora JSON paste karein."
    if not isinstance(data, dict) or data.get("nova_template") != 1 \
            or not data.get("name") or not data.get("body"):
        return ("🧩 Ye Nova template JSON nahi hai — sirf "
                "'template export' wala format import hota hai.")
    return save_template(session_memory, str(data["name"]),
                         str(data["body"]))


def save_last_chain(session_memory, name: str) -> str:
    chains = _tc.load_chains(session_memory)
    if not chains:
        return ("🧩 Abhi koi Task Chain nahi chali, template "
                "kis ka banaun? Pehle chain chalao, phir "
                "'aakhri chain ko template banao naam <naam>'.")
    return save_template(session_memory, name,
                         chains[-1].get("goal", ""))


# -- run -------------------------------------------------------------------------

def run_template(session_memory, name: str, values: dict,
                 force: bool = False) -> str:
    templates = load_templates(session_memory)
    t = _find(templates, name)
    if t is None:
        return (f"🧩 Template '{name}' nahi mila.\n"
                + list_text(session_memory))
    text, missing = render(t["body"], values or {})
    if missing:
        example = ", ".join(f"{m}=..." for m in missing)
        return (f"🧩 Template '{t['name']}' ke liye ye values "
                f"missing hain: {', '.join(missing)}. Mein guess "
                "nahi karunga aur aadhi chain nahi chalaunga — "
                f"poora bolein: 'template {t['name']} chalao "
                f"{example}'.")
    t["runs"] = int(t.get("runs", 0)) + 1
    t["last_run"] = time.strftime("%Y-%m-%d %H:%M")
    _save_all(session_memory, templates)
    _sg.audit(session_memory, "template_run",
              f"template {t['name']} v{t['version']} "
              f"run #{t['runs']}")
    result = _tc.run_chain(session_memory, text, force=force)
    return (f"🧩 Template '{t['name']}' v{t['version']} "
            f"(run #{t['runs']}) — values bhar kar chain "
            "chalayi:\n" + result)


# -- command parsing ---------------------------------------------------------------

def run(parameters: dict, player=None, session_memory=None) -> str:
    params = parameters or {}
    action = str(params.get("action") or "list").strip().lower()
    text = str(params.get("text") or "")
    low = text.lower()
    result = None

    if action == "list":
        result = list_text(session_memory)
    elif action == "import":
        result = import_template(session_memory, text)
    elif action == "save_last":
        m = re.search(rf"naam\s+{_NAME}", text, re.IGNORECASE)
        result = save_last_chain(session_memory,
                                 m.group(1) if m else "")
    elif action == "save":
        m = re.search(rf"template\s+(?:banao|bana do|save karo|"
                      rf"create)\s+{_NAME}\s*:\s*(.+)$",
                      text, re.IGNORECASE | re.DOTALL)
        if m:
            result = save_template(session_memory, m.group(1),
                                   m.group(2))
        else:
            result = save_template(session_memory, "", "")
    elif action in ("show", "delete", "export", "run"):
        m = re.search(rf"template\s+{_NAME}", text, re.IGNORECASE)
        name = m.group(1) if m else ""
        if action == "show":
            result = show_text(session_memory, name)
        elif action == "delete":
            result = delete_template(session_memory, name)
        elif action == "export":
            result = export_text(session_memory, name)
        else:
            tail = text[m.end():] if m else ""
            tail = re.sub(r"^\s*(chalao|run karo|run|chalao:)\s*:?\s*",
                          "", tail, flags=re.IGNORECASE)
            result = run_template(
                session_memory, name, parse_values(tail),
                force="dobara" in low)
    else:
        result = ("Template action bataein: save, list, show, "
                  "run, delete, export, import ya save_last.")

    agent = (session_memory or {}).get("agent")
    hook = getattr(agent, "on_demo_desktop", None)
    if hook is not None:
        try:
            hook(_cc.load_state(session_memory))
        except Exception:
            pass
    return result
