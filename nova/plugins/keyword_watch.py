"""Nova Keyword Watch — file/folder ke andar naya keyword aaye
to action (Day 15, 2026-12-26; folder mode Day 17, 2026-12-28).

Research basis (Dec 2026, verified live): content triggers
mainstream ho gaye — Glean task agents (17 Dec 2026) schedule YA
content change (Slack mention, naya Gmail, Calendar/GitHub
change) par chalte hain, approval rules ke saath. Nova ke Event
Triggers (Day 11) sirf file/folder metadata dekhte hain — file
change hui, lekin ANDAR kya naya aaya, ye nahi. Ye plugin wahi
gap bharta hai, lekin privacy-first tareeqe se:

  * Sirf wohi file parhi jati hai jo user ne khud keyword watch
    ke liye chuni ho (explicit opt-in). Secret-jaisi paths
    (.env/credentials/keys/password/token) hamesha refused.
  * Sirf keyword ki GINTI (count) save hoti hai — file ka
    content kabhi save/log nahi hota, matching line bhi nahi
    dikhai jati. Baseline count create-time par; fire sirf jab
    count BARHE (naya occurrence). Purana keyword fire nahi
    karta, aik naya occurrence aik dafa fire, dobara check par
    khamosh. Count ghat jaye to baseline chup-chaap neeche aa
    jata hai taake dobara aane par phir fire ho.
  * Case-insensitive matching. File size cap 2 MB — bari file
    plain refusal, guess nahi. Binary/unreadable file bhi plain
    refusal.
  * Actions wohi teen: reminder / Pulse check-in / Task Chain.
    Chain ka Send keyword fire par bhi Safety Guard approval
    mangega — event approval bypass nahi karta.
  * Check Nova chalte hue ('keyword watch check') ya agle
    check-in par — cloud claim nahi. Pause/resume (resume
    re-baseline, late fire nahi)/delete/list/history, audit
    timeline (keyword redacted agar secret-jaisa ho).

Commands (English + Roman Urdu):
  "keyword watch banao: jab file 'D:\\orders.txt' mein 'urgent'
   aaye to reminder naya urgent order aaya"
  "watch file 'D:\\log.txt' for keyword 'error' then pulse
   check-in"
  "keyword watch banao: jab folder 'D:\\orders' mein 'urgent'
   aaye to reminder naya urgent order aaya"  (folder mode:
   top-level text files, max 50, secret/binary/bari files skip)
  "keyword watch banao: jab folder 'D:\\orders' mein 'urgent'
   aaye sirf .txt .md files mein to reminder ..." (extension
   filter: sirf chuni file types scan, baaki ignore)
  "keyword watches dikhao" / "keyword watch check"
  "keyword watch 1 pause karo" / resume / delete
  "keyword watch history"
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

from . import computer_control as _cc
from . import event_triggers as _et
from . import safety_guard as _sg

PLUGIN = {
    "name": "keyword_watch",
    "description": (
        "Nova Keyword Watch: watch a user-chosen text file OR "
        "folder (top-level text files, max 50, optional "
        "extension filter e.g. sirf .txt .md files) for a "
        "NEW occurrence of a keyword (case-insensitive) and then "
        "surface a reminder, run a Pulse check-in, or run a Task "
        "Chain (its Send still pauses for Safety Guard approval). "
        "Baseline count at creation so old occurrences never "
        "fire; each new occurrence fires once; only the count is "
        "stored, file content is never saved or shown; secret-"
        "looking paths and files over 2 MB are refused plainly. "
        "Actions: create | list | check | pause | resume | "
        "delete | history."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": "create | list | check | pause | "
                               "resume | delete | history",
                "enum": ["create", "list", "check", "pause",
                         "resume", "delete", "history"],
            },
            "text": {"type": "STRING",
                     "description": "Watch description in plain "
                                    "words, or watch id"},
        },
        "required": ["action"],
    },
    "tier": "core",
    "brief": "Keyword Watch: file/folder mein naya keyword aaye "
             "to reminder/pulse/chain — sirf ginti save, content "
             "kabhi nahi.",
}

_MAX_BYTES = 2 * 1024 * 1024
_BLOCKED_EXTS = {".exe", ".dll", ".bin", ".env", ".key", ".pem",
                 ".p12", ".crt", ".der", ".com", ".msi", ".bat",
                 ".cmd", ".ps1", ".sh", ".jar", ".class", ".so",
                 ".dylib"}
_EXT_CUE = re.compile(
    r"(sirf|only|extensions?|ext\s*[:=]|extension\s+filter)"
    r"\b(.*)$", re.IGNORECASE | re.DOTALL)


def parse_extensions(text: str):
    """(extensions|None, error|None) from plain words:
    'sirf .txt .md files', 'only .txt, .md files',
    'extensions .txt .log', 'ext:txt,md'. No cue = no filter
    (purana behaviour). Blocked/binary/secret extensions plain
    refusal — filter kabhi secret file khulwane ka rasta nahi."""
    m = _EXT_CUE.search(text or "")
    if not m:
        return None, None
    tail = re.split(r"\bto\s+(?:reminder|pulse|chain)\b|"
                    r"\bthen\b", m.group(2),
                    flags=re.IGNORECASE)[0]
    found = []
    for tok in re.findall(r"\.?([A-Za-z0-9]{1,10})\b", tail):
        ext = "." + tok.lower()
        # Cue ke baad ke aam alfaaz (files/mein/in) extension nahi.
        if tok.lower() in ("files", "file", "mein", "in", "aur",
                           "and", "only", "sirf"):
            continue
        if "." + tok.lower() not in tail.lower() and \
                not re.search(r"ext\s*[:=]", text or "",
                              re.IGNORECASE):
            continue  # dot ke baghair sirf ext:txt,md form chalega
        if ext not in found:
            found.append(ext)
    if not found:
        if m.group(1).lower() in ("sirf", "only"):
            return None, None  # aam jumla, filter ka irada nahi
        return None, ("🔎 Extension filter samajh nahi aaya — "
                      "aise bataein: 'sirf .txt .md files mein'. "
                      "Watch nahi banaya, guess nahi kiya.")
    blocked = [e for e in found if e in _BLOCKED_EXTS]
    if blocked:
        return None, (f"🔎 {', '.join(blocked)} extension par "
                      "keyword watch nahi chalta — ye binary/"
                      "secret type hai. Text extensions chunein "
                      "jaise .txt .md .log .csv.")
    return found[:10], None
_QUOTED = re.compile(r"'([^']+)'|\"([^\"]+)\"")


# -- persisted watches -----------------------------------------------------------

def _file(session_memory) -> Path:
    return _cc._paths(session_memory).memory_dir / "keyword_watches.json"


def load_watches(session_memory=None) -> list[dict]:
    try:
        data = json.loads(_file(session_memory)
                          .read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(
                data.get("watches"), list):
            return data["watches"]
    except Exception:
        pass
    return []


def _save(session_memory, watches: list[dict]) -> None:
    path = _file(session_memory)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"watches": watches[-30:]},
                               indent=2), encoding="utf-8")


# -- counting (content read only for the count, never stored) -------------------

def count_keyword(path_str: str, keyword: str) -> int | None:
    """Occurrences of keyword in the file, or None when the file
    is missing / too large / unreadable as text."""
    p = Path(path_str).expanduser()
    try:
        if not p.is_file() or p.stat().st_size > _MAX_BYTES:
            return None
        raw = p.read_bytes()
    except OSError:
        return None
    if b"\x00" in raw[:8192]:
        return None  # binary file — plain refusal, no guessing
    text = raw.decode("utf-8", errors="ignore")
    return text.lower().count(keyword.lower())


_MAX_FOLDER_FILES = 50


def count_keyword_folder(path_str: str, keyword: str,
                         extensions=None):
    """(total, scanned, skipped) across the folder's top-level
    text files, or None when the folder is missing. Only counts
    are kept — content is never stored. Secret-looking names,
    files over 2 MB and binary files are skipped, never read
    into any record. Sub-folders are NOT scanned (honest
    limit, told to the user at creation)."""
    folder = Path(path_str).expanduser()
    if not folder.is_dir():
        return None
    total = scanned = skipped = 0
    try:
        entries = sorted(folder.iterdir(), key=lambda e: e.name)
    except OSError:
        return None
    exts = {e.lower() for e in extensions} if extensions else None
    for entry in entries:
        if not entry.is_file():
            continue
        if exts is not None and entry.suffix.lower() not in exts:
            skipped += 1  # filter se bahar — parhi hi nahi jati
            continue
        if scanned >= _MAX_FOLDER_FILES:
            skipped += 1
            continue
        if any(h in entry.name.lower() for h in _et._SECRET_HINTS):
            skipped += 1
            continue
        count = count_keyword(str(entry), keyword)
        if count is None:
            skipped += 1
            continue
        total += count
        scanned += 1
    return total, scanned, skipped


def _count_for(w: dict) -> int | None:
    if w.get("scope") == "folder":
        result = count_keyword_folder(w["path"], w["keyword"],
                                      w.get("extensions"))
        return None if result is None else result[0]
    return count_keyword(w["path"], w["keyword"])


def _label(w: dict) -> str:
    name = Path(w["path"]).name
    return f"folder '{name}'" if w.get("scope") == "folder" \
        else f"'{name}'"


def _extract(text: str) -> tuple[str | None, str | None]:
    """(path, keyword) from quoted parts: the quoted part with a
    slash is the path, the other quoted part is the keyword.
    Falls back to an unquoted path + 'keyword X' phrasing."""
    quoted = [(m.group(1) or m.group(2) or "").strip()
              for m in _QUOTED.finditer(text or "")]
    path = next((q for q in quoted if "\\" in q or "/" in q), None)
    keyword = next((q for q in quoted if q and q != path), None)
    if path is None:
        path = _et._extract_path(text)
    if keyword is None:
        m = re.search(r"keyword\s+([^\s,;]+)", (text or ""),
                      re.IGNORECASE)
        if m:
            keyword = m.group(1).strip("'\"")
    return path, keyword


# -- create / manage ---------------------------------------------------------------

def create_watch(session_memory, text: str,
                 now: datetime | None = None) -> str:
    now = now or datetime.now()
    path_str, keyword = _extract(text)
    if not path_str or not keyword:
        return ("🔎 Keyword watch ke liye file path aur keyword "
                "dono quotes mein bataein. Try karein: \"keyword "
                "watch banao: jab file 'D:\\orders.txt' mein "
                "'urgent' aaye to reminder naya urgent order "
                "aaya\".")
    if len(keyword) < 2:
        return ("🔎 Keyword bohat chhota hai — kam az kam 2 "
                "harf ka keyword bataein, warna har line par "
                "fire hoga.")
    extensions, ext_error = parse_extensions(text)
    if ext_error:
        return ext_error
    if any(h in path_str.lower() for h in _et._SECRET_HINTS):
        return ("🔎 Ye path secret jaisa lagta hai — Nova secret "
                "files kabhi nahi parhti. Koi aam text file "
                "chunein.")
    p = Path(path_str).expanduser()
    scope = "folder" if p.is_dir() else "file"
    scanned = skipped = None
    if scope == "folder":
        result = count_keyword_folder(path_str, keyword,
                                      extensions)
        if result is None:
            return (f"🔎 Folder '{p.name}' parha nahi ja saka — "
                    "path check karke dobara bataein.")
        baseline, scanned, skipped = result
        if scanned == 0:
            filt = (f" {'/'.join(extensions)} filter ke saath"
                    if extensions else "")
            return (f"🔎 Folder '{p.name}' mein{filt} koi text "
                    "file nahi mili jo parhi ja sake (secret/"
                    "binary/bari/filter se bahar files skip hoti "
                    "hain) — keyword watch nahi banaya.")
    elif not p.is_file():
        return (f"🔎 '{path_str}' mila nahi — path check karke "
                "dobara bataein. Nova guess nahi karti.")
    elif p.stat().st_size > _MAX_BYTES:
        return (f"🔎 '{p.name}' 2 MB se bari hai — keyword "
                "watch chhoti text files ke liye hai. Chhoti "
                "file chunein.")
    elif extensions and p.suffix.lower() not in extensions:
        return (f"🔎 '{p.name}' {'/'.join(extensions)} filter "
                "se match nahi karti — watch nahi banaya. "
                "Filter badlein ya wohi type ki file chunein.")
    else:
        baseline = count_keyword(path_str, keyword)
        if baseline is None:
            return (f"🔎 '{p.name}' text file ki tarah parhi "
                    "nahi ja saki (binary lagti hai) — keyword "
                    "watch sirf text files par chalta hai.")
    kind, payload = _et._kind_and_payload(text)
    if kind == "reminder":
        # Reminder text sirf 'reminder' ke baad wala hissa —
        # poori create command reminder mein nahi aati.
        m = re.search(r"reminder[:\s]+(.+)$", text,
                      re.IGNORECASE | re.DOTALL)
        if m:
            payload = m.group(1).strip()
    watches = load_watches(session_memory)
    name = {"pulse": "Pulse check-in", "chain": "Task Chain",
            "reminder": "Reminder"}[kind]
    record = {
        "id": (watches[-1]["id"] + 1) if watches else 1,
        "name": name, "kind": kind, "payload": (payload or "")[:300],
        "path": path_str, "keyword": keyword, "scope": scope,
        "extensions": extensions,
        "baseline_count": baseline, "enabled": True,
        "created": now.strftime("%Y-%m-%d %H:%M"),
        "last_fired": None, "fires": [],
    }
    watches.append(record)
    _save(session_memory, watches)
    _sg.audit(session_memory, "keyword_watch_created",
              f"watch #{record['id']} {kind} keyword "
              f"'{_sg.redact(keyword)}' in {p.name} "
              f"(baseline {baseline})")
    where = (f"folder '{p.name}' ki {scanned} text files"
             if scope == "folder" else f"'{p.name}'")
    return (f"🔎 Keyword watch #{record['id']} ban gaya — jab "
            f"{where} mein '{keyword}' naya aaye ga to "
            f"{name} chalega.\n"
            + (f"Extension filter: sirf "
               f"{'/'.join(extensions)} files scan hongi, "
               "baaki types ignore.\n" if extensions else "")
            + (f"Folder mode: sirf top-level text files (max "
               f"{_MAX_FOLDER_FILES}), sub-folders nahi; "
               f"{skipped} file(s) skip hui (secret/binary/"
               f"bari).\n" if scope == "folder" else "")
            + f"Abhi kul '{keyword}' {baseline} dafa hai — "
            "ye baseline hai, purane par fire nahi hoga, sirf "
            "naye occurrence par aik dafa. Sirf ginti save hoti "
            "hai, file ka content kabhi save ya dikhaya nahi "
            "jata. Check 'keyword watch check' se ya agle "
            "check-in par hota hai."
            + ("\nChain ka Send step keyword fire par bhi pehle "
               "approval mangega — event approval ko bypass "
               "nahi karta." if kind == "chain" else ""))


def _find(watches: list[dict], text: str) -> dict | None:
    m = re.search(r"(?:keyword\s+)?watch\s*#?(\d+)",
                  (text or "").lower())
    if m:
        wid = int(m.group(1))
        return next((w for w in watches if w["id"] == wid), None)
    return watches[-1] if watches else None


def list_text(session_memory=None) -> str:
    watches = load_watches(session_memory)
    if not watches:
        return ("🔎 Abhi koi keyword watch nahi. Try karein: "
                "\"keyword watch banao: jab file "
                "'D:\\orders.txt' mein 'urgent' aaye to reminder "
                "naya urgent order aaya\".")
    lines = [f"🔎 Nova Keyword Watches ({len(watches)}):"]
    for w in watches:
        state = "ON" if w["enabled"] else "PAUSED"
        lines.append(
            f"#{w['id']} [{state}] '{w['keyword']}' in "
            f"{_label(w)} → {w['name']} · "
            f"baseline: {w['baseline_count']} · "
            f"fires: {len(w['fires'])}"
            + (f" · sirf {'/'.join(w['extensions'])}"
               if w.get("extensions") else ""))
    return "\n".join(lines)


def _manage(session_memory, text: str, action: str) -> str:
    watches = load_watches(session_memory)
    w = _find(watches, text)
    if w is None:
        return list_text(session_memory)
    if action == "delete":
        watches = [x for x in watches if x["id"] != w["id"]]
        _save(session_memory, watches)
        _sg.audit(session_memory, "keyword_watch_deleted",
                  f"watch #{w['id']}")
        return (f"🔎 Keyword watch #{w['id']} "
                f"('{w['keyword']}') delete ho gaya.")
    w["enabled"] = action == "resume"
    if action == "resume":
        # Re-baseline so keywords added while paused don't fire late.
        count = _count_for(w)
        if count is not None:
            w["baseline_count"] = count
    _save(session_memory, watches)
    _sg.audit(session_memory, f"keyword_watch_{action}d",
              f"watch #{w['id']}")
    if action == "pause":
        return (f"⏸ Keyword watch #{w['id']} "
                f"('{w['keyword']}') pause — 'keyword watch "
                f"{w['id']} resume karo' se phir chalega.")
    return (f"▶ Keyword watch #{w['id']} ('{w['keyword']}') "
            "resume — baseline fresh save ho gayi, pause ke "
            "doran aaya keyword late fire nahi hoga.")


# -- firing ------------------------------------------------------------------------

def _execute(session_memory, w: dict) -> str:
    if w["kind"] == "pulse":
        from . import context_engine as _ce
        return _ce.checkin_text(session_memory)
    if w["kind"] == "chain":
        from . import task_chains as _tc
        return _tc.run_chain(session_memory, w["payload"],
                             force=True)
    return f"🔔 Reminder: {w['payload']}"


def check_watches(session_memory=None,
                  now: datetime | None = None) -> str:
    """Fire every enabled watch whose keyword count grew past its
    baseline. '' when nothing new. Baseline moves before
    executing, so one new occurrence fires exactly once; a
    shrunken count silently lowers the baseline."""
    now = now or datetime.now()
    watches = load_watches(session_memory)
    out = []
    dirty = False
    for w in watches:
        if not w["enabled"]:
            continue
        count = _count_for(w)
        if count is None:
            continue  # file/folder gone: stay quiet, keep baseline
        if count < w["baseline_count"]:
            w["baseline_count"] = count
            dirty = True
            continue
        if count == w["baseline_count"]:
            continue
        new_hits = count - w["baseline_count"]
        w["baseline_count"] = count
        result = _execute(session_memory, w)
        w["last_fired"] = now.strftime("%Y-%m-%d %H:%M")
        w["fires"] = (w["fires"] + [{
            "at": w["last_fired"], "new_hits": new_hits,
            "total": count,
            "result": result.splitlines()[0][:120] if result else "",
        }])[-10:]
        dirty = True
        _save(session_memory, watches)
        _sg.audit(session_memory, "keyword_watch_fired",
                  f"watch #{w['id']} {w['kind']} keyword "
                  f"'{_sg.redact(w['keyword'])}' +{new_hits} "
                  f"in {_label(w)}")
        out.append(
            f"🔎 Keyword watch #{w['id']} fire hua — "
            f"'{w['keyword']}' ke {new_hits} naye occurrence "
            f"{_label(w)} mein (total {count}):\n"
            + result)
    if dirty:
        _save(session_memory, watches)
    return "\n\n".join(out)


def check_text(session_memory=None) -> str:
    result = check_watches(session_memory)
    if result:
        return result
    return ("🔎 Koi naya keyword nahi mila abhi — sab watches "
            "khamosh hain.\n" + list_text(session_memory))


def history_text(session_memory=None) -> str:
    watches = load_watches(session_memory)
    rows = []
    for w in watches:
        for fire in w["fires"]:
            rows.append((fire["at"], w, fire))
    if not rows:
        return ("🔎 Keyword watch history khaali hai — abhi koi "
                "fire nahi hua.")
    lines = ["🔎 Keyword watch history (aakhri 5 fires):"]
    for at, w, fire in sorted(rows, reverse=True)[:5]:
        lines.append(f"#{w['id']} '{w['keyword']}' in "
                     f"{_label(w)} — {at}: "
                     f"+{fire['new_hits']} naye "
                     f"(total {fire['total']})")
    return "\n".join(lines)


def run(parameters: dict, player=None, session_memory=None) -> str:
    params = parameters or {}
    action = str(params.get("action") or "list").strip().lower()
    text = str(params.get("text") or "")
    if action == "create":
        return create_watch(session_memory, text)
    if action == "list":
        return list_text(session_memory)
    if action in ("pause", "resume", "delete"):
        return _manage(session_memory, text, action)
    if action == "check":
        result = check_text(session_memory)
    elif action == "history":
        return history_text(session_memory)
    else:
        return ("Keyword watch action bataein: create, list, "
                "check, pause, resume, delete ya history.")
    agent = (session_memory or {}).get("agent")
    hook = getattr(agent, "on_demo_desktop", None)
    if hook is not None:
        try:
            hook(_cc.load_state(session_memory))
        except Exception:
            pass
    return result
