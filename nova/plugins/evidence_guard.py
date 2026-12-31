"""Evidence Guard — action evidence, assessor check, exact-call
approval (Day 19, 2026-12-29; Muhammad order: jo sahi lage sab karo).

Research basis (verified live 2026-12-29): NVIDIA NOCA
(github.com/NVIDIA/NOCA, Apache-2.0, v0.0.2) is an experimental
research toolkit where a planner proposes steps, executors act in a
sandbox against an isolated VM, and an assessor evaluates the
result against written requirements; every action is recorded,
approvals are exact-call, and credentials never enter the sandbox.
Ideas only — this is Nova's own clean implementation, no upstream
code, and Nova stays a desktop assistant (not a VM research rig).

Nova's version, practically working today:
  * Evidence log: every recorded action is appended to
    memory/evidence_log.jsonl (local only) with timestamp, action,
    target, outcome and the proof text. Secrets are redacted before
    anything is written — a password/API key in the text never
    reaches the file.
  * Assessor check: "kaam hua ya nahi" is answered from evidence,
    not from hope. A completion claim needs a matching evidence
    entry with outcome=done and non-empty proof; without it Nova
    says saaf: saboot nahi hai.
  * Exact-call approval: an approval token is bound to the hash of
    one exact action+target, single-use, 5-minute expiry. Approving
    "message bhejo Ahmed ko" can never be replayed for a different
    message or a different person.
  * Credential isolation note: status reports the rule plainly —
    keys/passwords stay in Nova's keystore/settings, never in the
    evidence log, never in chat, never handed to a tool.

Honest layer: this guards Nova's own command path and records what
Nova itself did. It does not watch other apps, and it is not a
sandbox/VM — real-desktop control still arrives behind the Safety
Guard gate, never before it.
"""

from __future__ import annotations

import hashlib
import json
import re
import secrets
import time
from datetime import datetime
from pathlib import Path

PLUGIN = {
    "name": "evidence_guard",
    "description": (
        "Nova Evidence Guard: every action recorded with proof in a "
        "local evidence log (secrets redacted), completion claims "
        "checked by an assessor against that evidence, and "
        "approvals bound to one exact action+target (single-use, "
        "5-minute expiry). Actions: status | log | record | "
        "assess | approve_exact | verify_exact."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": "status | log | record | assess | "
                               "approve_exact | verify_exact",
                "enum": ["status", "log", "record", "assess",
                         "approve_exact", "verify_exact"],
            },
            "text": {"type": "STRING",
                     "description": "Action / claim text"},
            "target": {"type": "STRING",
                       "description": "Exact target of the action"},
            "proof": {"type": "STRING",
                      "description": "Proof the action happened"},
            "outcome": {"type": "STRING",
                        "description": "done | failed | pending"},
            "token": {"type": "STRING",
                      "description": "Exact-call approval token"},
        },
        "required": ["action"],
    },
    "tier": "core",
    "brief": "Evidence log + assessor: kaam ka saboot, jhooti "
             "'ho gaya' report nahi.",
}

APPROVAL_TTL_SECONDS = 300

_SECRET_RE = re.compile(
    r"(?i)(api[_-]?key|password|passwd|secret|token|otp|pin)\s*[:=]\s*\S+"
    r"|sk-[A-Za-z0-9_-]{8,}"
    r"|AIza[A-Za-z0-9_-]{10,}"
    r"|\b\d{4,6}\b(?=\s*(?:otp|code|pin))")


def redact(text: str) -> str:
    """Secrets kabhi file/chat mein nahi — pehle redact, phir likho."""
    return _SECRET_RE.sub("[REDACTED]", text or "")


def _paths(session_memory):
    paths = (session_memory or {}).get("paths")
    if paths is None:
        from ..paths import NovaPaths
        paths = NovaPaths()
    return paths


def _log_file(session_memory) -> Path:
    return _paths(session_memory).memory_dir / "evidence_log.jsonl"


def _approval_file(session_memory) -> Path:
    return _paths(session_memory).memory_dir / "exact_approvals.json"


def record(session_memory, action: str, target: str = "",
           outcome: str = "done", proof: str = "") -> dict:
    entry = {
        "ts": datetime.now().isoformat(timespec="seconds"),
        "action": redact((action or "").strip())[:300],
        "target": redact((target or "").strip())[:200],
        "outcome": outcome if outcome in ("done", "failed",
                                          "pending") else "pending",
        "proof": redact((proof or "").strip())[:500],
    }
    path = _log_file(session_memory)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return entry


def entries(session_memory, limit: int = 50) -> list:
    path = _log_file(session_memory)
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


def assess(session_memory, claim: str) -> tuple[bool, str]:
    """Assessor: completion claim sirf evidence se pass hoga."""
    words = {w for w in re.findall(r"[a-z0-9]+", (claim or "").lower())
             if len(w) > 2}
    if not words:
        return False, "Claim khaali hai — saboot check nahi ho sakta."
    for entry in reversed(entries(session_memory, limit=200)):
        hay = (entry.get("action", "") + " " +
               entry.get("target", "")).lower()
        if words & set(re.findall(r"[a-z0-9]+", hay)):
            if entry.get("outcome") == "done" and entry.get("proof"):
                return True, (
                    f"Saboot mila: {entry['ts']} par "
                    f"'{entry['action']}' done, proof: "
                    f"{entry['proof']}")
            return False, (
                f"Entry mili lekin saboot adhoora hai "
                f"(outcome={entry.get('outcome')}, proof="
                f"{'hai' if entry.get('proof') else 'nahi'}). "
                f"Kaam hua kehna abhi sach nahi hoga.")
    return False, ("Evidence log mein is kaam ki koi entry nahi — "
                   "saboot nahi hai, 'ho gaya' nahi kahunga.")


def _call_hash(action: str, target: str) -> str:
    raw = f"{(action or '').strip().lower()}|{(target or '').strip().lower()}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _load_approvals(session_memory) -> dict:
    path = _approval_file(session_memory)
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}


def _save_approvals(session_memory, data: dict) -> None:
    path = _approval_file(session_memory)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False),
                    encoding="utf-8")


def approve_exact(session_memory, action: str, target: str,
                  now: float | None = None) -> str:
    token = secrets.token_urlsafe(16)
    data = _load_approvals(session_memory)
    data[token] = {
        "hash": _call_hash(action, target),
        "action": redact(action)[:200],
        "target": redact(target)[:200],
        "expires": (now if now is not None else time.time())
                   + APPROVAL_TTL_SECONDS,
        "used": False,
    }
    _save_approvals(session_memory, data)
    return token


def verify_exact(session_memory, token: str, action: str,
                 target: str, now: float | None = None) -> tuple[bool, str]:
    data = _load_approvals(session_memory)
    rec = data.get(token or "")
    if not rec:
        return False, "Approval token mila hi nahi — action ruk gaya."
    if rec.get("used"):
        return False, "Ye approval pehle use ho chuki hai — dobara nahi chalegi."
    if (now if now is not None else time.time()) > rec.get("expires", 0):
        return False, "Approval expire ho gayi (5 minute) — dobara approval chahiye."
    if rec.get("hash") != _call_hash(action, target):
        return False, ("Ye approval is exact action/target ke liye "
                       "nahi thi — action ruk gaya.")
    rec["used"] = True
    data[token] = rec
    _save_approvals(session_memory, data)
    return True, "Exact-call approval verify ho gayi, ek dafa ke liye."


def status(session_memory) -> str:
    rows = entries(session_memory, limit=200)
    done = sum(1 for r in rows if r.get("outcome") == "done")
    return (
        "Evidence Guard on hai.\n"
        f"Evidence log: {len(rows)} entries ({done} done), "
        "local file memory/evidence_log.jsonl.\n"
        "Assessor: 'kaam hua' sirf tab kahunga jab evidence entry "
        "mein outcome=done aur proof ho.\n"
        "Exact-call approval: har approval ek exact action+target "
        "se bandhi, single-use, 5 minute expiry.\n"
        "Credential isolation: passwords/API keys keystore/settings "
        "mein rehte hain — evidence log, chat ya kisi tool ko kabhi "
        "nahi diye jate, log mein secret dikhe to redact ho jata hai.")


def run(parameters: dict, player=None, session_memory=None) -> str:
    action = (parameters or {}).get("action", "status")
    text = (parameters or {}).get("text", "")
    target = (parameters or {}).get("target", "")
    try:
        if action == "status":
            return status(session_memory)
        if action == "log":
            rows = entries(session_memory, limit=10)
            if not rows:
                return "Evidence log abhi khaali hai."
            return "\n".join(
                f"{r['ts']} [{r['outcome']}] {r['action']}"
                + (f" -> {r['target']}" if r.get("target") else "")
                + (f" | proof: {r['proof']}" if r.get("proof") else "")
                for r in rows)
        if action == "record":
            entry = record(session_memory, text, target,
                           (parameters or {}).get("outcome", "done"),
                           (parameters or {}).get("proof", ""))
            return (f"Evidence record ho gaya: [{entry['outcome']}] "
                    f"{entry['action']}")
        if action == "assess":
            _ok, msg = assess(session_memory, text)
            return msg
        if action == "approve_exact":
            token = approve_exact(session_memory, text, target)
            return (f"Exact-call approval ban gayi (5 minute, "
                    f"single-use). Token: {token}")
        if action == "verify_exact":
            _ok, msg = verify_exact(
                session_memory, (parameters or {}).get("token", ""),
                text, target)
            return msg
    except Exception as exc:  # plugin contract: never raise
        return f"Evidence Guard mein masla aaya: {exc}"
    return status(session_memory)
