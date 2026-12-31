"""Auto-update tests — bina internet, fake GitHub + asal ZIP apply.

Fresh-open rule (2026-12-22): check/prompt sirf Nova khulne par,
kaam shuru hone se pehle; running session kabhi interrupt nahi;
Skip version yaad rehta hai, us se naya version phir dikhta hai."""
import io
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from nova import updater


def _release(tag="v99.0.0", zip_name="nova-v99.0.0.zip"):
    return {
        "tag_name": tag, "draft": False, "prerelease": False,
        "body": "Nayi cheezein", "html_url": "https://example.invalid/r",
        "assets": [{"name": zip_name,
                    "browser_download_url": "https://example.invalid/u.zip"}],
    }


def _make_zip(path, files, wrapper="nova-v99.0.0/"):
    with zipfile.ZipFile(path, "w") as zf:
        for name, content in files.items():
            zf.writestr(wrapper + name, content)
    return path


def test_version_compare():
    assert updater.is_newer("v0.15.0", "0.14.0")
    assert not updater.is_newer("v0.14.0", "0.14.0")
    assert not updater.is_newer("v0.13.9", "0.14.0")
    assert updater.parse_version("v1.2") == (1, 2, 0)


def test_check_finds_new_release():
    info = updater.check_for_update(
        current="0.14.0", fetch=lambda url: _release())
    assert info and info.version == "99.0.0"
    assert info.zip_url.endswith("u.zip")


def test_check_none_when_current_or_offline_or_prerelease():
    assert updater.check_for_update(
        current="99.0.0", fetch=lambda url: _release()) is None
    def boom(url):
        raise OSError("offline")
    assert updater.check_for_update(fetch=boom) is None
    pre = _release(); pre["prerelease"] = True
    assert updater.check_for_update(
        current="0.1.0", fetch=lambda url: pre) is None
    nozip = _release(); nozip["assets"] = []
    assert updater.check_for_update(
        current="0.1.0", fetch=lambda url: nozip) is None


def test_apply_preserves_user_data(tmp_path):
    install = tmp_path / "Nova"
    (install / "nova").mkdir(parents=True)
    (install / "nova" / "__init__.py").write_text('__version__="0.14.0"')
    (install / "config.json").write_text('{"meri": "setting"}')
    (install / ".env").write_text("SECRET=meri")
    (install / "memory").mkdir()
    (install / "memory" / "long_term.json").write_text('{"fact": 1}')
    (install / "keystore").mkdir()
    (install / "keystore" / "key.bin").write_text("encrypted")

    zp = _make_zip(tmp_path / "u.zip", {
        "nova/__init__.py": '__version__="99.0.0"',
        "nova/updater.py": "# naya code",
        "config.json": '{"meri": "BADAL GAYI"}',
        ".env": "SECRET=chori",
        "memory/long_term.json": "{}",
        "keystore/key.bin": "badla",
    })
    result = updater.apply_update(zp, install)
    assert '__version__="99.0.0"' in (install / "nova/__init__.py").read_text()
    assert (install / "nova/updater.py").exists()
    # User data bilkul waisa ka waisa:
    assert (install / "config.json").read_text() == '{"meri": "setting"}'
    assert (install / ".env").read_text() == "SECRET=meri"
    assert (install / "memory/long_term.json").read_text() == '{"fact": 1}'
    assert (install / "keystore/key.bin").read_text() == "encrypted"
    assert "config.json" in result["preserved"]


def test_apply_rejects_zip_slip(tmp_path):
    zp = tmp_path / "evil.zip"
    with zipfile.ZipFile(zp, "w") as zf:
        zf.writestr("../bahar.txt", "x")
    try:
        updater.apply_update(zp, tmp_path / "Nova")
        raise AssertionError("zip-slip rukna chahiye tha")
    except ValueError:
        pass
    assert not (tmp_path / "bahar.txt").exists()


def test_download_and_apply_with_fake_opener(tmp_path):
    install = tmp_path / "Nova"; install.mkdir()
    (install / "run.py").write_text("purana")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("nova-x/run.py", "naya")
    payload = buf.getvalue()

    class Resp(io.BytesIO):
        def __enter__(self): return self
        def __exit__(self, *a): self.close()
    info = updater.UpdateInfo("99.0.0", "v99.0.0", "", "https://x/u.zip",
                              "u.zip", "")
    result = updater.download_and_apply(
        info, install, opener=lambda req: Resp(payload))
    assert (install / "run.py").read_text() == "naya"
    assert result["version"] == "99.0.0"


def test_download_size_limit(tmp_path):
    class Resp(io.BytesIO):
        def __enter__(self): return self
        def __exit__(self, *a): self.close()
    try:
        updater.download("https://x/u.zip", tmp_path / "u.zip",
                         opener=lambda req: Resp(b"x" * 5000),
                         max_bytes=1000)
        raise AssertionError("size limit rukna chahiye tha")
    except ValueError:
        pass
    assert not (tmp_path / "u.zip").exists()


def _info(version="99.0.0"):
    return updater.UpdateInfo(version, f"v{version}", "notes",
                              "https://x/u.zip", "u.zip", "")


def test_gate_check_only_once_per_fresh_open():
    gate = updater.FreshOpenUpdateGate()
    assert gate.begin_check() is True
    # Chalti session mein dobara check/poll kabhi nahi:
    assert gate.begin_check() is False
    assert gate.begin_check() is False


def test_gate_prompt_before_session_exactly_once():
    gate = updater.FreshOpenUpdateGate()
    gate.begin_check()
    assert gate.offer(_info()) is True
    prompt = gate.take_prompt()          # dashboard se pehle
    assert prompt and prompt.version == "99.0.0"
    assert gate.session_started is True
    assert gate.take_prompt() is None    # dusra prompt kabhi nahi


def test_gate_late_result_never_interrupts_running_session():
    gate = updater.FreshOpenUpdateGate()
    gate.begin_check()
    # User kaam shuru kar chuka (dashboard khul gaya), check ka
    # result abhi tak nahi aaya tha:
    assert gate.take_prompt() is None
    # Peeche naya version aa gaya / result late aaya — running
    # session mein popup nahi, ye agle fresh open par dikhega:
    assert gate.offer(_info()) is False
    assert gate.take_prompt() is None


def test_skip_remembers_version_newer_still_shows():
    gate = updater.FreshOpenUpdateGate()
    gate.begin_check()
    info = _info("99.0.0")
    assert gate.offer(info) is True
    assert gate.skip(gate.take_prompt()) == "99.0.0"
    # Agla fresh open, config se skipped_version wapas aaya:
    gate2 = updater.FreshOpenUpdateGate(skipped_version="99.0.0")
    gate2.begin_check()
    assert gate2.offer(_info("99.0.0")) is False   # wahi version: chup
    assert gate2.take_prompt() is None
    # Us se naya version aaye to prompt phir aayega:
    gate3 = updater.FreshOpenUpdateGate(skipped_version="99.0.0")
    gate3.begin_check()
    assert gate3.offer(_info("99.0.1")) is True
    assert gate3.take_prompt().version == "99.0.1"
    assert updater.is_skipped("99.0.0", "99.0.0")
    assert updater.is_skipped("98.0.0", "99.0.0")
    assert not updater.is_skipped("100.0.0", "99.0.0")
    assert not updater.is_skipped("99.0.0", "")


def test_should_prompt_rules():
    info = _info()
    assert updater.should_prompt(info)
    assert not updater.should_prompt(None)
    assert not updater.should_prompt(info, session_started=True)
    assert not updater.should_prompt(info, skipped_version="99.0.0")
    assert updater.should_prompt(_info("100.0.0"),
                                 skipped_version="99.0.0")


def test_skipped_version_persists_in_config(tmp_path):
    from nova.config import Config, DEFAULTS
    assert DEFAULTS["updates"]["auto_check"] is True
    assert DEFAULTS["updates"]["skipped_version"] == ""
    path = tmp_path / "config.json"
    cfg = Config(path)
    cfg.load()
    cfg.set("updates", "skipped_version", value="99.0.0")
    # Nova band karke dobara khola — skip yaad hai:
    cfg2 = Config(path)
    cfg2.load()
    assert cfg2.get("updates", "skipped_version") == "99.0.0"
    gate = updater.FreshOpenUpdateGate(
        skipped_version=cfg2.get("updates", "skipped_version"))
    gate.begin_check()
    assert gate.offer(_info("99.0.0")) is False
