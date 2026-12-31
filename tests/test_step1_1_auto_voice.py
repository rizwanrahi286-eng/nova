"""Step 1.1 — auto-start voice, spoken name greeting, always
listening, perfect smooth speech (Muhammad's order 2026-12-08).

GUI tests use a fake VoiceConversation (no mic/network); playback
tests drive the real PlaybackBuffer / StatefulResampler /
StreamingSpeaker with simulated jittery chunk arrival.

Run:
  LD_LIBRARY_PATH=$HOME/workspace/nova-v2/qtlibs \
  QT_QPA_PLATFORM=offscreen \
  ~/workspace/nova-v2/qt-shot-venv/bin/python \
      -m unittest tests.test_step1_1_auto_voice -v
"""

import array
import math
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
from nova.auth import AccountStore
from nova.gui import window as window_mod
from nova.gui.theme import load_fonts
from nova.gui.window import FALLBACK_PICKS, MainWindow
from nova.paths import NovaPaths
from nova.plugins import first_run_greeting
from nova.voice import (PlaybackBuffer, StatefulResampler,
                        StreamingSpeaker)

_APP = None
MainWindow._fetch_picks = staticmethod(lambda: list(FALLBACK_PICKS))

FAIL_MSG = ("Microphone ki permission nahi mili. Windows Settings "
            "mein microphone access ON karein.")


def _app():
    global _APP
    if _APP is None:
        _APP = QApplication.instance() or QApplication(sys.argv)
        load_fonts(_APP)
    return _APP


def _wait(pred, timeout=6.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        _app().processEvents()
        if pred():
            return True
        time.sleep(0.02)
    _app().processEvents()
    return bool(pred())


class FakeVoiceConversation:
    instances: list = []
    fail = False

    def __init__(self, api_key, system_instruction="",
                 voice_name="Aoede", mode="hands_free", **_kw):
        self.system_instruction = system_instruction
        self.voice_name = voice_name
        self.mode = mode
        self.state = "idle"
        self.is_active = False
        self.calls: list = []
        self.greetings: list = []
        self.sent: list = []
        self.stopped = False
        self.on_state = self.on_error = self.on_transcript = None
        self.on_level = self.on_text = None
        FakeVoiceConversation.instances.append(self)

    def start(self):
        self.calls.append(("start", threading.current_thread().name))
        if self.on_state:
            self.on_state("connecting")
        if FakeVoiceConversation.fail:
            if self.on_error:
                self.on_error(FAIL_MSG)
            raise RuntimeError(FAIL_MSG)
        self.is_active = True
        self.state = "listening"
        if self.on_state:
            self.on_state("listening")

    def greet(self, prompt):
        self.calls.append(("greet", prompt))
        self.greetings.append(prompt)
        self.state = "thinking"
        if self.on_state:
            self.on_state("thinking")
        return True

    def send_text(self, text):
        self.calls.append(("send_text", text))
        self.sent.append(text)
        return True

    def stop(self):
        self.stopped = True
        self.is_active = False
        self.state = "closed"

    def set_mode(self, mode):
        self.mode = mode

    def set_ptt_pressed(self, pressed):
        pass

    def interrupt(self):
        self.state = "interrupted"


def _agent_with_account(key=True):
    """Clean first run: sign up Muhammad Rizwan, log in, save key —
    the exact auth-flow state when the dashboard opens."""
    agent = Agent(paths=NovaPaths(
        Path(tempfile.mkdtemp(prefix="nova-s11-"))))
    store = AccountStore(agent.paths.base / "account.json")
    store.create("Muhammad", "Rizwan", "m@example.com",
                 "password123", about="tester", country="Pakistan")
    assert store.login_error("m@example.com", "password123") is None
    profile = store.profile()
    agent.config.set("profile", "first_name",
                     value=profile["first_name"])
    agent.config.set("profile", "last_name",
                     value=profile["last_name"])
    if key:
        agent.keystore.save_key("fake-key-for-step1-1-tests")
    first_run_greeting.mark_first_run_done(agent.session_memory())
    return agent


def _chat_texts(window):
    return [w.text() for w in window.chat_inner.findChildren(QLabel)]


class AutoVoiceGuiTestCase(unittest.TestCase):
    def setUp(self):
        FakeVoiceConversation.instances = []
        FakeVoiceConversation.fail = False
        self._orig = window_mod.VoiceConversation
        window_mod.VoiceConversation = FakeVoiceConversation
        self.window = None

    def tearDown(self):
        if self.window is not None:
            self.window.close()
            _app().processEvents()
        window_mod.VoiceConversation = self._orig

    def _open_dashboard(self, agent=None):
        _app()
        self.window = MainWindow(agent=agent or _agent_with_account(),
                                 authenticated=True)
        self.window.resize(1600, 900)
        self.window.show()
        _app().processEvents()
        return self.window


class TestAutoStartAndGreeting(AutoVoiceGuiTestCase):
    def test_dashboard_auto_starts_hands_free_and_greets_by_name(self):
        w = self._open_dashboard()
        # No button press: voice starts by itself, greets first.
        self.assertTrue(_wait(lambda: bool(
            FakeVoiceConversation.instances)
            and FakeVoiceConversation.instances[-1].greetings),
            "voice did not auto-start + greet")
        fake = FakeVoiceConversation.instances[-1]
        self.assertEqual(fake.mode, "hands_free")
        self.assertTrue(w.hands_free_btn.isChecked())
        self.assertIn("Stop voice", w.mic_btn.text())
        # Greeting prompt: full sign-up name, warm human intro.
        prompt = fake.greetings[0]
        self.assertIn("Hello Muhammad Rizwan, kaise ho?", prompt)
        self.assertIn("personal agent", prompt)
        self.assertIn("kya kar sakti hoon", prompt)
        # System instruction knows the name + human style.
        self.assertIn("Muhammad Rizwan", fake.system_instruction)
        self.assertIn("Alhamdulillah", fake.system_instruction)
        # While she speaks the greeting: SPEAKING pill; then back
        # to always LISTENING.
        fake.on_state("speaking")
        _app().processEvents()
        self.assertEqual(w.state_chip.text(), "SPEAKING")
        self.assertIn("SPEAKING", w.status_line.text())
        fake.on_state("listening")
        _app().processEvents()
        self.assertEqual(w.state_chip.text(), "LISTENING")
        self.assertIn("LISTENING", w.status_line.text())

    def test_greeting_once_per_login_not_on_show_or_focus(self):
        w = self._open_dashboard()
        self.assertTrue(_wait(lambda: bool(
            FakeVoiceConversation.instances)
            and FakeVoiceConversation.instances[-1].greetings))
        fake = FakeVoiceConversation.instances[-1]
        # Re-show / focus / resize must never re-greet or restart.
        w.hide()
        w.show()
        w.resize(1500, 850)
        w.activateWindow()
        for _ in range(20):
            _app().processEvents()
            time.sleep(0.05)
        self.assertEqual(len(FakeVoiceConversation.instances), 1)
        self.assertEqual(len(fake.greetings), 1)
        # Stop + manual restart in the same login: still no
        # second greeting.
        w.terminate_btn.click()
        self.assertTrue(_wait(lambda: fake.stopped))
        w.mic_btn.click()
        self.assertTrue(_wait(
            lambda: len(FakeVoiceConversation.instances) == 2
            and FakeVoiceConversation.instances[-1].is_active))
        self.assertEqual(
            FakeVoiceConversation.instances[-1].greetings, [])

    def test_pill_states_listening_thinking_speaking_exact(self):
        w = self._open_dashboard()
        self.assertTrue(_wait(
            lambda: w.state_chip.text() in ("THINKING", "LISTENING")))
        for state, chip in (("listening", "LISTENING"),
                            ("thinking", "THINKING"),
                            ("speaking", "SPEAKING"),
                            ("listening", "LISTENING")):
            w._set_state(state)
            _app().processEvents()
            self.assertEqual(w.state_chip.text(), chip)
            self.assertIn(chip, w.status_line.text())

    def test_voice_fail_dashboard_opens_text_chat_works(self):
        FakeVoiceConversation.fail = True
        w = self._open_dashboard()
        self.assertTrue(w.isVisible())
        # Voice Guard (2026-12-21): failure never auto-stops —
        # error shown once, Nova keeps reconnecting by itself.
        self.assertTrue(_wait(
            lambda: FAIL_MSG in _chat_texts(w)
            and w._voice_guard.desired_on),
            "plain Roman Urdu error bubble missing")
        self.assertEqual(_chat_texts(w).count(FAIL_MSG), 1)
        # Text chat fully working after the voice failure.
        handled = []
        w.agent.handle_text = lambda text, source="chat": \
            handled.append((text, source)) or "ok"
        w.input.setText("salam nova")
        w._send_typed()
        self.assertTrue(_wait(
            lambda: handled == [("salam nova", "chat")]))

    def test_no_key_no_auto_start_no_error_spam(self):
        w = self._open_dashboard(agent=_agent_with_account(key=False))
        for _ in range(30):
            _app().processEvents()
            time.sleep(0.05)
        self.assertEqual(FakeVoiceConversation.instances, [])
        self.assertEqual(w.state_chip.text(), "SYSTEM READY")
        self.assertFalse(any("API key" in t for t in _chat_texts(w)))


def _tone(value, samples):
    return array.array("h", [value] * samples).tobytes()


class TestSmoothPlayback(unittest.TestCase):
    def test_jittery_arrival_gapless_output(self):
        """Chunks arrive irregularly (network jitter); once the
        pre-buffer fills, output frames are continuous speech —
        no silence gaps inside the utterance, no underruns."""
        clock = [0.0]
        buf = PlaybackBuffer(24000, 1, now_fn=lambda: clock[0])
        # 2 s of speech in jittery chunks: 20ms, 300ms, 40ms, ...
        sizes_ms = [20, 300, 40, 250, 60, 400, 30, 500, 200, 200]
        assert sum(sizes_ms) == 2000
        out = []
        for ms in sizes_ms:
            buf.enqueue(_tone(6000, int(24000 * ms / 1000)))
            clock[0] += 0.02
            # Device consumes 20 ms frames continuously.
            for _ in range(3):
                chunk, drained = buf.read(480 * 2)
                out.append(chunk)
                self.assertFalse(drained)  # not flushed yet
        self.assertEqual(buf.underruns, 0)
        buf.flush()
        while buf.playing:
            chunk, drained = buf.read(480 * 2)
            out.append(chunk)
        self.assertTrue(drained)
        samples = array.array("h")
        samples.frombytes(b"".join(out))
        # Skip the initial pre-buffer silence, then speech must be
        # continuous: no silent frame inside the utterance.
        first = next(i for i, v in enumerate(samples) if v != 0)
        speech = samples[first:first + 48000]
        silent_frames = sum(
            1 for f in range(0, len(speech) - 480, 480)
            if all(v == 0 for v in speech[f:f + 480]))
        self.assertEqual(silent_frames, 0)

    def test_underrun_rebuffers_never_fake_drained(self):
        clock = [0.0]
        buf = PlaybackBuffer(24000, 1, now_fn=lambda: clock[0])
        buf.enqueue(_tone(6000, 24000))  # 1 s, above pre-buffer
        chunk, drained = buf.read(480 * 2)
        self.assertTrue(any(chunk))
        self.assertFalse(drained)
        # Drain the device dry without flush: starvation.
        for _ in range(60):
            chunk, drained = buf.read(480 * 2)
            self.assertFalse(drained)
        self.assertEqual(buf.state, "rebuffering")
        self.assertGreaterEqual(buf.underruns, 1)
        self.assertTrue(buf.playing)  # still SPEAKING, not drained
        # More audio arrives: re-buffer threshold releases cleanly.
        buf.enqueue(_tone(6000, 24000))
        chunk, drained = buf.read(480 * 2)
        self.assertTrue(any(chunk))
        buf.flush()
        while buf.playing:
            chunk, drained = buf.read(480 * 2)
        self.assertTrue(drained)

    def test_short_utterance_plays_on_flush_and_on_timeout(self):
        clock = [0.0]
        buf = PlaybackBuffer(24000, 1, now_fn=lambda: clock[0])
        buf.enqueue(_tone(6000, 2400))  # 100 ms < pre-buffer
        chunk, _ = buf.read(480 * 2)
        self.assertEqual(chunk, b"\x00" * 960)  # held, not stutter
        buf.flush()
        chunk, _ = buf.read(480 * 2)
        self.assertTrue(any(chunk))
        # Timeout path (no flush signal): still plays.
        clock2 = [0.0]
        buf2 = PlaybackBuffer(24000, 1, now_fn=lambda: clock2[0])
        buf2.enqueue(_tone(6000, 2400))
        clock2[0] += PlaybackBuffer.START_TIMEOUT + 0.01
        chunk, _ = buf2.read(480 * 2)
        self.assertTrue(any(chunk))

    def test_stateful_resampler_chunked_equals_whole(self):
        sine = array.array("h", [
            int(10000 * math.sin(2 * math.pi * 440 * i / 24000))
            for i in range(24000)])
        chunked_resampler = StatefulResampler(24000, 48000)
        parts = [chunked_resampler.feed(sine[i:i + 997].tobytes())
                 for i in range(0, len(sine), 997)]
        parts.append(chunked_resampler.flush())
        whole_resampler = StatefulResampler(24000, 48000)
        whole = (whole_resampler.feed(sine.tobytes())
                 + whole_resampler.flush())
        self.assertEqual(b"".join(parts), whole)
        # No boundary jumps: max sample-to-sample step stays in
        # the sine's natural range.
        out = array.array("h")
        out.frombytes(whole)
        max_step = max(abs(out[i + 1] - out[i])
                       for i in range(len(out) - 1))
        self.assertLess(max_step, 700)

    def test_speaker_prebuffer_flush_drained_once(self):
        class FakeStream:
            def __init__(self, kwargs):
                self.callback = kwargs["callback"]
                self.aborted = 0

            def start(self):
                pass

            def abort(self):
                self.aborted += 1

            def stop(self):
                pass

            def close(self):
                pass

        class FakeSD:
            def __init__(self):
                self.streams = []

            def query_devices(self, kind=None):
                return {"max_output_channels": 2,
                        "default_samplerate": 48000}

            def RawOutputStream(self, **kwargs):
                stream = FakeStream(kwargs)
                self.streams.append(stream)
                return stream

        drained = []
        sd = FakeSD()
        speaker = StreamingSpeaker(
            sounddevice_module=sd,
            on_drained=lambda: drained.append(1))
        speaker.start()
        self.assertEqual(speaker.device_rate, 24000)
        stream = sd.streams[-1]
        # Jittery small chunks at 24 kHz.
        for _ in range(5):
            speaker.enqueue(_tone(5000, 1200), sample_rate=24000)
        out = bytearray(480 * 2)
        stream.callback(out, 480, None, None)
        # 250 ms buffered < 400 ms pre-buffer: held, silent, no drain.
        self.assertEqual(bytes(out), b"\x00" * 960)
        self.assertEqual(drained, [])
        self.assertTrue(speaker.is_playing)
        for _ in range(5):
            speaker.enqueue(_tone(5000, 1200), sample_rate=24000)
        stream.callback(out, 480, None, None)
        self.assertTrue(any(out))  # now playing smoothly
        speaker.flush()
        for _ in range(40):
            stream.callback(out, 480, None, None)
            if drained:
                break
        self.assertEqual(drained, [1])  # exactly once
        self.assertFalse(speaker.is_playing)
        self.assertEqual(speaker.underruns, 0)
        speaker.stop()


if __name__ == "__main__":
    unittest.main(verbosity=2)
