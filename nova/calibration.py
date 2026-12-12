"""Nova — first-run calibration logic (own clean-room code).

Scan Downloads/Desktop, best-effort installed-apps list, an organize
PREVIEW that only moves files after explicit approval (with an undo
manifest), name + voice-character choices, and prefs persisted as JSON
in the app data dir. No Qt here — the GUI lives in
nova.gui.calibration_window and imports this module.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .paths import NovaPaths

# ── categories ──────────────────────────────────────────────────────────
CATEGORIES: dict[str, tuple[str, ...]] = {
    "Images": (".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".svg", ".ico"),
    "Videos": (".mp4", ".mkv", ".mov", ".avi", ".webm", ".wmv"),
    "Audio": (".mp3", ".wav", ".ogg", ".flac", ".m4a", ".aac"),
    "Documents": (".pdf", ".doc", ".docx", ".txt", ".md", ".rtf", ".odt",
                  ".xls", ".xlsx", ".ppt", ".pptx", ".csv"),
    "Archives": (".zip", ".rar", ".7z", ".tar", ".gz", ".bz2", ".xz"),
    "Installers": (".exe", ".msi", ".dmg", ".pkg", ".deb", ".rpm",
                   ".appimage", ".apk"),
    "Code": (".py", ".js", ".ts", ".html", ".css", ".json", ".java",
             ".cpp", ".c", ".h", ".rs", ".go", ".sh", ".bat"),
}
_EXT_TO_CAT = {ext: cat for cat, exts in CATEGORIES.items() for ext in exts}
ORGANIZE_FOLDERS = {cat: cat for cat in CATEGORIES}
ORGANIZE_FOLDERS["Other"] = "Other"


def category_of(path: str | Path) -> str:
    return _EXT_TO_CAT.get(Path(path).suffix.lower(), "Other")


def default_scan_dirs(home: Path | None = None) -> dict[str, Path]:
    home = Path(home) if home else Path.home()
    return {"Downloads": home / "Downloads", "Desktop": home / "Desktop"}


@dataclass
class FolderReport:
    name: str
    path: str
    exists: bool = False
    total_files: int = 0
    total_folders: int = 0
    total_bytes: int = 0
    categories: dict[str, int] = field(default_factory=dict)
    loose_files: int = 0          # files sitting directly in the folder
    mess_score: int = 0           # 0 tidy .. 100 very messy

    def to_dict(self) -> dict:
        return asdict(self)


def _mess_score(loose: int, categories: dict[str, int]) -> int:
    """Loose-file count dominates; category sprawl adds a little."""
    if loose == 0:
        return 0
    sprawl = max(0, len([c for c, n in categories.items() if n]) - 1)
    return min(100, round(loose * 1.6 + sprawl * 4))


def scan_folder(path: str | Path, name: str | None = None) -> FolderReport:
    p = Path(path)
    rep = FolderReport(name=name or p.name, path=str(p), exists=p.is_dir())
    if not rep.exists:
        return rep
    for entry in sorted(p.iterdir(), key=lambda e: e.name.lower()):
        try:
            if entry.is_dir():
                rep.total_folders += 1
                continue
            if not entry.is_file() or entry.name.startswith("."):
                continue
        except OSError:
            continue
        rep.total_files += 1
        rep.loose_files += 1
        try:
            rep.total_bytes += entry.stat().st_size
        except OSError:
            pass
        cat = category_of(entry)
        rep.categories[cat] = rep.categories.get(cat, 0) + 1
    rep.mess_score = _mess_score(rep.loose_files, rep.categories)
    return rep


def scan_pc(dirs: dict[str, Path] | None = None) -> dict:
    """Scan Downloads + Desktop (or given dirs). Read-only."""
    dirs = dirs or default_scan_dirs()
    reports = [scan_folder(p, name) for name, p in dirs.items()]
    return {
        "folders": [r.to_dict() for r in reports],
        "total_files": sum(r.total_files for r in reports),
        "total_bytes": sum(r.total_bytes for r in reports),
        "mess_score": max((r.mess_score for r in reports), default=0),
        "apps": installed_apps(),
        "scanned_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }


def installed_apps(limit: int = 60) -> list[str]:
    """Best-effort, read-only, cross-platform. Never raises."""
    names: set[str] = set()
    try:
        if sys.platform.startswith("win"):
            roots = [os.environ.get("ProgramFiles", r"C:\Program Files"),
                     os.environ.get("ProgramFiles(x86)",
                                    r"C:\Program Files (x86)"),
                     os.path.expandvars(r"%LOCALAPPDATA%\Programs")]
            for root in roots:
                d = Path(root)
                if d.is_dir():
                    names.update(e.name for e in d.iterdir() if e.is_dir())
        elif sys.platform == "darwin":
            for root in (Path("/Applications"), Path.home() / "Applications"):
                if root.is_dir():
                    names.update(e.stem for e in root.iterdir()
                                 if e.suffix == ".app")
        else:
            for root in (Path("/usr/share/applications"),
                         Path.home() / ".local/share/applications"):
                if root.is_dir():
                    names.update(e.stem.replace("-", " ").title()
                                 for e in root.glob("*.desktop"))
    except OSError:
        pass
    return sorted(names, key=str.lower)[:limit]


# ── organize: preview -> approve -> apply -> undo ───────────────────────
@dataclass
class Move:
    source: str
    destination: str
    category: str

    def to_dict(self) -> dict:
        return asdict(self)


def organize_preview(folder: str | Path) -> list[Move]:
    """Plan only — touches nothing. Loose files -> category subfolders.
    Name collisions get ' (2)', ' (3)'… in the planned destination."""
    p = Path(folder)
    moves: list[Move] = []
    if not p.is_dir():
        return moves
    taken: set[str] = set()
    for entry in sorted(p.iterdir(), key=lambda e: e.name.lower()):
        if not entry.is_file() or entry.name.startswith("."):
            continue
        cat = category_of(entry)
        dest_dir = p / ORGANIZE_FOLDERS[cat]
        dest = dest_dir / entry.name
        n = 2
        while str(dest).lower() in taken or dest.exists():
            dest = dest_dir / f"{entry.stem} ({n}){entry.suffix}"
            n += 1
        taken.add(str(dest).lower())
        moves.append(Move(str(entry), str(dest), cat))
    return moves


def preview_summary(moves: list[Move]) -> dict[str, int]:
    out: dict[str, int] = {}
    for m in moves:
        out[m.category] = out.get(m.category, 0) + 1
    return out


def apply_organize(moves: list[Move], *, approved: bool,
                   manifest_path: str | Path | None = None) -> dict:
    """Move files ONLY when approved=True. Writes an undo manifest
    (JSON list of {from,to}) and returns it. Refuses without approval."""
    if not approved:
        raise PermissionError(
            "Organize needs the user's explicit approval first — "
            "preview shown, nothing moved.")
    done, errors = [], []
    for m in moves:
        src, dst = Path(m.source), Path(m.destination)
        try:
            if not src.is_file():
                errors.append({"source": m.source, "error": "missing"})
                continue
            dst.parent.mkdir(parents=True, exist_ok=True)
            if dst.exists():  # never overwrite
                errors.append({"source": m.source, "error": "destination exists"})
                continue
            shutil.move(str(src), str(dst))
            done.append({"from": str(src), "to": str(dst),
                         "category": m.category})
        except OSError as exc:
            errors.append({"source": m.source, "error": str(exc)})
    manifest = {"applied_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                "moves": done, "errors": errors}
    if manifest_path is not None:
        mp = Path(manifest_path)
        mp.parent.mkdir(parents=True, exist_ok=True)
        mp.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        manifest["manifest_path"] = str(mp)
    return manifest


def undo_organize(manifest: dict | str | Path) -> dict:
    """Reverse an applied organize from its manifest (dict or JSON path).
    Never overwrites; reports per-file errors."""
    if isinstance(manifest, (str, Path)):
        manifest = json.loads(Path(manifest).read_text(encoding="utf-8"))
    restored, errors = [], []
    for item in reversed(manifest.get("moves", [])):
        src, dst = Path(item["to"]), Path(item["from"])
        try:
            if not src.is_file():
                errors.append({"source": str(src), "error": "missing"})
                continue
            if dst.exists():
                errors.append({"source": str(src),
                               "error": "original place occupied"})
                continue
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(dst))
            restored.append(str(dst))
        except OSError as exc:
            errors.append({"source": str(src), "error": str(exc)})
    return {"restored": restored, "errors": errors}


# ── name + voice character choices (Nova's own) ─────────────────────────
NAME_CHOICES = [
    {"id": "nova", "name": "Nova", "tagline": "Bright, warm, always awake",
     "tagline_ur": "Roshan, garam-josh, hamesha jaagti hui"},
    {"id": "aria", "name": "Aria", "tagline": "Calm and musical",
     "tagline_ur": "Sukoon bhari, surili si"},
    {"id": "atlas", "name": "Atlas", "tagline": "Strong, steady, dependable",
     "tagline_ur": "Mazboot, pur-sukoon, bharosay wala"},
    {"id": "echo", "name": "Echo", "tagline": "Quick, playful, curious",
     "tagline_ur": "Tez, shararti, har baat jaanne wali"},
]

# Piper = offline Roman Urdu/Urdu; Gemini Live = live conversation voice.
VOICE_CHARACTERS = [
    {"id": "nova-female", "name": "Nova — Warm Female", "gender": "female",
     "piper_voice": "ur_PK-aegis_female-medium", "gemini_live_voice": "Aoede",
     "description": "Warm, emotional, natural — the default Nova voice.",
     "description_ur": "Garam, jazbaati, bilkul natural — Nova ki asal awaaz."},
    {"id": "nova-male", "name": "Nova — Calm Male", "gender": "male",
     "piper_voice": "ur_PK-fasih-medium", "gemini_live_voice": "Charon",
     "description": "Calm, clear, steady male voice.",
     "description_ur": "Pur-sukoon, saaf aur thehri hui mardana awaaz."},
    {"id": "nova-bright", "name": "Nova — Bright & Playful", "gender": "male",
     "piper_voice": "ur_PK-fasih-medium", "gemini_live_voice": "Puck",
     "description": "Bright, energetic, a little playful.",
     "description_ur": "Roshan, pur-josh, thodi si shararti."},
    {"id": "nova-soft", "name": "Nova — Soft Female", "gender": "female",
     "piper_voice": "ur_PK-aegis_female-medium", "gemini_live_voice": "Kore",
     "description": "Soft, gentle, close — like a late-night friend.",
     "description_ur": "Naram, halki si — raat ke dost jaisi."},
]

# Spoken-style lines per step: Roman Urdu first (emotional), English twin.
SPOKEN_LINES = {
    "welcome": {
        "ur": "Assalam-o-Alaikum! Main jaag gayi hoon… aur sach kahoon, "
              "aap ke computer ko dekhne ka intezaar kar rahi thi.",
        "en": "Hello! I'm awake… and honestly, I've been waiting to "
              "meet your computer."},
    "scan": {
        "ur": "Bas aik minute dein — main aap ke Downloads aur Desktop "
              "ko pyaar se dekh rahi hoon, kuch bhi chhoo nahi rahi.",
        "en": "Give me a minute — I'm gently looking through your "
              "Downloads and Desktop, touching nothing."},
    "report": {
        "ur": "Dekha maine sab kuch. Thodi si bikhri hui hai duniya yahan — "
              "agar aap kahen to main sab samet doon, warna rehne dein.",
        "en": "I've seen it all. Things are a little scattered here — "
              "say the word and I'll tidy it, or we leave it as is."},
    "name": {
        "ur": "Ab sab se pyaara sawaal… aap mujhe kis naam se bulayenge?",
        "en": "Now the sweetest question… what name will you call me by?"},
    "voice": {
        "ur": "Aur meri awaaz? Jo dil ko lage, wahi chun lein — "
              "main usi awaaz mein aap se baat karungi.",
        "en": "And my voice? Pick the one that feels right — "
              "that's how I'll talk with you."},
    "reveal": {
        "ur": "Bas, ho gaya! Ab main aap ki hoon — jab dil kare, "
              "bas mera naam lein, main haazir hoon.",
        "en": "That's it — I'm yours now. Whenever you need me, "
              "just say my name and I'll be there."},
}


def spoken_line(step: str, lang: str = "ur") -> str:
    entry = SPOKEN_LINES.get(step, {})
    return entry.get(lang) or entry.get("en", "")


# ── prefs + first-run flag ──────────────────────────────────────────────
def prefs_path(base: str | Path | None = None) -> Path:
    return NovaPaths(base).base / "calibration.json"


def default_prefs() -> dict:
    return {"assistant_name": "Nova", "name_id": "nova",
            "voice_character_id": "nova-female",
            "piper_voice": "ur_PK-aegis_female-medium",
            "gemini_live_voice": "Aoede", "voice_gender": "female",
            "organize_approved": False, "calibration_done": False,
            "scan_summary": None}


def load_prefs(base: str | Path | None = None) -> dict:
    prefs = default_prefs()
    p = prefs_path(base)
    if p.is_file():
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                prefs.update(data)
        except (OSError, ValueError):
            pass
    return prefs


def save_prefs(prefs: dict, base: str | Path | None = None) -> Path:
    merged = default_prefs()
    merged.update(prefs or {})
    # Resolve voice ids from the chosen character so they never drift.
    for v in VOICE_CHARACTERS:
        if v["id"] == merged.get("voice_character_id"):
            merged["piper_voice"] = v["piper_voice"]
            merged["gemini_live_voice"] = v["gemini_live_voice"]
            merged["voice_gender"] = v["gender"]
    for n in NAME_CHOICES:
        if n["id"] == merged.get("name_id"):
            merged["assistant_name"] = n["name"]
    p = prefs_path(base)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(merged, indent=2, ensure_ascii=False),
                 encoding="utf-8")
    return p


def calibration_pending(base: str | Path | None = None) -> bool:
    """First-run helper: True until calibration finishes once.
    Read-only; safe to call from the normal GUI/auth flow."""
    return not bool(load_prefs(base).get("calibration_done"))


def mark_calibration_done(base: str | Path | None = None) -> Path:
    prefs = load_prefs(base)
    prefs["calibration_done"] = True
    return save_prefs(prefs, base)


def demo_scan() -> dict:
    """Fake-but-realistic scan for demo/screenshot mode (no disk reads)."""
    return {
        "folders": [
            {"name": "Downloads", "path": "~/Downloads", "exists": True,
             "total_files": 47, "total_folders": 6,
             "total_bytes": 1_284_000_000, "loose_files": 47,
             "mess_score": 82,
             "categories": {"Images": 14, "Videos": 5, "Documents": 11,
                            "Archives": 6, "Installers": 4, "Audio": 3,
                            "Other": 4}},
            {"name": "Desktop", "path": "~/Desktop", "exists": True,
             "total_files": 18, "total_folders": 3,
             "total_bytes": 96_000_000, "loose_files": 18,
             "mess_score": 45,
             "categories": {"Images": 6, "Documents": 5, "Code": 4,
                            "Other": 3}},
        ],
        "total_files": 65, "total_bytes": 1_380_000_000, "mess_score": 82,
        "apps": ["Chrome", "VS Code", "Blender", "CapCut", "WhatsApp",
                 "Spotify", "Telegram", "OBS Studio"],
        "scanned_at": "demo",
    }


def demo_preview() -> list[Move]:
    rows = [("photo-final (3).png", "Images"), ("client-logo.png", "Images"),
            ("promo-reel.mp4", "Videos"), ("invoice-march.pdf", "Documents"),
            ("notes.txt", "Documents"), ("backup.zip", "Archives"),
            ("setup-installer.exe", "Installers"), ("voice-note.mp3", "Audio")]
    return [Move(f"~/Downloads/{n}", f"~/Downloads/{c}/{n}", c)
            for n, c in rows]
