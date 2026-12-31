"""Persona Hub — naam, lehja, voice reply mode, skill notes,
team view (Day 21, 2026-12-30).

Research basis (verified live 2026-12-30): Nous Research ka
Hermes Agent (MIT, github.com/NousResearch/hermes-agent) —
personality ek editable file se, /voice on|tts|off modes,
complex task ke baad skill creation, gateway platforms,
approval subsystem, cron, subagent team/kanban view.
Study notes: ~/workspace/hermes-study-notes.md. Code copy nahi —
khayal apne clean code mein, Nova ke safety rules ke saath:

  * Personality: naam (default Nova) + style butler | dost |
    ceo | assistant | mentor settings (config profile) se.
    Greeting waqt ke hisaab se style mein, aur model replies
    par personality_instruction() se asar (agent.py).
  * Voice reply mode: always (har jawab bola jaye) |
    voice_only (sirf voice sawal ka jawab bola jaye) | off
    (sirf typed). Config voice.reply_mode + voice_replies sync.
  * Skill learning ka mehfooz pehla hissa: aik hi kaam 3 dafa
    record ho to skill note banta hai — lekin status PENDING.
    Muhammad ki approval ('skill approve <id>') ke baghair
    skill kabhi active nahi hoti. Autonomous activation nahi.
  * Team view: Agent Inbox ke kaam status columns mein,
    pending approval, pending skill notes, agli routines —
    aik board par, Morning Rundown se aage.

Honest layer: sab local records; gateway platforms (phone se
kaam dena) abhi nahi banaya — security design pehle chahiye.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

PLUGIN = {
    "name": "persona_hub",
    "description": (
        "Nova Persona Hub: assistant name + personality style "
        "(butler/dost/ceo/assistant/mentor) with styled greeting, "
        "voice reply mode (always/voice_only/off), safe skill "
        "learning notes (pending until user approves), and a "
        "team view board of working/needs-input/done tasks, "
        "pending approvals and next routines. Actions: status | "
        "greeting | set_style | set_name | voice_mode | "
        "skill_note | skill_list | skill_approve | "
        "skill_reject | team_view | team_board | "
        "agent_update | team_approve | team_reject."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": "status | greeting | set_style | "
                               "set_name | voice_mode | "
                               "skill_note | skill_list | "
                               "skill_approve | skill_reject | "
                               "team_view | team_board | "
                               "agent_update | team_approve | "
                               "team_reject",
                "enum": ["status", "greeting", "set_style",
                         "set_name", "voice_mode", "skill_note",
                         "skill_list", "skill_approve",
                         "skill_reject", "team_view"],
            },
            "text": {"type": "STRING",
                     "description": "Style name, assistant name, "
                                    "voice mode, task title or "
                                    "skill id"},
        },
        "required": ["action"],
    },
    "tier": "core",
    "brief": "Persona Hub: naam/lehja, voice reply mode, "
             "approval-wali skill notes, team view board.",
}

STYLES = ("butler", "dost", "ceo", "assistant", "mentor")
VOICE_MODES = ("always", "voice_only", "off")
SKILL_THRESHOLD = 3

_STYLE_LABEL = {
    "butler": "Butler (adab, 'sir', mukhtasar report)",
    "dost": "Dost (garam, dostana, hosla afzai)",
    "ceo": "CEO (numbers pehle, faisla, agla qadam)",
    "assistant": "Assistant (seedha, practical, mukhtasar)",
    "mentor": "Mentor (step-by-step samjhaye, misal ke saath)",
}


def _config(session_memory):
    return (session_memory or {}).get("config")


def _paths(session_memory):
    paths = (session_memory or {}).get("paths")
    if paths is None:
        from ..paths import NovaPaths
        paths = NovaPaths()
        paths.ensure()
    return paths


def _get(session_memory, *keys, default=None):
    cfg = _config(session_memory)
    if cfg is None:
        return default
    try:
        return cfg.get(*keys, default=default)
    except Exception:
        return default


def _set(session_memory, *keys, value) -> bool:
    cfg = _config(session_memory)
    if cfg is None:
        return False
    try:
        cfg.set(*keys, value=value)
        return True
    except Exception:
        return False


# -- personality -------------------------------------------------------------

def assistant_name(session_memory=None) -> str:
    name = str(_get(session_memory, "profile", "assistant_name",
                    default="Nova") or "Nova").strip()
    return name[:40] or "Nova"


def style(session_memory=None) -> str:
    # Default CEO — Muhammad verdict 2026-12-30 (Persona Hub).
    value = str(_get(session_memory, "profile", "personality",
                     default="ceo") or "ceo").lower()
    if value == "best_friend":
        return "dost"
    return value if value in STYLES else "ceo"


def greeting(session_memory=None, now: datetime | None = None) -> str:
    now = now or datetime.now()
    hour = now.hour
    if hour < 12:
        waqt = "Subah bakhair"
    elif hour < 17:
        waqt = "Dopahar bakhair"
    elif hour < 21:
        waqt = "Shaam bakhair"
    else:
        waqt = "Raat bakhair"
    name = assistant_name(session_memory)
    first = str(_get(session_memory, "profile", "first_name",
                     default="") or "").strip()
    st = style(session_memory)
    if st == "butler":
        who = f", {first} sir" if first else ", sir"
        return (f"{waqt}{who}. Main {name} hazir hoon — "
                "aaj ka kaam shuru karein?")
    if st == "dost":
        who = f" {first}" if first else " dost"
        return (f"{waqt}{who}! Main {name} — batao, aaj kya "
                "karna hai, mil kar karte hain.")
    if st == "ceo":
        return (f"{waqt}. {name} reporting — urgent pehle, "
                "phir focus, phir agla qadam. 'morning rundown' "
                "se shuru karein?")
    if st == "mentor":
        return (f"{waqt}! Main {name}, aap ka mentor — aaj jo "
                "seekhna ya karna hai, step by step chalte hain.")
    who = f" {first}" if first else ""
    return f"{waqt}{who}. Main {name} hoon — main kya kar sakta hoon?"


def set_style(session_memory, text: str) -> str:
    value = str(text or "").strip().lower()
    aliases = {"best_friend": "dost", "friend": "dost",
               "jarvis": "butler", "manager": "ceo"}
    value = aliases.get(value, value)
    if value not in STYLES:
        return ("Style samajh nahi aaya. Options: "
                + ", ".join(STYLES)
                + ". Misal: 'personality butler karo'.")
    if not _set(session_memory, "profile", "personality",
                value=value):
        return "Style save nahi ho saka — settings file check karein."
    return (f"🎭 Personality ab {_STYLE_LABEL[value]} hai.\n"
            + greeting(session_memory))


def set_name(session_memory, text: str) -> str:
    name = str(text or "").strip()[:40]
    if not name:
        return "Naam khaali hai — misal: 'tumhara naam Jarvis rakho'."
    if not _set(session_memory, "profile", "assistant_name",
                value=name):
        return "Naam save nahi ho saka — settings file check karein."
    return (f"🎭 Theek hai, ab mera naam {name} hai.\n"
            + greeting(session_memory))


# -- voice reply mode --------------------------------------------------------

def voice_mode(session_memory=None) -> str:
    mode = str(_get(session_memory, "voice", "reply_mode",
                    default="") or "").lower()
    if mode in VOICE_MODES:
        return mode
    replies = _get(session_memory, "voice", "voice_replies",
                   default=True)
    return "always" if replies else "off"


def should_speak(session_memory=None, source: str = "chat") -> bool:
    mode = voice_mode(session_memory)
    if mode == "off":
        return False
    if mode == "voice_only":
        return source == "voice"
    return True


def set_voice_mode(session_memory, text: str) -> str:
    value = str(text or "").strip().lower().replace("-", "_") \
        .replace(" ", "_")
    aliases = {"on": "always", "tts": "always", "har": "always",
               "voice": "voice_only", "sirf_voice": "voice_only",
               "band": "off", "mute": "off"}
    value = aliases.get(value, value)
    if value not in VOICE_MODES:
        return ("Voice mode options: always (har jawab bola "
                "jaye), voice_only (sirf voice sawal ka jawab), "
                "off (sirf typed). Misal: 'voice reply always'.")
    ok = _set(session_memory, "voice", "reply_mode", value=value)
    _set(session_memory, "voice", "voice_replies",
         value=value != "off")
    if not ok:
        return "Voice mode save nahi ho saka — settings check karein."
    label = {"always": "har jawab bola jayega",
             "voice_only": "sirf voice sawal ka jawab bola jayega, "
                           "typed par khamosh",
             "off": "jawab sirf typed aayega, awaaz band"}[value]
    return f"🔊 Voice reply mode: {value} — {label}."


# -- skill notes (approval-gated learning) -----------------------------------

def _skill_file(session_memory) -> Path:
    return _paths(session_memory).memory_dir / "skill_notes.json"


def _load_skills(session_memory) -> dict:
    try:
        data = json.loads(
            _skill_file(session_memory).read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data.setdefault("counts", {})
            data.setdefault("notes", [])
            return data
    except Exception:
        pass
    return {"counts": {}, "notes": []}


def _save_skills(session_memory, data: dict) -> None:
    path = _skill_file(session_memory)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False),
                   encoding="utf-8")
    tmp.replace(path)


def record_task(session_memory, title: str,
                now: datetime | None = None) -> str:
    """Aik kaam record karo; teesri dafa par skill note (pending)
    banta hai. Approval ke baghair active kabhi nahi."""
    title = str(title or "").strip()[:160]
    if not title:
        return "Kaam ka naam khaali hai."
    now = now or datetime.now()
    data = _load_skills(session_memory)
    key = title.lower()
    data["counts"][key] = int(data["counts"].get(key) or 0) + 1
    count = data["counts"][key]
    existing = [n for n in data["notes"]
                if n.get("title", "").lower() == key
                and n.get("status") in ("pending", "active")]
    made = None
    if count >= SKILL_THRESHOLD and not existing:
        nid = max([int(n.get("id") or 0) for n in data["notes"]]
                  or [0]) + 1
        made = {"id": nid, "title": title, "status": "pending",
                "uses": count,
                "created": now.strftime("%Y-%m-%d %H:%M"),
                "note": (f"Ye kaam {count} dafa hua hai. Skill "
                         "active karne se Nova is ka tayyar "
                         "tareeqa yaad rakhegi — pehle aap ki "
                         "approval lazmi hai.")}
        data["notes"].append(made)
    _save_skills(session_memory, data)
    if made:
        return (f"🧠 Skill note #{made['id']} ban gaya (PENDING): "
                f"{title} — ye kaam {count} dafa hua hai. "
                f"'skill approve {made['id']}' kahen to active "
                "hoga, warna nahi. Approval ke baghair kuch "
                "active nahi hota.")
    return (f"📝 Record ho gaya: {title} ({count}/"
            f"{SKILL_THRESHOLD} — teesri dafa par skill note "
            "banega, approval ke saath).")


def skill_list(session_memory=None) -> str:
    data = _load_skills(session_memory)
    notes = data["notes"]
    if not notes:
        return ("🧠 Koi skill note nahi hai. Aik hi kaam 3 dafa "
                "record ho to note banta hai — 'skill note: "
                "<kaam>' se record karein.")
    lines = ["🧠 Skill notes (approval ke baghair active nahi):"]
    icon = {"pending": "🟠", "active": "🟢", "rejected": "🔴"}
    for n in notes:
        lines.append(f"  {icon.get(n.get('status'), '•')} "
                     f"#{n.get('id')} [{n.get('status')}] "
                     f"{n.get('title')} (uses {n.get('uses')})")
    lines.append("'skill approve <id>' / 'skill reject <id>'")
    return "\n".join(lines)


def _decide_skill(session_memory, text: str, status: str) -> str:
    digits = "".join(c for c in str(text or "") if c.isdigit())
    if not digits:
        return "Skill id dein — misal: 'skill approve 1'."
    data = _load_skills(session_memory)
    for n in data["notes"]:
        if int(n.get("id") or 0) == int(digits):
            if n.get("status") != "pending":
                return (f"Skill #{digits} pehle se "
                        f"{n.get('status')} hai.")
            n["status"] = status
            _save_skills(session_memory, data)
            if status == "active":
                return (f"🟢 Skill #{digits} active ho gayi: "
                        f"{n.get('title')} — aap ki approval se.")
            return f"🔴 Skill #{digits} reject ho gayi: {n.get('title')}."
    return f"Skill #{digits} nahi mili — 'skill list' dekhein."


# -- team view ----------------------------------------------------------------

def team_view(session_memory=None,
              now: datetime | None = None) -> str:
    now = now or datetime.now()
    from . import agent_inbox, routines, safety_guard

    def safe(fn, default):
        try:
            return fn()
        except Exception:
            return default

    tasks = safe(lambda: agent_inbox._load(session_memory),
                 {"tasks": []}).get("tasks") or []
    pending = safe(lambda: safety_guard.pending(session_memory),
                   None)
    notes = _load_skills(session_memory)["notes"]
    skill_pending = [n for n in notes if n.get("status") == "pending"]
    upcoming = []
    for r in safe(lambda: routines.load_routines(session_memory),
                  []):
        if not r.get("enabled"):
            continue
        nxt = safe(lambda r=r: routines.next_run(r["schedule"],
                                                  now), None)
        if nxt is not None:
            upcoming.append((nxt, r))
    upcoming.sort(key=lambda pair: pair[0])

    lines = [f"👥 {assistant_name(session_memory)} Team View — "
             f"{now.strftime('%A, %d %B %H:%M')}"]
    columns = (("needs_input", "🟠 Needs Input — aap ka jawab"),
               ("working", "🔵 Working — chal raha hai"),
               ("done", "🟢 Done — ho gaya"),
               ("failed", "🔴 Failed — ruka hua"))
    for status, label in columns:
        rows = [t for t in tasks if t.get("status") == status]
        lines.append(f"{label} ({len(rows)}):")
        for t in rows[:4]:
            extra = ""
            if status == "needs_input" and t.get("question"):
                extra = f" — {str(t['question'])[:80]}"
            if t.get("queue"):
                extra += f" (+{len(t['queue'])} queue)"
            lines.append(f"  • #{t.get('id')} {t.get('title')}{extra}")
        if not rows:
            lines.append("  • —")
    lines.append("⏳ Aap ki approval ka intezar:")
    if pending:
        lines.append("  • Safety approval: "
                     + str(pending.get("text") or "")[:100])
    for n in skill_pending[:3]:
        lines.append(f"  • Skill note #{n.get('id')}: "
                     f"{n.get('title')} — 'skill approve "
                     f"{n.get('id')}'")
    if not pending and not skill_pending:
        lines.append("  • — kuch pending nahi")
    lines.append("⏰ Agli routines:")
    if upcoming:
        for nxt, r in upcoming[:3]:
            lines.append(f"  • {nxt.strftime('%a %d %b %H:%M')} — "
                         f"#{r.get('id')} {r.get('name')}")
    else:
        lines.append("  • — koi routine scheduled nahi")
    return "\n".join(lines)


# -- 7-agent team board (Day 24, Muhammad order 2026-12-31) -----------------
# Weblitex 7-agent team (~/workspace/weblitex-team/) Nova board par.
# Boss Muhammad hai: CEO card faisla pending ho to approval gate —
# 'team approve'/'team reject' ke baghair kuch aage nahi badhta.

AGENT_TEAM = (
    ("ceo", "CEO", "Kya banana hai, priority"),
    ("product", "Product Manager", "Features, user zaroorat"),
    ("designer", "Designer", "Screens/posters, brand kit"),
    ("developer", "Developer", "Code, clean build"),
    ("tester", "Tester", "Bugs, quality gate"),
    ("marketer", "Marketer", "Launch/social, honest claims"),
    ("support", "Support", "Customer replies draft"),
)
AGENT_STATES = ("intezar", "working", "done", "faisla_chahiye")
_STATE_LABEL = {"intezar": "⏳ Intezar", "working": "🔵 Kaam kar raha",
                "done": "🟢 Done", "faisla_chahiye": "🟠 Faisla chahiye"}
# Pehli dafa board sample run se seed hota hai (sach label ke saath).
_TEAM_SEED = {
    "ceo": ("faisla_chahiye",
            "Sample run: AI Workforce service page banana hai — "
            "Muhammad ki haan/naa chahiye"),
    "product": ("done", "Features tayyar, price table kaat diya"),
    "designer": ("done", "Brand-kit screen plan tayyar"),
    "developer": ("intezar", "Code Muhammad ke haan ke baad"),
    "tester": ("done", "Checklist tayyar, click test code ke baad"),
    "marketer": ("intezar", "Post draft tayyar, page live ke baad"),
    "support": ("done", "Fee sawal ka standard jawab tayyar"),
}


def _team_file(session_memory) -> Path:
    return _paths(session_memory).memory_dir / "team_board.json"


def team_board_data(session_memory=None) -> dict:
    saved = {}
    try:
        data = json.loads(
            _team_file(session_memory).read_text(encoding="utf-8"))
        if isinstance(data, dict):
            saved = data.get("agents") or {}
    except Exception:
        pass
    cards = []
    for key, name, role in AGENT_TEAM:
        row = saved.get(key) or {}
        state = row.get("state") or _TEAM_SEED[key][0]
        if state not in AGENT_STATES:
            state = "intezar"
        cards.append({"key": key, "name": name, "role": role,
                      "state": state,
                      "summary": str(row.get("summary")
                                     or _TEAM_SEED[key][1])[:160]})
    return {"cards": cards,
            "decision_pending": any(
                c["state"] == "faisla_chahiye" for c in cards)}


def _save_team(session_memory, cards) -> None:
    path = _team_file(session_memory)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(
        {"agents": {c["key"]: {"state": c["state"],
                               "summary": c["summary"]}
                    for c in cards}},
        indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def team_board(session_memory=None) -> str:
    data = team_board_data(session_memory)
    lines = ["👥 7-Agent Team Board — boss Muhammad, "
             "AI sirf draft deta hai"]
    for c in data["cards"]:
        lines.append(f"{_STATE_LABEL[c['state']]}  {c['name']} — "
                     f"{c['role']}")
        lines.append(f"    Akhri draft: {c['summary']}")
    if data["decision_pending"]:
        lines.append("🔒 Approval gate: CEO ka faisla pending hai — "
                     "'team approve' ya 'team reject' kahen, "
                     "us ke baghair kuch aage nahi badhega.")
    return "\n".join(lines)


def agent_update(session_memory, text: str) -> str:
    parts = [x.strip() for x in str(text or "").split("|", 2)]
    if len(parts) < 2:
        return ("Format: agent_update ceo|working|khulasa — "
                "states: " + ", ".join(AGENT_STATES))
    key, state = parts[0].lower(), parts[1].lower()
    if key not in [k for k, _, _ in AGENT_TEAM]:
        return "Agent nahi mila: " + ", ".join(
            k for k, _, _ in AGENT_TEAM)
    if state not in AGENT_STATES:
        return "State options: " + ", ".join(AGENT_STATES)
    cards = team_board_data(session_memory)["cards"]
    for c in cards:
        if c["key"] == key:
            c["state"] = state
            if len(parts) > 2 and parts[2]:
                c["summary"] = parts[2][:160]
    _save_team(session_memory, cards)
    return team_board(session_memory)


def team_decide(session_memory, approved: bool) -> str:
    cards = team_board_data(session_memory)["cards"]
    pending = [c for c in cards if c["state"] == "faisla_chahiye"]
    if not pending:
        return "Koi faisla pending nahi hai — board saaf hai."
    for c in pending:
        c["state"] = "done" if approved else "intezar"
        c["summary"] = (c["summary"] + (" — Muhammad ne approve "
                        "kiya" if approved else
                        " — Muhammad ne reject kiya"))[:160]
    if approved:
        for c in cards:
            if c["key"] == "developer" and c["state"] == "intezar":
                c["state"] = "working"
                c["summary"] = "Approval mil gayi — code shuru"
    _save_team(session_memory, cards)
    return ("✅ Faisla approve ho gaya.\n" if approved else
            "🔴 Faisla reject ho gaya.\n") + team_board(session_memory)


def status_text(session_memory=None) -> str:
    data = _load_skills(session_memory)
    pending = sum(1 for n in data["notes"]
                  if n.get("status") == "pending")
    active = sum(1 for n in data["notes"]
                 if n.get("status") == "active")
    return (f"🎭 Persona Hub — naam: {assistant_name(session_memory)}, "
            f"style: {_STYLE_LABEL[style(session_memory)]}, "
            f"voice reply: {voice_mode(session_memory)}, "
            f"skill notes: {pending} pending / {active} active.\n"
            + greeting(session_memory))


def run(parameters: dict, player=None, session_memory=None) -> str:
    action = str((parameters or {}).get("action")
                 or "status").strip().lower()
    text = str((parameters or {}).get("text") or "")
    try:
        if action == "greeting":
            return greeting(session_memory)
        if action == "set_style":
            return set_style(session_memory, text)
        if action == "set_name":
            return set_name(session_memory, text)
        if action == "voice_mode":
            return set_voice_mode(session_memory, text)
        if action == "skill_note":
            return record_task(session_memory, text)
        if action == "skill_list":
            return skill_list(session_memory)
        if action == "skill_approve":
            return _decide_skill(session_memory, text, "active")
        if action == "skill_reject":
            return _decide_skill(session_memory, text, "rejected")
        if action == "team_view":
            return team_view(session_memory)
        if action == "team_board":
            return team_board(session_memory)
        if action == "agent_update":
            return agent_update(session_memory, text)
        if action == "team_approve":
            return team_decide(session_memory, True)
        if action == "team_reject":
            return team_decide(session_memory, False)
        return status_text(session_memory)
    except Exception as exc:  # plugin kabhi raise nahi karta
        return f"Persona Hub nahi chal saka: {exc}"
