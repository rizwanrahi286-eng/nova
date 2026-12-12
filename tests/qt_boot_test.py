"""Qt offscreen boot smoke test for Nova clean P1 (front reset).

Boots the AUTH window first (the dashboard must not exist before
auth), walks sign-up -> log-in (wrong password first, then right) ->
API key -> dashboard, grabs screenshots into
~/workspace/nova-v2/verify-stonic-front/, and checks the Stonic
front renders: header, YOUR WORLD dotted globe + 3 picks, rail
MEMORY/SKILLS/CHARACTER/SETTING, smoky figure panel with status
pill + slim Terminate/PTT row below it, Visual Hub with 4
suggestions (no REPORT button in the hub header — v5, REPORT lives
in NOTES), voice panel with SYSTEM READY + Roman Urdu
intro + "Type to Nova Voice..." input.

Run:  QT_QPA_PLATFORM=offscreen <venv>/bin/python tests/qt_boot_test.py
"""
import os
import re
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, "/home/hatch/workspace/nova-v2/nova-clean")
sys.path.insert(0, "/home/hatch/workspace/nova-v2/nova-clean/tests")

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication

from nova.agent import Agent
from nova.gui.auth_window import AuthWindow
from nova.gui.overlays import (MemoryOverlay, ReportOverlay, SettingsOverlay,
                               SkillsOverlay)
from nova.gui.window import MainWindow
from nova.paths import NovaPaths
from smtp_test_server import TestSMTPServer

tmp = tempfile.mkdtemp(prefix="nova-qt-boot-")
print("data dir:", tmp)
# Screenshots for the Stonic-front verification (viewed by the agent).
SHOT_DIR = Path("/home/hatch/workspace/nova-v2/verify-stonic-front")
SHOT_DIR.mkdir(parents=True, exist_ok=True)
app = QApplication(sys.argv)
agent = Agent(paths=NovaPaths(Path(tmp)))

# 0. Auth gate: the dashboard refuses to construct before log-in.
try:
    MainWindow(agent=agent)
    raise AssertionError("dashboard constructed without auth")
except RuntimeError as exc:
    print("auth gate OK:", exc)

auth = AuthWindow(agent)
auth.show()
app.processEvents()
time.sleep(0.5)
app.processEvents()
assert auth.isVisible(), "auth window not visible"
assert auth._step == "signup", f"first step should be signup, got {auth._step}"
assert not auth.account.exists(), "no account should exist yet"
# No log-in form exists on the first screen at all.
assert not hasattr(auth, "_login_email"), "login form on first run!"
assert hasattr(auth, "_country"), "Country field missing from sign-up"
assert auth._country.placeholderText() == "Pakistan", \
    f"country placeholder wrong: {auth._country.placeholderText()}"
# Field order on the card: First, Last, Country, About, Email, Password.
labels = [w.text() for w in auth._card.findChildren(type(auth._status))
          if w.text() in ("First name", "Last name", "Country", "About",
                          "Email", "Password")]
assert labels == ["First name", "Last name", "Country", "About", "Email",
                  "Password"], f"sign-up field order wrong: {labels}"
auth.grab().save(str(SHOT_DIR / "auth-v5-signup.png"))

# 1. Sign-up validation: short password is rejected, step stays signup.
auth._first.setText("Test")
auth._last.setText("User")
auth._country.setText("Pakistan")
auth._about.setText("tester")
auth._email.setText("test@example.com")
auth._password.setText("short")
auth._submit_signup()
app.processEvents()
assert auth._step == "signup", "short password should not pass signup"
assert "8 characters" in auth._status.text(), "no short-password error"
print("signup validation OK:", auth._status.text())

# 1b. Missing country is rejected too.
auth._country.setText("")
auth._password.setText("password123")
auth._submit_signup()
app.processEvents()
assert auth._step == "signup", "missing country should not pass signup"
assert "Country" in auth._status.text(), "no country-required error"
auth._country.setText("Pakistan")

# 2. Valid sign-up -> log-in step.
auth._password.setText("password123")
auth._submit_signup()
app.processEvents()
assert auth._step == "login", f"expected login step, got {auth._step}"
assert auth.account.exists(), "account was not created"
auth.grab().save(str(SHOT_DIR / "auth-v5-login.png"))

# 3. Exact log-in errors — and the app never opens on a wrong one.
auth._login_email.setText("nobody@example.com")
auth._login_password.setText("wrongpassword")
auth._submit_login()
app.processEvents()
assert auth._step == "login", "both-wrong must not pass login"
assert auth._status.text() == "Email and password incorrect", \
    f"both-wrong error wrong: {auth._status.text()}"
auth._login_email.setText("nobody@example.com")
auth._login_password.setText("password123")  # right password, wrong email
auth._submit_login()
app.processEvents()
assert auth._status.text() == "Incorrect email", \
    f"unknown-email error wrong: {auth._status.text()}"
auth._login_email.setText("test@example.com")
auth._login_password.setText("wrongpassword")
auth._submit_login()
app.processEvents()
assert auth._step == "login", "wrong password must not pass login"
assert auth._status.text() == "Incorrect password", \
    f"wrong-password error wrong: {auth._status.text()}"
print("exact login errors OK")

# 4. Forgot-password flow: unknown email errors; known email with NO
#    sender configured says so plainly and sends NOTHING (no code on
#    screen, no fake success).
auth._show_step("reset")
auth._reset_email_field.setText("nobody@example.com")
auth._submit_reset_email()
app.processEvents()
assert auth._step == "reset", "unknown email must not leave reset step"
assert "No account" in auth._status.text()
auth._reset_email_field.setText("test@example.com")
auth._submit_reset_email()
app.processEvents()
assert auth._step == "reset", "no sender: must stay on reset step"
assert "No email sender" in auth._status.text(), auth._status.text()
assert not hasattr(auth, "_reset_code"), "code must never exist on screen"
print("reset without sender OK:", auth._status.text())

# 4b. Set up the sender email (local test SMTP server, real socket
#     delivery) from the reset screen itself.
with TestSMTPServer() as server:
    auth._show_step("smtp_setup")
    auth._smtp_server_f.setText("127.0.0.1")
    auth._smtp_port_f.setText(str(server.port))
    auth._smtp_user_f.setText("nova-sender@example.com")
    auth._smtp_pass_f.setText("test-app-password")
    auth._test_smtp_setup()
    app.processEvents()
    assert "Test email sent" in auth._status.text(), auth._status.text()
    assert len(server.messages) == 1, "test email was not delivered"
    assert server.messages[0]["to"] == ["nova-sender@example.com"]
    print("SMTP setup + test email OK (real delivery to local server)")
    auth._submit_smtp_setup()
    app.processEvents()
    assert auth._step == "reset", "SMTP save should return to reset"

    # 4c. Now the reset email REALLY goes out — read the code from the
    #     delivered email (the way the user would), never from the app.
    auth._reset_email_field.setText("test@example.com")
    auth._submit_reset_email()
    app.processEvents()
    assert auth._step == "reset_code", f"expected reset_code, got {auth._step}"
    assert not hasattr(auth, "_reset_code"), "code must never be on screen"
    reset_msgs = [m for m in server.messages if m["to"] == ["test@example.com"]]
    assert len(reset_msgs) == 1, f"reset email not delivered: {server.messages}"
    code = re.search(r"(\d{6})", reset_msgs[0]["data"]).group(1)
    print("reset email delivered to test@example.com, code in email only")
    # Wrong code fails; right code (from the email) + new password works.
    auth.set_reset_code("000000")
    auth._new_password.setText("newpassword99")
    auth._confirm_password.setText("newpassword99")
    auth._submit_reset_code()
    app.processEvents()
    assert auth._step == "reset_code", "wrong reset code must not pass"
    auth.set_reset_code(code)
    auth._submit_reset_code()
    app.processEvents()
    assert auth._step == "login", "reset should return to login"
    assert auth.account.verify("test@example.com", "newpassword99")
    assert not auth.account.verify("test@example.com", "password123")
    print("password reset OK (old password dead, new password works)")

# 5. Correct log-in (new password) -> API-key step.
auth._login_email.setText("test@example.com")
auth._login_password.setText("newpassword99")
auth._submit_login()
app.processEvents()
assert auth._step == "api", f"expected api step, got {auth._step}"
auth.grab().save(str(SHOT_DIR / "auth-v5-apikey.png"))

# 6. Save a key, dashboard launches (auth window hides, no dashboard
#    existed before this point).
auth._key.setText("AIzaTestKey1234567890")
launched = []
auth.done.connect(lambda: launched.append(True))
auth._submit_key()
app.processEvents()
assert launched, "auth done was not emitted"
assert auth.isHidden(), "auth window should hide after API step"
assert agent.has_key(), "API key was not stored"
assert agent.keystore.load_key() == "AIzaTestKey1234567890"

# 7. Dashboard: build it the way run_gui does (after auth only).
# Auto voice off here (no mic in VM; covered by
# tests/test_step1_1_auto_voice.py with a fake core).
agent.config.set("voice", "auto_start", value=False)
window = MainWindow(agent=agent, authenticated=True)
window.show()
app.processEvents()
time.sleep(1.0)
app.processEvents()
assert window.isVisible(), "dashboard not visible"
# Stonic-like front checks.
assert window.globe is not None
from nova.gui.widgets import DottedGlobeWidget, EtherealFigure
assert isinstance(window.globe, DottedGlobeWidget), "globe is not dotted"
assert window.figure is not None
assert isinstance(window.figure, EtherealFigure), "centre is not the figure"
assert window.orb is window.figure, "orb alias must be the figure"
# Rail buttons carry glyph + name; check by text content.
all_btn_texts = [b.text() for b in window.findChildren(type(window.ptt))]
assert any("MEMORY" in t for t in all_btn_texts), "MEMORY rail missing"
assert any("SKILLS" in t for t in all_btn_texts), "SKILLS rail missing"
assert any("CHARACTER" in t for t in all_btn_texts), "CHARACTER rail missing"
assert any("SETTING" in t for t in all_btn_texts), "SETTING rail missing"
assert window.ptt.text() == "●  PTT", window.ptt.text()
assert window.terminate_btn.height() <= 32, "terminate must be small"
assert window.ptt.height() <= 32, "PTT must be small"
# REPORT is not on the rail — and v5: not in the Visual Hub header
# either (the mockup's hub header is just Visual Hub / Gesture).
# REPORT stays reachable from NOTES ("Open full report").
assert set(window.rail_buttons) == {"MEMORY", "SKILLS", "CHARACTER",
                                    "SETTING"}, window.rail_buttons.keys()
hub_btns = [b.text() for b in window.hub.findChildren(type(window.ptt))]
assert "REPORT" not in hub_btns, "REPORT button must not be in hub header"
all_btns = [b.text() for b in window.findChildren(type(window.ptt))]
assert "Open full report" in all_btns, "REPORT must stay reachable in NOTES"
# Visual Hub: 4 numbered suggestions (v7: the exact mockup four;
# the number is cyan rich text, so strip the tags first).
assert len(window.hub_suggestions) == 4, "Visual Hub needs 4 suggestions"
import re as _re
_plain = _re.sub(r"<[^>]+>", "",
                 window.hub_suggestions[0].text()).replace("&nbsp;", " ")
assert _plain.startswith("01"), "hub numbering"
from nova.gui.window import HUB_SUGGESTIONS as _HUB
assert [_re.sub(r"<[^>]+>", "", b.text()).replace("&nbsp;", " ")[4:]
        for b in window.hub_suggestions] == list(_HUB), \
    "hub suggestions must be the mockup four"
# v5: the three pick cards are visible from the first paint (the
# fallback picks render immediately; the live fetch replaces them
# later) — never a self-promo card.
assert len(window.pick_cards) == 3, "three pick cards must show at boot"
pick_texts = [w.text() for c in window.pick_cards
              for w in c.findChildren(type(window.status_line))]
assert not any("your AI assistant" in t for t in pick_texts), \
    "self-promo card must never show"
# Voice panel: state chip (SYSTEM READY, or SPEAKING/LISTENING
# while the first-run greeting is playing) + Roman Urdu + input.
all_labels = [w.text() for w in window.findChildren(type(window.status_line))]
assert any(t in ("SYSTEM READY", "SPEAKING", "LISTENING", "THINKING")
           for t in all_labels), "state chip missing"
assert any("Aapka personal AI assistant" in t for t in all_labels), \
    "Roman Urdu intro missing"
assert window.input.placeholderText() == "Type to Nova Voice...", \
    f"input placeholder wrong: {window.input.placeholderText()}"
print("front OK: dotted globe, figure, rail MEMORY/SKILLS/CHARACTER/"
      "SETTING, Visual Hub (no REPORT in hub header), voice panel, "
      "slim Terminate/PTT")

# 8. Orb speaking animation: real level drives the bars.
window.orb.set_state("speaking")
window._level_sig.emit(0.9)
app.processEvents()
assert window.orb._level > 0.8, "orb level did not follow real audio"
window._level_sig.emit(0.0)
app.processEvents()
assert window.orb._level == 0.0
# Envelope of real PCM: silence -> 0, loud tone -> > 0.
import array as _array
silent = bytes(3200)
loud = _array.array("h", [8000] * 1600).tobytes()
assert MainWindow._rms_level(silent) == 0.0
assert MainWindow._rms_level(loud) > 0.3
assert len(MainWindow._envelope(loud * 10)) == 10
print("orb audio level OK (real RMS, not random)")

# 9. Greeting should be in the chat (spoken path has no TTS here, but
#    the chat board gets the greeting + 2s-later capabilities message).
for _ in range(60):
    time.sleep(0.05)
    app.processEvents()
texts = []
for row in range(window.chat_layout.count()):
    item = window.chat_layout.itemAt(row)
    if item is None:
        continue
    lay = item.layout()
    if lay is None:
        continue
    for i in range(lay.count()):
        w = lay.itemAt(i).widget()
        if w is not None:
            for lbl in w.findChildren(type(window.status_line)):
                texts.append(lbl.text())
print("chat texts:", texts[:6])
assert any("Hello sir" in t for t in texts), "greeting not in chat"
assert any("Main aapke liye kya-kya" in t for t in texts), \
    "capabilities msg not in chat"
window.grab().save(str(SHOT_DIR / "front-v5-idle.png"))
# Speaking shot: real level high -> figure glow/wisps up.
window._set_state("speaking")
window.figure.set_audio_level(0.9)
for _ in range(6):
    window.figure._tick()
app.processEvents()
time.sleep(0.3)
app.processEvents()
window.grab().save(str(SHOT_DIR / "front-v5-speaking.png"))
# v5: side-by-side sizes for the mockup comparison — 1920x1000 AND
# 1920x1080, with all four hub lines fully inside the window.
for w_px, h_px in ((1920, 1000), (1920, 1080)):
    window.resize(w_px, h_px)
    app.processEvents()
    time.sleep(0.3)
    app.processEvents()
    assert window.width() == w_px and window.height() == h_px, \
        f"window did not resize to {w_px}x{h_px}"
    for i, btn in enumerate(window.hub_suggestions):
        assert btn.isVisible(), f"hub line {i + 1} hidden at {w_px}x{h_px}"
        br = btn.mapTo(window, btn.rect().bottomRight())
        assert br.y() <= window.height() - 2, \
            f"hub line {i + 1} clipped at {w_px}x{h_px}"
    window.grab().save(str(SHOT_DIR / f"front-v5-{w_px}x{h_px}.png"))
    print(f"hub 4/4 visible at {w_px}x{h_px}")

# 10. Overlays construct without error (MEMORY/SKILLS/REPORT/SETTING),
#     including the new SMTP section in SETTING.
for cls in (MemoryOverlay, SkillsOverlay, ReportOverlay, SettingsOverlay):
    dlg = cls(window, agent)
    print(cls.__name__, "OK, size", dlg.size().width(), "x", dlg.size().height())
    if cls is SettingsOverlay:
        assert hasattr(dlg, "_smtp_server"), "SMTP section missing in Settings"
        assert hasattr(dlg, "_smtp_pass"), "SMTP password field missing"
    dlg.close()

# 10b. Feature-parity screens: Character picker, Settings (voice /
#     engine / awareness+camera), Call screen, NOTES page.
from nova.gui.call_window import CallDialog
from nova.gui.overlays import CharacterOverlay
char_dlg = CharacterOverlay(window, agent)
char_dlg.show()
app.processEvents()
time.sleep(0.3)
app.processEvents()
char_dlg.grab().save(str(SHOT_DIR / "character-v5-picker.png"))
char_dlg.close()
settings_dlg = SettingsOverlay(window, agent)
settings_dlg.show()
app.processEvents()
time.sleep(0.3)
app.processEvents()
settings_dlg.grab().save(str(SHOT_DIR / "front-v5-settings.png"))
settings_dlg.close()
call_dlg = CallDialog(window, agent)
call_dlg.show()
app.processEvents()
time.sleep(0.3)
app.processEvents()
call_dlg.grab().save(str(SHOT_DIR / "front-v5-call.png"))
call_dlg.close()
window._set_right_tab("notes")
app.processEvents()
time.sleep(0.3)
app.processEvents()
window.grab().save(str(SHOT_DIR / "front-v5-notes.png"))
window._set_right_tab("voice")
# Narrow responsive check: 900px wide must stay clean (no clipped
# text, no overlap) — panels shrink, rail goes narrow, the
# connector strip hides.
window.resize(900, 700)
app.processEvents()
time.sleep(0.3)
app.processEvents()
assert window.width() == 900, f"narrow window is {window.width()}px"
assert window.left_panel.width() <= 240, "left panel did not shrink"
assert not window.connector.isVisible(), "strip must hide below 1000px"
window.grab().save(str(SHOT_DIR / "front-v5-narrow.png"))
window.resize(1280, 800)
app.processEvents()
print("parity screens OK: character, settings, call, notes, narrow")

# 11. Orb state changes + globe widget exist.
window._set_state("speaking")
window._set_state("listening")
print("globe rotation:", window.globe.rotation_deg, "figure state:",
      window.figure._state)
print("orb state:", window.orb._state)
window.close()
print("QT BOOT TEST: PASS")
