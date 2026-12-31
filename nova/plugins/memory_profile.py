"""Memory Profile v2 — yaad par poora control (Day 12, 2026-12-23).

Research basis (Dec 2026, verified live): baray assistants ki memory
ab sirf "yaad rakhna" nahi — ChatGPT memory summary + saved memories
correct karne deta hai aur "Don't mention this again" bhi hai, Claude
memory ko topics mein dikhata/edit karwata hai, Gemini personal
context summary deta hai, Copilot save karne se pehle poochta hai.
Nova ka jawab local-first hai: Smart Memory ke facts ab topic-wise
dikhain, galat fact theek ho, koi baat "zikr mat karo" (mute) ho to
Context Engine usay jawabon mein istemal hi na kare, learning pause
ho sakay, aur poori memory JSON export/import ho — sab isi device
par, secrets hamesha refused, kuch invent nahi hota.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timedelta
from pathlib import Path

PLUGIN = {
    "name": "memory_profile",
    "description": (
        "Memory Profile v2: Smart Memory facts topic-wise, correct a "
        "wrong fact, mute ('don't mention this') so context never uses "
        "it, pause/resume learning, memory health check, JSON "
        "export/import. Local only, secrets refused. Actions: topics | "
        "correct | mute | unmute | pause | resume | status | health | "
        "export | import."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": "topics|correct|mute|unmute|pause|resume|"
                               "status|health|export|import",
                "enum": ["topics", "correct", "mute", "unmute", "pause",
                         "resume", "status", "health", "export", "import"],
            },
            "query": {"type": "STRING",
                      "description": "Fact id or words to find the fact"},
            "text": {"type": "STRING",
                     "description": "New fact text (correct) or JSON "
                                    "(import)"},
        },
        "required": ["action"],
    },
    "tier": "core",
    "brief": "Memory Profile v2: topics, correction, mute, pause, export.",
}

_SECRET_WORDS = ("password", "api key", "apikey", "token", "secret",
                 "otp", "pin code", "credit card", "cvv")
_TOPICS = {"name": "Naam", "city": "Shehar", "work": "Kaam",
           "company": "Agency/Company", "like": "Pasand",
           "dislike": "Pasand nahi", "project": "Project",
           "rule": "Usool", "note": "Notes"}


def _paths(session_memory):
    paths = (session_memory or {}).get("paths")
    if paths is None:
        from ..paths import NovaPaths
        paths = NovaPaths()
    return paths


def _state_file(session_memory) -> Path:
    return _paths(session_memory).memory_dir / "memory_profile.json"


def load_state(session_memory=None) -> dict:
    try:
        data = json.loads(_state_file(session_memory).read_text(
            encoding="utf-8"))
        if isinstance(data, dict):
            return {"paused": bool(data.get("paused")),
                    "muted": [str(x) for x in data.get("muted", [])]}
    except Exception:
        pass
    return {"paused": False, "muted": []}


def _save_state(session_memory, state: dict) -> None:
    path = _state_file(session_memory)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, ensure_ascii=False, indent=2),
                    encoding="utf-8")


def learning_paused(session_memory=None) -> bool:
    return load_state(session_memory)["paused"]


def muted_ids(session_memory=None) -> set:
    return set(load_state(session_memory)["muted"])


def _rows(session_memory) -> list[dict]:
    from . import smart_memory
    return smart_memory._load(session_memory)


def _save_rows(session_memory, rows) -> None:
    from . import smart_memory
    smart_memory._save(session_memory, rows)


def _find(rows, query: str):
    q = (query or "").strip().lower()
    if not q:
        return None
    for r in rows:
        if r.get("id") == q:
            return r
    hits = [r for r in rows if q in r.get("fact", "").lower()]
    return hits[0] if len(hits) == 1 else None


def topics_text(session_memory=None) -> str:
    rows = _rows(session_memory)
    state = load_state(session_memory)
    if not rows:
        return ("Memory Profile khaali hai — abhi kuch seekha nahi. "
                "'Yaad rakho ke ...' keh kar sikhayein.")
    muted = set(state["muted"])
    lines = [f"Nova Memory Profile v2 — {len(rows)} facts, "
             f"{len(muted)} muted, learning "
             f"{'PAUSED' if state['paused'] else 'ON'}:"]
    for cat, label in _TOPICS.items():
        items = [r for r in rows if r.get("category") == cat]
        if not items:
            continue
        lines.append(f"[{label}]")
        for r in items:
            mark = " (muted — zikr nahi hoga)" if r["id"] in muted else ""
            lines.append(f"• [{r['id']}] {r['fact']}{mark}")
    other = [r for r in rows if r.get("category") not in _TOPICS]
    for r in other:
        lines.append(f"• [{r['id']}] {r['fact']}")
    lines.append("Theek karna: 'yaad theek karo <purani baat> -> "
                 "<nayi baat>'. Mute: 'is baat ka zikr mat karo <baat>'.")
    return "\n".join(lines)


def correct(session_memory=None, query: str = "", text: str = "",
            now: datetime | None = None) -> str:
    now = now or datetime.now()
    # Allow one-string form: "purani baat -> nayi baat"
    if not text and "->" in (query or ""):
        query, text = [p.strip() for p in query.split("->", 1)]
    new = re.sub(r"\s+", " ", (text or "")).strip(" .!")
    if not new:
        return ("Nayi sahi baat bataiye: 'yaad theek karo <purani> -> "
                "<nayi>'. Kuch change nahi hua.")
    if any(w in new.lower() for w in _SECRET_WORDS):
        return "Ye secret lagta hai — memory mein save nahi hoga."
    rows = _rows(session_memory)
    row = _find(rows, query)
    if row is None:
        return (f"'{query}' se aik pakka fact nahi mila — 'memory "
                "topics' se id dekh kar theek karein. Kuch change "
                "nahi hua.")
    old = row["fact"]
    prefix = old.split(": ", 1)[0] + ": " if ": " in old else ""
    row["fact"] = new if ": " in new or not prefix else prefix + new
    row["corrected_at"] = now.strftime("%Y-%m-%d %H:%M")
    row["corrections"] = int(row.get("corrections", 0)) + 1
    _save_rows(session_memory, rows)
    return f"Theek kar diya: '{old}' -> '{row['fact']}'."


def _mute(session_memory, query: str, mute: bool) -> str:
    rows = _rows(session_memory)
    row = _find(rows, query)
    if row is None:
        return (f"'{query}' se aik pakka fact nahi mila — 'memory "
                "topics' se id bataiye.")
    state = load_state(session_memory)
    muted = set(state["muted"])
    if mute:
        muted.add(row["id"])
        msg = (f"Muted: '{row['fact']}' — ye yaad rahega lekin "
               "jawabon/context mein is ka zikr nahi hoga.")
    else:
        muted.discard(row["id"])
        msg = f"Unmuted: '{row['fact']}' — ab zikr ho sakta hai."
    state["muted"] = sorted(muted)
    _save_state(session_memory, state)
    return msg


def set_paused(session_memory=None, paused: bool = True) -> str:
    state = load_state(session_memory)
    state["paused"] = paused
    _save_state(session_memory, state)
    if paused:
        return ("Memory learning PAUSED — ab nayi baatein khud nahi "
                "seekhun ga. Purani yaad waisi ki waisi hai. "
                "'Memory resume karo' se dobara ON hoga.")
    return "Memory learning ON — nayi pakki baatein phir seekhun ga."


def health_text(session_memory=None, now: datetime | None = None) -> str:
    now = now or datetime.now()
    rows = _rows(session_memory)
    state = load_state(session_memory)
    if not rows:
        return "Memory health: khaali hai, koi fact nahi."
    seen, dupes = set(), 0
    for r in rows:
        key = r.get("fact", "").lower()
        dupes += key in seen
        seen.add(key)
    stale_before = (now - timedelta(days=180)).strftime("%Y-%m-%d")
    stale = [r for r in rows
             if (r.get("learned_at", "9999")[:10] < stale_before)]
    topics = {}
    for r in rows:
        topics[r.get("category", "?")] = topics.get(
            r.get("category", "?"), 0) + 1
    lines = [f"Memory health: {len(rows)} facts, "
             f"{len(topics)} topics, {len(state['muted'])} muted, "
             f"learning {'PAUSED' if state['paused'] else 'ON'}.",
             "Topics: " + ", ".join(f"{k}={v}" for k, v in
                                     sorted(topics.items())),
             f"Duplicates: {dupes}. 180 din se purane facts: "
             f"{len(stale)}" + (" — 'memory topics' mein dekh kar "
                                 "theek/bhool sakte hain." if stale
                                 else ".")]
    return "\n".join(lines)


def export_text(session_memory=None) -> str:
    rows = _rows(session_memory)
    payload = {"nova_memory_profile": 2, "facts": rows,
               "muted": load_state(session_memory)["muted"]}
    return ("Memory export (JSON, sirf aapke liye — kahin upload "
            "nahi hua):\n" + json.dumps(payload, ensure_ascii=False))


def import_text(session_memory=None, text: str = "") -> str:
    try:
        data = json.loads(text or "")
        facts = data.get("facts") if isinstance(data, dict) else data
        if not isinstance(facts, list):
            raise ValueError
    except Exception:
        return ("Import nahi hua — sahi JSON nahi mila. 'Memory "
                "export karo' wala JSON dein.")
    rows = _rows(session_memory)
    have = {r.get("fact", "").lower() for r in rows}
    added = refused = 0
    for item in facts:
        if not isinstance(item, dict):
            continue
        fact = re.sub(r"\s+", " ", str(item.get("fact", ""))).strip()
        if not fact:
            continue
        if any(w in fact.lower() for w in _SECRET_WORDS):
            refused += 1
            continue
        if fact.lower() in have:
            continue
        cat = str(item.get("category", "note"))
        fid = str(item.get("id") or hashlib.sha1(
            f"{cat}:{fact.lower()}".encode()).hexdigest()[:8])
        rows.append({"id": fid, "category": cat, "fact": fact[:200],
                     "learned_at": str(item.get(
                         "learned_at",
                         datetime.now().strftime("%Y-%m-%d %H:%M"))),
                     "source": "import"})
        have.add(fact.lower())
        added += 1
    _save_rows(session_memory, rows)
    return (f"Memory import mukammal: {added} naye facts add, "
            f"{refused} secret refused, duplicates skip.")


def run(parameters: dict, player=None, session_memory=None) -> str:
    p = parameters or {}
    action = p.get("action", "topics")
    query = p.get("query", "") or p.get("text", "") if action in (
        "mute", "unmute") else p.get("query", "")
    if action == "correct":
        return correct(session_memory, p.get("query", ""),
                       p.get("text", ""))
    if action == "mute":
        return _mute(session_memory, query, True)
    if action == "unmute":
        return _mute(session_memory, query, False)
    if action == "pause":
        return set_paused(session_memory, True)
    if action == "resume":
        return set_paused(session_memory, False)
    if action == "health":
        return health_text(session_memory)
    if action == "export":
        return export_text(session_memory)
    if action == "import":
        return import_text(session_memory, p.get("text", ""))
    return topics_text(session_memory)
