"""Smart Memory — Nova khud seekhta hai (Day 2 daily upgrade, 2026-12-13).

Research basis (Dec 2026, verified live): persistent memory became the
core of every big assistant — Meta Muse remembers preferences/rules/
projects across conversations, ChatGPT Dots / Gemini minis / Claude
Duet all learn preferences and keep them between sessions, and the top
open-source Jarvis agents shipped layered local memory + profile
auto-learning. Nova's version is local-first, deterministic and honest:

  learn    Extract a durable fact from plain Roman Urdu / English
           ("mera naam ... hai", "mujhe ... pasand hai",
           "yaad rakho ke ...", "I live in ...") and store it.
  recall   Search learned facts by keywords, ranked by overlap.
  profile  "Mere baare mein kya yaad hai" — grouped profile summary.
  forget   Delete a fact by id or matching words. User is in control.
  list     Every learned fact with id, category and date.

Rules: secrets (password / key / token / OTP) are REFUSED, never
stored. Same single-value fact (name, city, work) updates in place
instead of piling duplicates. Everything stays on this device in
memory/smart_memory.json — nothing is uploaded, nothing invented:
if Nova has not learned it, Nova says so plainly.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime
from pathlib import Path

PLUGIN = {
    "name": "smart_memory",
    "description": (
        "Nova's auto-learning memory: learns durable facts about the user "
        "from conversation (name, city, work, likes, projects, rules) in "
        "Roman Urdu or English, recalls them, shows a profile summary, and "
        "forgets on request. Secrets are refused. Actions: learn | recall "
        "| profile | forget | list."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": "learn | recall | profile | forget | list",
                "enum": ["learn", "recall", "profile", "forget", "list"],
            },
            "text": {"type": "STRING",
                     "description": "Sentence to learn from (learn only)"},
            "query": {"type": "STRING",
                      "description": "Words to recall / forget"},
        },
        "required": ["action"],
    },
    "tier": "core",
    "brief": "Auto-learning memory: facts seekhna, yaad karna, profile, bhoolna.",
}

_SECRET_WORDS = ("password", "api key", "apikey", "token", "secret",
                 "otp", "pin code", "credit card", "cvv")
_SINGLE_VALUE = {"name", "city", "work", "company"}

# (regex, category, fact-template) — deterministic, Roman Urdu + English.
_PATTERNS = [
    (r"mera naam\s+(.+?)\s+hai\b", "name", "Naam: {v}"),
    (r"my name is\s+(.+)", "name", "Naam: {v}"),
    (r"main\s+(.+?)\s+mein rehta(?:\s+hoon)?\b", "city", "Shehar: {v}"),
    (r"main\s+(.+?)\s+mein rehti(?:\s+hoon)?\b", "city", "Shehar: {v}"),
    (r"i live in\s+(.+)", "city", "Shehar: {v}"),
    (r"mera kaam\s+(.+?)\s+hai\b", "work", "Kaam: {v}"),
    (r"i work as\s+(.+)", "work", "Kaam: {v}"),
    (r"meri (?:agency|company)\s+(.+?)\s+hai\b", "company",
     "Agency/Company: {v}"),
    (r"mujhe\s+(.+?)\s+pasand nahi\b", "dislike", "Pasand nahi: {v}"),
    (r"i (?:don'?t like|dislike|hate)\s+(.+)", "dislike",
     "Pasand nahi: {v}"),
    (r"mujhe\s+(.+?)\s+pasand hai\b", "like", "Pasand: {v}"),
    (r"i (?:like|love)\s+(.+)", "like", "Pasand: {v}"),
    (r"mera project\s+(.+?)\s+hai\b", "project", "Project: {v}"),
    (r"main\s+(.+?)\s+par kaam kar raha\b", "project", "Project: {v}"),
    (r"main hamesha\s+(.+)", "rule", "Hamesha: {v}"),
    (r"i always\s+(.+)", "rule", "Hamesha: {v}"),
    (r"(?:yaad rakho|note kar lo|yaad rakhna)(?:\s+ke)?\s+(.+)",
     "note", "{v}"),
    (r"remember(?:\s+that)?\s+(.+)", "note", "{v}"),
]


def _paths(session_memory):
    paths = (session_memory or {}).get("paths")
    if paths is None:
        from ..paths import NovaPaths
        paths = NovaPaths()
    return paths


def _file(session_memory) -> Path:
    return _paths(session_memory).memory_dir / "smart_memory.json"


def _load(session_memory) -> list[dict]:
    try:
        data = json.loads(_file(session_memory).read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _save(session_memory, rows: list[dict]) -> None:
    path = _file(session_memory)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rows, ensure_ascii=False, indent=2),
                    encoding="utf-8")


def _clean(value: str) -> str:
    value = re.sub(r"\s+", " ", value).strip(" .!،,")
    return value[:160].strip()


def extract_facts(text: str) -> list[dict]:
    """Deterministic extraction. Returns [] when nothing durable found."""
    if (text or "").strip().endswith("?"):
        return []  # a question is not a fact to learn
    low = " " + (text or "").strip().lower() + " "
    if any(w in low for w in _SECRET_WORDS):
        return [{"category": "secret", "fact": ""}]
    facts = []
    for pattern, category, template in _PATTERNS:
        match = re.search(pattern, low)
        if not match:
            continue
        value = _clean(match.group(1))
        # Questions / too-short fragments are not facts.
        if len(value) < 2 or "?" in value or value in ("kya", "what"):
            continue
        fact = template.format(v=value)
        if all(f["fact"].lower() != fact.lower() for f in facts):
            facts.append({"category": category, "fact": fact})
        if category in _SINGLE_VALUE or category == "note":
            break  # one clear fact per sentence is enough
    return facts


def learn(session_memory=None, text: str = "",
          now: datetime | None = None) -> str:
    now = now or datetime.now()
    from . import memory_profile
    if memory_profile.learning_paused(session_memory):
        return ("Memory learning paused hai — ye baat save nahi ki. "
                "'Memory resume karo' bolein to phir seekhun ga.")
    facts = extract_facts(text)
    if facts and facts[0]["category"] == "secret":
        return ("Ye secret lagta hai — password/key/token main memory "
                "mein kabhi save nahi karta. Safe jagah rakhein.")
    if not facts:
        return ("Is baat mein yaad rakhne wala koi pakka fact nahi mila. "
                "Aise bolein: 'yaad rakho ke ...' ya 'mujhe ... pasand hai'.")
    rows = _load(session_memory)
    learned = []
    for item in facts:
        category, fact = item["category"], item["fact"]
        if category in _SINGLE_VALUE:
            rows = [r for r in rows if r.get("category") != category]
        if any(r.get("fact", "").lower() == fact.lower() for r in rows):
            learned.append(f"{fact} (pehle se yaad tha)")
            continue
        fid = hashlib.sha1(
            f"{category}:{fact.lower()}".encode()).hexdigest()[:8]
        rows.append({"id": fid, "category": category, "fact": fact,
                     "learned_at": now.strftime("%Y-%m-%d %H:%M"),
                     "source": _clean(text)[:200]})
        learned.append(fact)
    _save(session_memory, rows)
    return "Yaad kar liya: " + "; ".join(learned) + "."


def _score(query: str, fact: str) -> int:
    words = {w for w in re.findall(r"[a-z0-9]+", query.lower())
             if len(w) > 2}
    return sum(1 for w in words if w in fact.lower())


def recall(session_memory=None, query: str = "") -> str:
    rows = _load(session_memory)
    if not rows:
        return ("Abhi meri Smart Memory khaali hai — kuch seekha nahi. "
                "'Yaad rakho ke ...' keh kar sikhayein.")
    ranked = sorted(rows, key=lambda r: -_score(query, r["fact"]))
    hits = [r for r in ranked if _score(query, r["fact"]) > 0][:5]
    if not hits:
        return (f"'{_clean(query)}' ke baare mein kuch yaad nahi — "
                "main andaza nahi lagata. 'Mere baare mein kya yaad hai' "
                "pooch kar sab dekh lein.")
    lines = "\n".join(f"• {r['fact']}" for r in hits)
    return f"Yaad hai:\n{lines}"


_LABELS = {"name": "Naam", "city": "Shehar", "work": "Kaam",
           "company": "Agency/Company", "like": "Pasand",
           "dislike": "Pasand nahi", "project": "Project",
           "rule": "Usool", "note": "Notes"}


def profile_text(session_memory=None) -> str:
    rows = _load(session_memory)
    if not rows:
        return ("Abhi aapke baare mein kuch seekha nahi. Baat-cheet mein "
                "'mera naam ... hai', 'mujhe ... pasand hai' ya "
                "'yaad rakho ke ...' bolein — main khud yaad kar loon ga.")
    lines = [f"Nova Smart Memory — aapke baare mein {len(rows)} "
             "baatein yaad hain:"]
    for category, label in _LABELS.items():
        items = [r["fact"].split(": ", 1)[-1] for r in rows
                 if r.get("category") == category]
        if items:
            lines.append(f"{label}: " + "; ".join(items))
    lines.append("Koi baat bhulani ho to bolein: 'bhool jao ...'.")
    return "\n".join(lines)


def list_text(session_memory=None) -> str:
    rows = _load(session_memory)
    if not rows:
        return "Smart Memory khaali hai — abhi kuch seekha nahi."
    lines = ["Smart Memory (sab facts):"]
    for r in rows:
        lines.append(f"• [{r['id']}] {r['fact']} "
                     f"({r.get('learned_at', '')})")
    return "\n".join(lines)


def forget(session_memory=None, query: str = "") -> str:
    rows = _load(session_memory)
    query = _clean(query).lower()
    if not query:
        return "Kya bhoolun? Fact ke alfaaz ya id bataiye."
    keep, removed = [], []
    for r in rows:
        if r["id"] == query or _score(query, r["fact"]) > 0 \
                and all(w in r["fact"].lower()
                        for w in re.findall(r"[a-z0-9]+", query)
                        if len(w) > 2):
            removed.append(r)
        else:
            keep.append(r)
    if not removed:
        return f"'{query}' se milta koi fact yaad nahi tha — kuch nahi bhula."
    _save(session_memory, keep)
    return "Bhool gaya: " + "; ".join(r["fact"] for r in removed) + "."


def run(parameters: dict, player=None, session_memory=None) -> str:
    action = (parameters or {}).get("action", "profile")
    if action == "learn":
        return learn(session_memory, (parameters or {}).get("text", ""))
    if action == "recall":
        return recall(session_memory, (parameters or {}).get("query", ""))
    if action == "forget":
        return forget(session_memory, (parameters or {}).get("query", ""))
    if action == "list":
        return list_text(session_memory)
    return profile_text(session_memory)
