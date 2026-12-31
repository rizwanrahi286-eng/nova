"""Trace View — step-by-step jawab ke qadam, model fallback,
"assistant ne asal mein kya kiya" check (Day 22, 2026-12-30).

Muhammad order 2026-12-30 21:53 PKT: Kalmex reel (Reznikov
Engineering, facebook.com/reel/1871759110681015) ke visual style
aur features Nova mein add karo. Reel ka khayal: jawab banane ke
qadam screen par dikhte hain, ek qadam red (pehla model fail),
dusra model khud sambhalta hai, jawab galat lage to peeche ja kar
galti dekho, hosted version mein check karo assistant ne asal
mein kya kiya (calendar dekha ya nahi). Code copy nahi — khayal
aur visual andaaz (dark, glowing nodes, connecting lines, red
fail) apne clean code mein.

Nova ka version:
  * Har model jawab ki trace: sawal -> context/personality ->
    model call (konsa model, kitna waqt) -> tool/plugin qadam ->
    jawab tayyar. Har qadam ki halat done | failed | running.
  * Model fallback: pehla model jawab na de to dusra model khud
    sambhalta hai (agent._generate_with_fallback) aur trace mein
    red qadam + "fallback" qadam saaf dikhta hai — chhupa nahi.
  * Check view: "trace dikhao" / "asal mein kya kiya" par pichli
    trace khulti hai — GUI mein glowing nodes board, chat mein
    text board.
  * Evidence Guard ke saath joda hua: trace mukammal honay par
    evidence log mein entry (outcome + proof summary, secrets
    redacted) — dohraya system nahi, wohi saboot wala record.

Honest layer: trace sirf Nova ke apne qadam dikhati hai jo asal
mein hue. Jo cheez Nova ne nahi dekhi (calendar waghera) woh
qadam trace mein nahi aayega — yehi is feature ka maqsad hai.
"""

from __future__ import annotations

import json
import time
import uuid
from datetime import datetime
from pathlib import Path

PLUGIN = {
    "name": "trace_view",
    "description": (
        "Nova Trace View: step-by-step trace of how the last "
        "answer was built — which model ran, what was checked "
        "(context/tool/plugin), timing, done/failed/running "
        "states, red step + visible model fallback when the "
        "first model fails. Linked to Evidence Guard. "
        "Actions: status | last | list."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": "status | last | list",
                "enum": ["status", "last", "list"],
            },
        },
        "required": ["action"],
    },
    "tier": "core",
}

_MAX_TRACES = 100


def _paths(session_memory):
    paths = (session_memory or {}).get("paths")
    if paths is None:
        from ..paths import NovaPaths
        paths = NovaPaths()
    return paths


def _trace_file(session_memory) -> Path:
    return _paths(session_memory).memory_dir / "traces.jsonl"


class Trace:
    """One answer's step-by-step record. Steps are added as they
    really happen; finish() persists + writes Evidence Guard."""

    def __init__(self, session_memory, question: str):
        from .evidence_guard import redact
        self.session_memory = session_memory
        self.id = uuid.uuid4().hex[:8]
        self.question = redact((question or "").strip())[:200]
        self.started = datetime.now().isoformat(timespec="seconds")
        self._t0 = time.monotonic()
        self.steps: list[dict] = []
        self.outcome = "running"

    def step(self, kind: str, label: str, detail: str = "",
             status: str = "done", model: str = "") -> dict:
        from .evidence_guard import redact
        entry = {
            "kind": kind,
            "label": redact(label)[:160],
            "detail": redact(detail)[:240],
            "status": status if status in ("done", "failed",
                                            "running") else "done",
            "model": model,
            "at_ms": int((time.monotonic() - self._t0) * 1000),
        }
        self.steps.append(entry)
        return entry

    def finish(self, outcome: str = "done",
               answer_preview: str = "") -> dict:
        from .evidence_guard import redact, record
        self.outcome = outcome
        row = {
            "id": self.id,
            "question": self.question,
            "started": self.started,
            "duration_ms": int((time.monotonic() - self._t0) * 1000),
            "outcome": outcome,
            "steps": self.steps,
            "answer_preview": redact(answer_preview or "")[:200],
            "fallback_used": any(s["kind"] == "fallback"
                                 for s in self.steps),
        }
        path = _trace_file(self.session_memory)
        path.parent.mkdir(parents=True, exist_ok=True)
        rows = traces(self.session_memory, limit=_MAX_TRACES - 1)
        rows.append(row)
        path.write_text(
            "\n".join(json.dumps(r, ensure_ascii=False)
                      for r in rows) + "\n", encoding="utf-8")
        # Evidence Guard: wohi saboot record, dohraya system nahi.
        failed = [s for s in self.steps if s["status"] == "failed"]
        proof = (f"trace {self.id}: {len(self.steps)} qadam, "
                 f"{row['duration_ms']}ms"
                 + (", fallback model ne sambhala"
                    if row["fallback_used"] else "")
                 + (f", {len(failed)} qadam fail" if failed else ""))
        try:
            record(self.session_memory,
                   action=f"jawab trace: {self.question[:80]}",
                   target=f"trace:{self.id}",
                   outcome="done" if outcome == "done" else "failed",
                   proof=proof)
        except Exception:
            pass
        return row


def traces(session_memory, limit: int = 20) -> list:
    path = _trace_file(session_memory)
    if not path.exists():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return rows[-limit:]


def last_trace(session_memory) -> dict | None:
    rows = traces(session_memory, limit=1)
    return rows[0] if rows else None


_NODE = {"done": "●", "failed": "🔴", "running": "◐"}


def render_text(row: dict) -> str:
    """Chat wala text board — glowing nodes ka text roop."""
    lines = [f"🔍 Trace {row['id']} — \"{row['question']}\"",
             f"Waqt: {row['started']} · kul "
             f"{row['duration_ms']}ms · halat: {row['outcome']}"
             + (" · fallback hua" if row.get("fallback_used")
                else "")]
    for i, s in enumerate(row["steps"]):
        node = _NODE.get(s["status"], "●")
        branch = "└─" if i == len(row["steps"]) - 1 else "├─"
        model = f" [{s['model']}]" if s.get("model") else ""
        lines.append(f"{branch} {node} {s['label']}{model} "
                     f"({s['at_ms']}ms)")
        if s.get("detail"):
            lines.append(f"│     {s['detail']}")
    if row.get("answer_preview"):
        lines.append(f"Jawab: {row['answer_preview']}")
    return "\n".join(lines)


def status(session_memory) -> str:
    rows = traces(session_memory, limit=_MAX_TRACES)
    if not rows:
        return ("Trace View on hai, lekin abhi koi trace record "
                "nahi — pehla model jawab bante hi qadam record "
                "hongay. Phir 'trace dikhao' bolna.")
    fb = sum(1 for r in rows if r.get("fallback_used"))
    return (f"Trace View: {len(rows)} jawabon ki trace record hai, "
            f"{fb} mein fallback model ne sambhala. "
            f"'trace dikhao' = pichla jawab kaise bana, "
            f"'trace list' = pichli traces.")


def run(parameters: dict, player=None, session_memory=None) -> str:
    action = (parameters or {}).get("action", "status")
    if action == "last":
        row = last_trace(session_memory)
        if row is None:
            return status(session_memory)
        return render_text(row)
    if action == "list":
        rows = traces(session_memory, limit=10)
        if not rows:
            return status(session_memory)
        out = ["Pichli traces (nayi sab se neeche):"]
        for r in rows:
            mark = " 🔴→fallback" if r.get("fallback_used") else ""
            out.append(f"• {r['started']} [{r['id']}] "
                       f"{r['outcome']} {r['duration_ms']}ms{mark} "
                       f"— {r['question'][:60]}")
        return "\n".join(out)
    return status(session_memory)
