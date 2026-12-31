"""Nova Agent Inbox — Alma-inspired ideas, Nova's own code (v0.21.0, 2026-12-26).

Muhammad's order: Alma ke features Nova mein add karo. Alma ka code
copy nahi — us ke achay ideas Nova ke apne code mein:

  * Needs Input / Working / Done inbox — jo kaam user ke jawab par
    ruka ho woh sab se upar, gum nahi hota.
  * Tap-to-answer choices — sawal ke saath options (Approve/Reject
    ya custom), jawab number ya lafz se: "inbox 1 jawab 1".
  * Next-message queue — kaam chalte hue agla instruction queue
    mein, kaam done ho to queue ka pehla instruction samne.
  * Prompt Apps — roz ke kaam ek naam se save, "prompt app chalao
    daily report" par saved command wapas (sensitive kaam phir bhi
    Safety Guard approval mangega, ye plugin kuch send nahi karta).
  * Export — inbox + prompt apps ek JSON file mein backup.

Honest limits: phone approval / remote screen is version mein nahi
(laptop Nova se phone notification ka channel abhi nahi bana) —
inbox abhi Nova ke andar hai. Jawab record hota hai, plugin khud
koi send/delete/pay execute nahi karta.

Commands (English + Roman Urdu):
  "agent inbox" / "inbox dikhao"
  "inbox kaam add karo: poster banana"
  "inbox 1 sawal: poster bhej dun? options: Bhejo | Ruko"
  "inbox 1 jawab 1" / "inbox 1 jawab Bhejo"
  "inbox 1 queue: phir caption likho"
  "inbox 1 done" / "inbox 1 working" / "inbox 1 fail: wajah"
  "prompt app save karo daily report: nova report"
  "prompt apps dikhao" / "prompt app chalao daily report"
  "inbox export" / "inbox history" / "inbox done saaf karo"
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

from . import computer_control as _cc

PLUGIN = {
    "name": "agent_inbox",
    "description": (
        "Nova Agent Inbox (Alma-inspired, own code): every agent "
        "task in one inbox sorted Needs Input first, then Working, "
        "then Done; questions carry tap-to-answer choices answered "
        "by number or word; next instructions queue while a task "
        "works and surface when it finishes; Prompt Apps save a "
        "daily command under one name and return it on run (any "
        "sensitive step still pauses for Safety Guard approval — "
        "this plugin sends nothing itself); inbox exports to a "
        "JSON backup. Actions: list | add | ask | answer | queue | "
        "working | done | fail | prompt_save | prompt_list | "
        "prompt_run | export | history | clear_done."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": "list | add | ask | answer | queue | "
                               "working | done | fail | prompt_save | "
                               "prompt_list | prompt_run | export | "
                               "history | clear_done",
                "enum": ["list", "add", "ask", "answer", "queue",
                         "working", "done", "fail", "prompt_save",
                         "prompt_list", "prompt_run", "export",
                         "history", "clear_done"],
            },
            "text": {"type": "STRING",
                     "description": "Task title, question, answer, "
                                    "or prompt-app name/command"},
        },
        "required": ["action"],
    },
    "tier": "core",
    "brief": "Agent Inbox: Needs Input sab se upar, tap-jawab "
             "choices, next-message queue, Prompt Apps.",
}

_STATUSES = ("needs_input", "working", "done", "failed")
_ICON = {"needs_input": "🟠", "working": "🔵", "done": "🟢",
         "failed": "🔴"}
_LABEL = {"needs_input": "Needs Input", "working": "Working",
          "done": "Done", "failed": "Failed"}


def _file(session_memory) -> Path:
    return _cc._paths(session_memory).memory_dir / "agent_inbox.json"


def _load(session_memory) -> dict:
    try:
        data = json.loads(_file(session_memory)
                          .read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data.setdefault("tasks", [])
            data.setdefault("prompts", [])
            data.setdefault("history", [])
            return data
    except Exception:
        pass
    return {"tasks": [], "prompts": [], "history": []}


def _save(session_memory, data: dict) -> None:
    path = _file(session_memory)
    path.parent.mkdir(parents=True, exist_ok=True)
    data["tasks"] = data["tasks"][-50:]
    data["history"] = data["history"][-50:]
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False),
                    encoding="utf-8")


def _now(now=None) -> str:
    return (now or datetime.now()).strftime("%Y-%m-%d %H:%M")


def _log(data, event, now=None):
    data["history"].append({"at": _now(now), "event": event})


def _find(data, task_id):
    return next((t for t in data["tasks"] if t["id"] == task_id),
                None)


def _task_id(text: str):
    m = re.search(r"\b(?:inbox|task|kaam)\s*#?(\d+)\b", text or "",
                  re.IGNORECASE)
    if m:
        return int(m.group(1))
    m = re.match(r"\s*#?(\d+)\b", text or "")
    return int(m.group(1)) if m else None


def _after_colon(text: str) -> str:
    return text.split(":", 1)[1].strip() if ":" in (text or "") \
        else (text or "").strip()


# -- core operations ----------------------------------------------------------

def add_task(session_memory, title: str, now=None) -> str:
    title = (title or "").strip()
    if not title:
        return ("📥 Kaam ka naam bataein. Try karein: \"inbox kaam "
                "add karo: poster banana\".")
    data = _load(session_memory)
    task = {"id": (data["tasks"][-1]["id"] + 1) if data["tasks"]
            else 1,
            "title": title[:160], "status": "working",
            "question": "", "choices": [], "answer": "",
            "queue": [], "note": "", "created": _now(now),
            "updated": _now(now)}
    data["tasks"].append(task)
    _log(data, f"#{task['id']} add: {task['title']}", now)
    _save(session_memory, data)
    return (f"📥 Inbox #{task['id']} add ho gaya (Working): "
            f"{task['title']}")


def ask(session_memory, text: str, now=None) -> str:
    tid = _task_id(text)
    data = _load(session_memory)
    task = _find(data, tid) if tid else None
    if task is None:
        return "📥 Konsa kaam? Pehle \"agent inbox\" se number dekhein."
    body = _after_colon(text)
    choices = []
    m = re.search(r"options?\s*[:\-]\s*(.+)$", body, re.IGNORECASE)
    if m:
        choices = [c.strip() for c in
                   re.split(r"[|/,]", m.group(1)) if c.strip()][:4]
        body = body[:m.start()].strip(" -")
    if not body:
        return "📥 Sawal likhein: \"inbox 1 sawal: poster bhej dun?\""
    task.update(status="needs_input", question=body[:240],
                choices=choices or ["Approve", "Reject"],
                answer="", updated=_now(now))
    _log(data, f"#{tid} needs input: {body[:80]}", now)
    _save(session_memory, data)
    opts = "  ".join(f"[{i + 1}] {c}"
                     for i, c in enumerate(task["choices"]))
    return (f"🟠 Needs Input #{tid}: {task['title']}\n"
            f"Sawal: {task['question']}\n{opts}\n"
            f"Jawab dein: \"inbox {tid} jawab 1\"")


def answer(session_memory, text: str, now=None) -> str:
    tid = _task_id(text)
    data = _load(session_memory)
    task = _find(data, tid) if tid else None
    if task is None:
        return "📥 Konsa kaam? Pehle \"agent inbox\" se number dekhein."
    if task["status"] != "needs_input":
        return (f"📥 #{tid} jawab ka wait nahi kar raha "
                f"({_LABEL[task['status']]} hai).")
    m = re.search(r"jawab\s+(.+)$", text or "", re.IGNORECASE)
    raw = (m.group(1).strip() if m else _after_colon(text))
    chosen = None
    if raw.isdigit() and 1 <= int(raw) <= len(task["choices"]):
        chosen = task["choices"][int(raw) - 1]
    else:
        chosen = next((c for c in task["choices"]
                       if c.lower() == raw.lower()), None) or raw
    if not chosen:
        return "📥 Jawab khali hai — number ya lafz dein."
    task.update(answer=chosen, status="working", updated=_now(now))
    _log(data, f"#{tid} jawab: {chosen}", now)
    _save(session_memory, data)
    return (f"✅ #{tid} jawab record: {chosen} — kaam phir "
            f"Working mein hai. (Plugin khud kuch send nahi "
            f"karta; sensitive step Safety Guard se guzrega.)")


def queue_next(session_memory, text: str, now=None) -> str:
    tid = _task_id(text)
    data = _load(session_memory)
    task = _find(data, tid) if tid else None
    if task is None:
        return "📥 Konsa kaam? Pehle \"agent inbox\" se number dekhein."
    item = _after_colon(text)
    if not item:
        return "📥 Queue mein kya dalna hai, woh likhein."
    task["queue"].append(item[:200])
    task["updated"] = _now(now)
    _log(data, f"#{tid} queue +1", now)
    _save(session_memory, data)
    return (f"⏭️ #{tid} queue mein add ho gaya "
            f"({len(task['queue'])} waiting): {item[:120]}")


def set_status(session_memory, text: str, status: str,
               now=None) -> str:
    tid = _task_id(text)
    data = _load(session_memory)
    task = _find(data, tid) if tid else None
    if task is None:
        return "📥 Konsa kaam? Pehle \"agent inbox\" se number dekhein."
    task["status"] = status
    task["updated"] = _now(now)
    if status == "failed":
        task["note"] = _after_colon(text)[:200]
    _log(data, f"#{tid} {_LABEL[status]}", now)
    nxt = ""
    if status == "done" and task["queue"]:
        nxt = (f"\n⏭️ Queue ka agla instruction: "
               f"{task['queue'].pop(0)}")
        task["status"] = "working"
    _save(session_memory, data)
    return (f"{_ICON[status]} #{tid} {_LABEL[status]}: "
            f"{task['title']}{nxt}")


def inbox_text(session_memory) -> str:
    data = _load(session_memory)
    if not data["tasks"]:
        return ("📥 Agent Inbox khali hai. Kaam add karein: "
                "\"inbox kaam add karo: poster banana\".")
    lines = ["📥 Nova Agent Inbox"]
    for status in _STATUSES:
        group = [t for t in data["tasks"]
                 if t["status"] == status]
        if not group:
            continue
        lines.append(f"\n{_ICON[status]} {_LABEL[status]} "
                     f"({len(group)})")
        for t in group:
            lines.append(f"  #{t['id']} {t['title']}")
            if status == "needs_input" and t["question"]:
                opts = "  ".join(
                    f"[{i + 1}] {c}"
                    for i, c in enumerate(t["choices"]))
                lines.append(f"     Sawal: {t['question']}")
                lines.append(f"     {opts}  → \"inbox {t['id']} "
                             f"jawab 1\"")
            if t["queue"]:
                lines.append(f"     ⏭️ Queue: {len(t['queue'])} "
                             f"waiting — pehla: {t['queue'][0]}")
            if t["answer"]:
                lines.append(f"     Jawab: {t['answer']}")
    return "\n".join(lines)


# -- Prompt Apps ---------------------------------------------------------------

def prompt_save(session_memory, text: str, now=None) -> str:
    body = re.sub(r"^prompt app\s+(save karo|save|banao)\s*",
                  "", (text or "").strip(), flags=re.IGNORECASE)
    if ":" not in body:
        return ("▶️ Prompt App is tarah save karein: \"prompt app "
                "save karo daily report: nova report\".")
    name, command = [p.strip() for p in body.split(":", 1)]
    if not name or not command:
        return "▶️ Naam aur command dono chahiyein."
    data = _load(session_memory)
    data["prompts"] = [p for p in data["prompts"]
                       if p["name"].lower() != name.lower()]
    data["prompts"].append({"name": name[:60],
                            "command": command[:300],
                            "saved": _now(now)})
    _log(data, f"prompt app save: {name}", now)
    _save(session_memory, data)
    return (f"▶️ Prompt App save ho gaya: {name} → \"{command}\". "
            f"Chalane ke liye: \"prompt app chalao {name}\".")


def prompt_list(session_memory) -> str:
    data = _load(session_memory)
    if not data["prompts"]:
        return ("▶️ Koi Prompt App nahi. Save karein: \"prompt app "
                "save karo daily report: nova report\".")
    lines = ["▶️ Prompt Apps"]
    lines += [f"  • {p['name']} → \"{p['command']}\""
              for p in data["prompts"]]
    return "\n".join(lines)


def prompt_run(session_memory, text: str) -> str:
    name = re.sub(r"^prompt app\s+(chalao|run)\s*", "",
                  (text or "").strip(), flags=re.IGNORECASE)
    data = _load(session_memory)
    hit = next((p for p in data["prompts"]
                if p["name"].lower() == name.lower()), None)
    if hit is None:
        return (f"▶️ \"{name}\" naam ka Prompt App nahi mila. "
                f"\"prompt apps dikhao\" se list dekhein.")
    return (f"▶️ Prompt App: {hit['name']}\nCommand: "
            f"\"{hit['command']}\" — Nova ko yehi command dein; "
            f"sensitive step hua to Safety Guard approval "
            f"mangega.")


def export_inbox(session_memory, now=None) -> str:
    data = _load(session_memory)
    path = _cc._paths(session_memory).memory_dir / \
        "agent_inbox_export.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(
        {"exported": _now(now), "tasks": data["tasks"],
         "prompts": data["prompts"]}, indent=2,
        ensure_ascii=False), encoding="utf-8")
    return (f"💾 Inbox export ho gaya: {path.name} "
            f"({len(data['tasks'])} kaam, "
            f"{len(data['prompts'])} Prompt Apps).")


def run(parameters: dict, player=None, session_memory=None) -> str:
    action = (parameters or {}).get("action", "list")
    text = (parameters or {}).get("text", "") or ""
    try:
        if action == "add":
            title = re.sub(
                r"^(agent\s+)?inbox\s+(kaam\s+)?(add karo|add|"
                r"banao)\s*:?\s*", "", text.strip(),
                flags=re.IGNORECASE)
            return add_task(session_memory, title)
        if action == "ask":
            return ask(session_memory, text)
        if action == "answer":
            return answer(session_memory, text)
        if action == "queue":
            return queue_next(session_memory, text)
        if action in ("working", "done", "fail"):
            return set_status(session_memory, text,
                              {"working": "working",
                               "done": "done",
                               "fail": "failed"}[action])
        if action == "prompt_save":
            return prompt_save(session_memory, text)
        if action == "prompt_list":
            return prompt_list(session_memory)
        if action == "prompt_run":
            return prompt_run(session_memory, text)
        if action == "export":
            return export_inbox(session_memory)
        if action == "history":
            data = _load(session_memory)
            if not data["history"]:
                return "📥 Inbox history khali hai."
            return "📥 Inbox history\n" + "\n".join(
                f"  {h['at']} — {h['event']}"
                for h in data["history"][-15:])
        if action == "clear_done":
            data = _load(session_memory)
            before = len(data["tasks"])
            data["tasks"] = [t for t in data["tasks"]
                             if t["status"] not in
                             ("done", "failed")]
            _save(session_memory, data)
            return (f"🧹 {before - len(data['tasks'])} done/failed "
                    f"kaam inbox se saaf ho gaye.")
        return inbox_text(session_memory)
    except Exception as exc:  # plugin contract: never raise
        return f"📥 Agent Inbox mein masla: {exc}"
