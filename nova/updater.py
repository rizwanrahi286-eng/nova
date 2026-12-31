"""Nova auto-update — GitHub releases, user data hamesha mehfooz.

Flow (Muhammad order 2026-12-22): update check sirf Nova ke fresh
open par hota hai. Chalti hui (running) session mein kabhi popup
nahi aata — peeche naya version aa bhi jaye to wo agle fresh open
par, kaam shuru hone se pehle, screen par dikhta hai. Wahan do
button hain: Update (download + apply, settings/data mehfooz,
phir restart prompt) ya Skip (ye version yaad kar liya jata hai
aur dobara nahi dikhta; is se naya version aaye to tab dikhega).

Safety design:
- User data install folder se bahar rehta hai (%APPDATA%\\Nova /
  ~/.local/share/nova — nova.paths), update use chhoota hi nahi.
- Agar user ne data install folder ke andar rakha ho (config.json,
  .env, keystore/, memory/, data/, account.json ...) to wo paths
  PRESERVE list mein hain — update unhein kabhi overwrite/delete
  nahi karta.
- ZIP extract zip-slip safe hai (../ wale entries reject).
- Apply se pehle purani files ka backup banta hai; koi error aaye
  to rollback — aadha update kabhi nahi rehta.
- Sirf official repo rizwanrahi286-eng/nova ke releases; sirf
  .zip asset; download size limit; network fail ho to khamoshi
  (Nova normal chalta rehta hai, update check kabhi crash nahi).

Stdlib only. Network functions injectable hain taake tests bina
internet ke chalein.
"""
from __future__ import annotations

import json
import re
import shutil
import tempfile
import threading
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path

from nova import __version__ as CURRENT_VERSION

REPO = "rizwanrahi286-eng/nova"
API_LATEST = f"https://api.github.com/repos/{REPO}/releases/latest"
MAX_ZIP_BYTES = 200 * 1024 * 1024  # 200 MB se bara asset kabhi nahi

# Install folder ke andar ye paths user ke hain — update inhein
# kabhi overwrite ya delete nahi karega.
PRESERVE_NAMES = {
    ".env", "config.json", "account.json", "settings.json",
    "keystore", "memory", "data", "logs", "voices", ".git",
}
SKIP_NAMES = {"__pycache__"}


def parse_version(text: str) -> tuple[int, ...]:
    """'v0.15.0' / '0.15' -> (0, 15, 0). Ghalat text -> (0,)."""
    nums = re.findall(r"\d+", str(text or ""))
    if not nums:
        return (0,)
    out = tuple(int(n) for n in nums[:4])
    return out + (0,) * (3 - len(out)) if len(out) < 3 else out


def is_newer(candidate: str, current: str = CURRENT_VERSION) -> bool:
    return parse_version(candidate) > parse_version(current)


@dataclass
class UpdateInfo:
    version: str          # "0.15.0" (v ke baghair)
    tag: str              # "v0.15.0"
    notes: str
    zip_url: str
    zip_name: str
    page_url: str


def is_skipped(version: str, skipped_version: str = "") -> bool:
    """Skip kiya hua version (ya us se purana) dobara nahi dikhta.
    Skip se naya version aaye to wo dikhega."""
    if not str(skipped_version or "").strip():
        return False
    return parse_version(version) <= parse_version(skipped_version)


def should_prompt(info: UpdateInfo | None, skipped_version: str = "",
                  session_started: bool = False) -> bool:
    """Prompt sirf fresh open par, session (kaam) shuru hone se pehle,
    aur sirf us version ke liye jo skip nahi hua."""
    if info is None or session_started:
        return False
    return not is_skipped(info.version, skipped_version)


class FreshOpenUpdateGate:
    """Ek process = ek fresh open = zyada se zyada ek update prompt.

    - begin_check() sirf pehli dafa True deta hai: chalti session
      mein dobara check/poll kabhi nahi hota.
    - Check ka result offer() se rakha jata hai, lekin prompt sirf
      take_prompt() par milta hai — jo GUI dashboard/session shuru
      hone se theek pehle bulati hai.
    - take_prompt() session ko started mark kar deta hai: us ke baad
      aane wala late result offer() par hi ruk jata hai, running
      session kabhi interrupt nahi hoti. Wo update agle fresh open
      par dobara check hokar dikhega.
    - skip() version yaad kar leta hai (GUI use config mein save
      karti hai: updates.skipped_version); wahi version dobara
      nahi dikhta, us se naya dikhega.
    """

    def __init__(self, skipped_version: str = ""):
        self._lock = threading.Lock()
        self._skipped_version = str(skipped_version or "")
        self._check_started = False
        self._session_started = False
        self._pending: UpdateInfo | None = None

    @property
    def skipped_version(self) -> str:
        with self._lock:
            return self._skipped_version

    @property
    def session_started(self) -> bool:
        with self._lock:
            return self._session_started

    def begin_check(self) -> bool:
        """Fresh open ka ek hi check. Dusri dafa False."""
        with self._lock:
            if self._check_started:
                return False
            self._check_started = True
            return True

    def offer(self, info: UpdateInfo | None) -> bool:
        """Check result rakho — sirf tab jab session shuru na hua ho
        aur version skip na ho. Late result yahin ruk jata hai."""
        with self._lock:
            if not should_prompt(info, self._skipped_version,
                                 self._session_started):
                return False
            self._pending = info
            return True

    def take_prompt(self) -> UpdateInfo | None:
        """Session shuru hone se pehle ka ek prompt. Is call ke baad
        session started hai — phir koi prompt nahi, chahe check ka
        result baad mein aaye."""
        with self._lock:
            self._session_started = True
            info, self._pending = self._pending, None
            if info is None or is_skipped(info.version,
                                          self._skipped_version):
                return None
            return info

    def mark_session_started(self) -> None:
        with self._lock:
            self._session_started = True
            self._pending = None

    def skip(self, info: UpdateInfo) -> str:
        """Is version ko yaad kar lo; return wahi version hai jo
        GUI config (updates.skipped_version) mein save karegi."""
        with self._lock:
            self._skipped_version = info.version
            if self._pending is info:
                self._pending = None
            return self._skipped_version


def _fetch_json(url: str, timeout: float = 10.0) -> dict:
    req = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": f"Nova/{CURRENT_VERSION} auto-update",
    })
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def check_for_update(current: str = CURRENT_VERSION,
                     fetch=_fetch_json) -> UpdateInfo | None:
    """Naya release ho to UpdateInfo, warna None. Kabhi raise nahi."""
    try:
        data = fetch(API_LATEST)
    except Exception:
        return None
    try:
        if data.get("draft") or data.get("prerelease"):
            return None
        tag = str(data.get("tag_name") or "")
        if not tag or not is_newer(tag, current):
            return None
        asset = None
        for a in data.get("assets") or []:
            name = str(a.get("name") or "")
            if name.lower().endswith(".zip"):
                asset = a
                break
        if not asset or not asset.get("browser_download_url"):
            return None
        return UpdateInfo(
            version=tag.lstrip("vV"), tag=tag,
            notes=str(data.get("body") or "")[:2000],
            zip_url=str(asset["browser_download_url"]),
            zip_name=str(asset.get("name") or "nova-update.zip"),
            page_url=str(data.get("html_url") or ""),
        )
    except Exception:
        return None


def download(url: str, dest: Path, opener=None,
             max_bytes: int = MAX_ZIP_BYTES) -> Path:
    req = urllib.request.Request(url, headers={
        "User-Agent": f"Nova/{CURRENT_VERSION} auto-update"})
    open_fn = opener or (lambda r: urllib.request.urlopen(r, timeout=60))
    total = 0
    dest.parent.mkdir(parents=True, exist_ok=True)
    with open_fn(req) as resp, open(dest, "wb") as fh:
        while True:
            chunk = resp.read(1024 * 256)
            if not chunk:
                break
            total += len(chunk)
            if total > max_bytes:
                fh.close()
                dest.unlink(missing_ok=True)
                raise ValueError("update file bohat bari hai — roka gaya")
            fh.write(chunk)
    return dest


def _safe_members(zf: zipfile.ZipFile) -> list[zipfile.ZipInfo]:
    members = []
    for info in zf.infolist():
        name = info.filename.replace("\\", "/")
        parts = [p for p in name.split("/") if p not in ("", ".")]
        if not parts or ".." in parts or name.startswith("/"):
            raise ValueError(f"unsafe path in update zip: {info.filename}")
        members.append(info)
    return members


def _strip_wrapper(names: list[str]) -> str:
    """ZIP mein ek hi top folder ho (nova-v0.15.0/...) to use hatao."""
    tops = {n.replace("\\", "/").split("/")[0] for n in names if n.strip("/")}
    if len(tops) == 1:
        top = tops.pop()
        if any("/" in n.strip("/") for n in names):
            return top + "/"
    return ""


def apply_update(zip_path: str | Path, install_dir: str | Path) -> dict:
    """ZIP ko install_dir par lagao. User data preserve, error par
    rollback. Return: {applied: [...], preserved: [...]}"""
    install = Path(install_dir)
    install.mkdir(parents=True, exist_ok=True)
    applied: list[str] = []
    preserved: list[str] = []
    with tempfile.TemporaryDirectory(prefix="nova-update-") as td:
        stage = Path(td) / "stage"
        backup = Path(td) / "backup"
        stage.mkdir(); backup.mkdir()
        with zipfile.ZipFile(zip_path) as zf:
            members = _safe_members(zf)
            wrapper = _strip_wrapper([m.filename for m in members])
            for info in members:
                rel = info.filename.replace("\\", "/")
                if wrapper and rel.startswith(wrapper):
                    rel = rel[len(wrapper):]
                if not rel or rel.endswith("/"):
                    continue
                parts = rel.split("/")
                if parts[0] in PRESERVE_NAMES or any(
                        p in SKIP_NAMES for p in parts):
                    preserved.append(rel)
                    continue
                target = stage.joinpath(*parts)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(zf.read(info))
        # Stage -> install, purani file backup mein. Error = rollback.
        touched: list[tuple[Path, Path | None]] = []
        try:
            for src in sorted(p for p in stage.rglob("*") if p.is_file()):
                rel = src.relative_to(stage)
                dst = install / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                old = None
                if dst.exists():
                    old = backup / rel
                    old.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(dst, old)
                touched.append((dst, old))
                shutil.copy2(src, dst)
                applied.append(str(rel))
        except Exception:
            for dst, old in reversed(touched):
                try:
                    if old is not None and old.exists():
                        shutil.copy2(old, dst)
                    elif old is None and dst.exists():
                        dst.unlink()
                except Exception:
                    pass
            raise
    return {"applied": applied, "preserved": preserved}


def download_and_apply(info: UpdateInfo, install_dir: str | Path,
                       opener=None) -> dict:
    with tempfile.TemporaryDirectory(prefix="nova-dl-") as td:
        zip_path = download(info.zip_url, Path(td) / info.zip_name,
                            opener=opener)
        result = apply_update(zip_path, install_dir)
    result["version"] = info.version
    return result


def install_dir() -> Path:
    """Jahan Nova ka code hai (run.py wala folder)."""
    return Path(__file__).resolve().parent.parent


def notify_text(info: UpdateInfo) -> str:
    return (f"Nova ka naya version {info.version} aa gaya hai "
            f"(abhi {CURRENT_VERSION} chal raha hai). "
            f"Update karne se tumhari settings, memory aur API key "
            f"bilkul mehfooz rahen gi — sirf Nova ka code naya hoga.")
