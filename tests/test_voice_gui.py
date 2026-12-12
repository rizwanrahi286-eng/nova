"""Step 1 — real voice conversation GUI integration tests.

Headless Qt (offscreen). A fake VoiceConversation is injected into
nova.gui.window / nova.gui.call_window, so these tests verify the
GUI contract (controls, worker-thread start, states, transcripts,
PTT, typed-while-live, call dialog) without mic/network. The real
core is built against the same contract:

  VoiceConversation(api_key, system_instruction='', voice_name='Aoede',
                    mode='hands_free', ...)
  callbacks on_state/on_error/on_transcript/on_level/on_text,
  start() blocking, stop(), set_mode(), set_ptt_pressed(),
  interrupt(), send_text() -> bool, is_active/mode/state.

Run:
  LD_LIBRARY_PATH=$HOME/workspace/nova-v2/qtlibs \
  QT_QPA_PLATFORM=offscreen \
  ~/workspace/nova-v2/qt-shot-venv/bin/python \
      -m unittest tests.test_voice_gui -v
  (or: .../python tests/test_voice_gui.py)
"""

import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication, QLabel

from nova.agent import Agent
from nova.gui import call_window as call_mod
from nova.gui import window as window_mod
from nova.gui.theme import load_fonts
from nova.gui.window import FALLBACK_PICKS, MainWindow
from nova.paths import NovaPaths
from nova.plugins import first_run_greeting

_APP = None
# Offline boot: picks fetch returns fallback picks (no network).
MainWindow._fetch_picks = staticmethod(lambda: list(FALLBACK_PICKS))

FAIL_MSG = ("Microphone ki permission nahi mili. Windows Settings mein "
            "microphone access ON karein, phir dobara try karein.")


def _app():
    global _APP
    if _APP is None:
        _APP = QApplication.instance() or QApplication(sys.argv)
        load_fonts(_APP)
    return _APP


def _wait(pred, timeout=5.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        _app().processEvents()
        if pred():
            return True
        time.sleep(0.02)
    _app().processEvents()
    return bool(pred())


class FakeVoiceConversation:
    """Contract-faithful fake: records every call, emits callbacks
    from start() like the real core (connecting -> listening)."""

    instances: list = []
    fail = False
    block_event: threading.Event | None = None

    def __init__(self, api_key, system_instruction="", voice_name="Aoede",
                 mode="hands_free", mic_factory=None,
                 speaker_factory=None, live_factory=None):
        self.api_key = api_key
        self.system_instruction = system_instruction
        self.voice_name = voice_name
        self.mode = mode
        self.state = "idle"
        self.is_active = False
        self.calls: list = []
        self.sent: list = []
        self.interrupted = 0
        self.stopped = False
        self.ptt_pressed = False
        self.on_state = self.on_error = self.on_transcript = None
        self.on_level = self.on_text = None
        FakeVoiceConversation.instances.append(self)

    def start(self):
        self.calls.append(("start", threading.current_thread().name))
        if self.on_state:
            self.on_state("connecting")
        if FakeVoiceConversation.block_event is not None:
            FakeVoiceConversation.block_event.wait(timeout=5)
        if FakeVoiceConversation.fail:
            if self.on_error:
                self.on_error(FAIL_MSG)
            raise RuntimeError(FAIL_MSG)
        self.is_active = True
        self.state = "listening"
        if self.on_state:
            self.on_state("listening")

    def stop(self):
        self.calls.append(("stop",))
        self.stopped = True
        self.is_active = False
        self.state = "closed"

    def set_mode(self, mode):
        self.calls.append(("set_mode", mode))
        self.mode = mode

    def set_ptt_pressed(self, pressed):
        self.calls.append(("set_ptt_pressed", bool(pressed)))
        self.ptt_pressed = bool(pressed)

    def interrupt(self):
        self.calls.append(("interrupt",))
        self.interrupted += 1
        self.state = "interrupted"

    def send_text(self, text):
        self.calls.append(("send_text", text))
        self.sent.append(text)
        return True

    def greet(self, prompt):
        self.calls.append(("greet", prompt))
        self.sent.append(prompt)
        return True


def _agent(key=True, auto_start=False):
    agent = Agent(paths=NovaPaths(Path(tempfile.mkdtemp(prefix="nova-vg-"))))
    # Step 1.1 auto voice is covered in test_step1_1_auto_voice;
    # these contract tests drive voice manually.
    agent.config.set("voice", "auto_start", value=auto_start)
    if key:
        agent.keystore.save_key("fake-key-for-voice-gui-tests")
    first_run_greeting.mark_first_run_done(agent.session_memory())
    return agent


def _window(key=True):
    _app()
    window = MainWindow(agent=_agent(key=key), authenticated=True)
    window.resize(1600, 900)
    window.show()
    _app().processEvents()
    return window


def _chat_texts(window):
    return [w.text() for w in window.chat_inner.findChildren(QLabel)]


def _bubble_count(window):
    return window.chat_layout.count() - 1  # minus trailing stretch


class VoiceGuiTestCase(unittest.TestCase):
    def setUp(self):
        FakeVoiceConversation.instances = []
        FakeVoiceConversation.fail = False
        FakeVoiceConversation.block_event = None
        self._orig_window_vc = window_mod.VoiceConversation
        self._orig_call_vc = call_mod.VoiceConversation
        window_mod.VoiceConversation = FakeVoiceConversation
        call_mod.VoiceConversation = FakeVoiceConversation
        self.window = None

    def tearDown(self):
        if self.window is not None:
            self.window.close()
            _app().processEvents()
        window_mod.VoiceConversation = self._orig_window_vc
        call_mod.VoiceConversation = self._orig_call_vc

    def start_voice(self):
        self.window.mic_btn.click()
        self.assertTrue(
            _wait(lambda: self.window.state_chip.text() == "LISTENING"),
            "voice did not reach LISTENING")
        return FakeVoiceConversation.instances[-1]


class TestIdleControls(VoiceGuiTestCase):
    def test_controls_visible_in_idle_and_ready_pill(self):
        self.window = _window()
        w = self.window
        self.assertTrue(w._mic_row.isVisible())
        self.assertTrue(w.mic_btn.isVisible())
        self.assertIn("Start voice", w.mic_btn.text())
        self.assertTrue(w.hands_free_btn.isVisible())
        self.assertTrue(w.hands_free_btn.isCheckable())
        self.assertTrue(w.interrupt_btn.isVisible())
        # Centre Terminate/PTT row only while connecting/active.
        self.assertFalse(w._ctl_row.isVisible())
        self.assertEqual(w.state_chip.text(), "SYSTEM READY")
        self.assertNotIn("Opening the voice channel",
                         w.status_line.text())
        self.assertIn("ready", w.status_line.text().lower())

    def test_config_defaults(self):
        from nova.config import DEFAULTS
        self.assertIs(DEFAULTS["voice"]["hands_free"], True)
        self.assertIs(DEFAULTS["voice"]["auto_start"], True)
        self.assertEqual(DEFAULTS["voice"]["ptt_key"], "`")
        self.window = _window()
        self.assertIs(
            self.window.agent.config.get("voice", "hands_free"), True)
        self.assertEqual(
            self.window.agent.config.get("voice", "ptt_key"), "`")

    def test_no_key_start_is_plain_error_and_idle(self):
        self.window = _window(key=False)
        self.window.mic_btn.click()
        _app().processEvents()
        self.assertEqual(self.window.state_chip.text(), "SYSTEM READY")
        self.assertTrue(any("API key chahiye" in t
                            for t in _chat_texts(self.window)))
        self.assertEqual(FakeVoiceConversation.instances, [])


class TestStartStop(VoiceGuiTestCase):
    def test_start_connecting_then_listening_on_worker(self):
        self.window = _window()
        w = self.window
        FakeVoiceConversation.block_event = threading.Event()
        w.mic_btn.click()
        self.assertTrue(_wait(
            lambda: w.state_chip.text() == "CONNECTING"))
        self.assertIn("Opening the voice channel", w.status_line.text())
        self.assertTrue(w._ctl_row.isVisible())
        self.assertIn("Stop voice", w.mic_btn.text())
        FakeVoiceConversation.block_event.set()
        self.assertTrue(_wait(
            lambda: w.state_chip.text() == "LISTENING"))
        fake = FakeVoiceConversation.instances[-1]
        self.assertEqual(fake.voice_name, "Aoede")
        self.assertEqual(fake.mode, "hands_free")  # always listening default
        start_call = [c for c in fake.calls if c[0] == "start"][0]
        self.assertNotEqual(start_call[1], threading.main_thread().name)

    def test_start_failure_error_bubble_idle_text_still_works(self):
        self.window = _window()
        w = self.window
        FakeVoiceConversation.fail = True
        w.mic_btn.click()
        self.assertTrue(_wait(
            lambda: w.state_chip.text() == "SYSTEM READY"
            and _bubble_count(w) >= 1))
        texts = _chat_texts(w)
        # Full Roman Urdu error, exactly once (on_error + raise deduped).
        self.assertEqual(texts.count(FAIL_MSG), 1, texts)
        self.assertIn("Start voice", w.mic_btn.text())
        self.assertFalse(w._ctl_row.isVisible())
        self.assertIsNone(w._voice)
        # Text chat still works after the voice failure.
        handled = []
        w.agent.handle_text = lambda text, source="chat": \
            handled.append((text, source)) or "ok"
        w.input.setText("salam nova")
        w._send_typed()
        self.assertTrue(_wait(lambda: handled == [("salam nova", "chat")]))

    def test_interrupt_barges_in_terminate_ends(self):
        self.window = _window()
        w = self.window
        fake = self.start_voice()
        w.interrupt_btn.click()
        _app().processEvents()
        self.assertEqual(fake.interrupted, 1)
        self.assertFalse(fake.stopped)
        self.assertIsNotNone(w._voice)
        self.assertEqual(w.state_chip.text(), "INTERRUPTED")
        self.assertTrue(w._ctl_row.isVisible())
        w.terminate_btn.click()
        self.assertTrue(_wait(lambda: fake.stopped))
        self.assertEqual(w.state_chip.text(), "SYSTEM READY")
        self.assertFalse(w._ctl_row.isVisible())
        self.assertIn("Start voice", w.mic_btn.text())
        self.assertIsNone(w._voice)


class TestPttAndHandsFree(VoiceGuiTestCase):
    def test_ptt_press_starts_session_release_gates_off(self):
        self.window = _window()
        w = self.window
        w.ptt.pressed.emit()
        self.assertTrue(_wait(lambda: bool(
            FakeVoiceConversation.instances)
            and ("set_ptt_pressed", True)
            in FakeVoiceConversation.instances[-1].calls))
        fake = FakeVoiceConversation.instances[-1]
        self.assertEqual(fake.mode, "ptt")
        self.assertTrue(_wait(
            lambda: w.state_chip.text() == "LISTENING"))
        w.ptt.released.emit()
        _app().processEvents()
        self.assertIn(("set_ptt_pressed", False), fake.calls)
        self.assertFalse(fake.stopped)  # release gates mic, not session

    def test_hands_free_toggle_persists_and_sets_mode(self):
        self.window = _window()
        w = self.window
        fake = self.start_voice()
        self.assertTrue(w.hands_free_btn.isChecked())  # default ON
        w.hands_free_btn.click()
        _app().processEvents()
        self.assertFalse(w.hands_free_btn.isChecked())
        self.assertIs(w.agent.config.get("voice", "hands_free"), False)
        self.assertIn(("set_mode", "ptt"), fake.calls)
        w.hands_free_btn.click()
        _app().processEvents()
        self.assertIs(w.agent.config.get("voice", "hands_free"), True)
        self.assertIn(("set_mode", "hands_free"), fake.calls)

    def test_ptt_key_toggle(self):
        self.window = _window()
        w = self.window
        self.assertIsNotNone(w._ptt_shortcut)
        w._ptt_toggle()  # key press: talk
        self.assertTrue(_wait(lambda: bool(
            FakeVoiceConversation.instances)
            and ("set_ptt_pressed", True)
            in FakeVoiceConversation.instances[-1].calls))
        fake = FakeVoiceConversation.instances[-1]
        w._ptt_toggle()  # key press again: release gate
        _app().processEvents()
        self.assertIn(("set_ptt_pressed", False), fake.calls)
        self.assertFalse(fake.stopped)


class TestTranscriptsAndTyped(VoiceGuiTestCase):
    def test_partial_transcripts_one_bubble_final_settles(self):
        self.window = _window()
        w = self.window
        fake = self.start_voice()
        fake.on_transcript("Assalam", "user", False)
        fake.on_transcript("Assalam alaikum Nova", "user", False)
        _app().processEvents()
        self.assertEqual(_bubble_count(w), 1)
        self.assertIn("Assalam alaikum Nova", _chat_texts(w))
        fake.on_transcript("Assalam alaikum Nova", "user", True)
        _app().processEvents()
        self.assertEqual(_bubble_count(w), 1)
        self.assertIn("voice → typed", _chat_texts(w))
        fake.on_transcript("Wa alaikum", "model", False)
        fake.on_transcript("Wa alaikum assalam!", "model", False)
        _app().processEvents()
        self.assertEqual(_bubble_count(w), 2)
        fake.on_transcript("Wa alaikum assalam!", "model", True)
        _app().processEvents()
        self.assertEqual(_bubble_count(w), 2)
        self.assertIn("speaking — typed as spoken", _chat_texts(w))
        # on_text duplicate of the spoken transcript: no new bubble.
        fake.on_text("Wa alaikum assalam!")
        _app().processEvents()
        self.assertEqual(_bubble_count(w), 2)
        fake.on_text("Kaisay hain aap?")
        _app().processEvents()
        self.assertEqual(_bubble_count(w), 3)

    def test_typed_while_live_routes_to_voice_no_double(self):
        self.window = _window()
        w = self.window
        fake = self.start_voice()
        handled = []
        w.agent.handle_text = lambda text, source="chat": \
            handled.append(text) or "ok"
        w.input.setText("typed sawal hai")
        w._send_typed()
        _app().processEvents()
        self.assertEqual(fake.sent, ["typed sawal hai"])
        self.assertEqual(handled, [])  # agent/TTS path not run
        self.assertIn("typed sawal hai", _chat_texts(w))
        self.assertIn("typed → voice", _chat_texts(w))
        count = _bubble_count(w)
        # Echo transcript of the typed text must not duplicate it.
        fake.on_transcript("typed sawal hai", "user", True)
        _app().processEvents()
        self.assertEqual(_bubble_count(w), count)


class TestStateMapping(VoiceGuiTestCase):
    def test_state_chip_pill_figure_mapping(self):
        self.window = _window()
        w = self.window
        cases = [
            ("connecting", "CONNECTING", "Opening the voice channel",
             "thinking"),
            ("listening", "LISTENING", "LISTENING", "listening"),
            ("thinking", "THINKING", "THINKING", "thinking"),
            ("speaking", "SPEAKING", "SPEAKING", "speaking"),
            ("interrupted", "INTERRUPTED", "Interrupted", "listening"),
            ("error", "ERROR", "masla", "idle"),
            ("idle", "SYSTEM READY", "ready", "idle"),
            ("closed", "SYSTEM READY", "ready", "idle"),
        ]
        for state, chip, pill, fig in cases:
            w._set_state(state)
            _app().processEvents()
            self.assertEqual(w.state_chip.text(), chip, state)
            self.assertIn(pill, w.status_line.text(), state)
            self.assertEqual(w.figure._state, fig, state)

    def test_real_levels_drive_figure_by_source(self):
        self.window = _window()
        w = self.window
        self.start_voice()
        w._set_state("listening")
        w._on_voice_level(0.7, "mic")
        self.assertAlmostEqual(w.figure._level, 0.7)
        w._on_voice_level(0.2, "model")  # model must not fight mic
        self.assertAlmostEqual(w.figure._level, 0.7)
        w._set_state("speaking")
        w._on_voice_level(0.4, "model")
        self.assertAlmostEqual(w.figure._level, 0.4)
        w._on_voice_level(0.9, "mic")  # mic must not fight model
        self.assertAlmostEqual(w.figure._level, 0.4)


class TestCallDialog(VoiceGuiTestCase):
    def _dlg(self, key=True):
        from nova.gui.call_window import CallDialog
        _app()
        dlg = CallDialog(None, _agent(key=key))
        dlg.show()
        _app().processEvents()
        return dlg

    def test_call_start_mute_typed_end_with_fake(self):
        dlg = self._dlg()
        try:
            self.assertIn("not a phone call",
                          " ".join(w.text() for w in
                                   dlg.findChildren(QLabel)))
            dlg.start_btn.click()
            self.assertTrue(_wait(
                lambda: "Listening" in dlg.status.text()
                or "Live call" in dlg.status.text()))
            fake = FakeVoiceConversation.instances[-1]
            self.assertEqual(fake.mode, "hands_free")
            # Transcript: partials update one log line, final settles.
            fake.on_transcript("Salam", "user", False)
            fake.on_transcript("Salam Nova", "user", True)
            fake.on_transcript("Wa alaikum assalam", "model", True)
            _app().processEvents()
            log = [w.text() for w in dlg.log_inner.findChildren(QLabel)]
            self.assertEqual(log.count("You: Salam Nova"), 1, log)
            self.assertIn("Nova: Wa alaikum assalam", log)
            # Orb level from real model level.
            fake.on_state("speaking")
            fake.on_level(0.8, "model")
            _app().processEvents()
            self.assertAlmostEqual(dlg.orb._level, 0.8)
            # Mute gates mic (PTT unpressed), unmute hands-free.
            dlg.mute_btn.click()
            _app().processEvents()
            self.assertIn(("set_mode", "ptt"), fake.calls)
            self.assertIn(("set_ptt_pressed", False), fake.calls)
            dlg.mute_btn.click()
            _app().processEvents()
            self.assertIn(("set_mode", "hands_free"), fake.calls)
            # Typed during call goes to the voice session.
            dlg.speak_input.setText("call typed")
            dlg._speak_typed()
            self.assertEqual(fake.sent, ["call typed"])
            dlg.end_btn.click()
            self.assertTrue(_wait(lambda: fake.stopped))
            self.assertEqual(dlg.status.text(), "Call ended.")
            self.assertFalse(dlg._started)
        finally:
            dlg.close()

    def test_call_start_failure_roman_urdu(self):
        FakeVoiceConversation.fail = True
        dlg = self._dlg()
        try:
            dlg.start_btn.click()
            self.assertTrue(_wait(lambda: not dlg._started
                                  and FAIL_MSG in dlg.status.text()))
            log = [w.text() for w in dlg.log_inner.findChildren(QLabel)]
            self.assertEqual(
                sum(FAIL_MSG in t for t in log), 1, log)
            self.assertTrue(dlg.start_btn.isEnabled())
        finally:
            dlg.close()


class TestSettingsConsistency(VoiceGuiTestCase):
    def test_settings_hands_free_and_ptt_key_match_config(self):
        from nova.gui.overlays import SettingsOverlay
        _app()
        agent = _agent()
        agent.config.set("voice", "hands_free", value=True)
        dlg = SettingsOverlay(None, agent)
        try:
            dlg.show()
            _app().processEvents()
            self.assertTrue(dlg._hands_free.isChecked())
            self.assertEqual(dlg._ptt_pick.currentText(), "`")
            dlg._hands_free.setChecked(False)
            _app().processEvents()
            self.assertIs(agent.config.get("voice", "hands_free"), False)
        finally:
            dlg.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
