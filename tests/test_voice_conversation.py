"""Nova real voice conversation tests — headless, no network/mic/speaker.

Covers the audit root causes: 24 kHz Live output vs 16 kHz input,
WebSocket timeout killing the session, handshake leftover bytes,
listening before setupComplete, silent mic/speaker failures,
overlapping playback with no barge-in, Piper path/env lookup, and
the hands-free / push-to-talk controller flows. Everything is
mocked: fake WebSocket, fake Live session, fake mic/speaker queues,
fake sounddevice module.
"""

import array
import base64
import hashlib
import json
import os
import queue
import socket
import struct
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from nova import voice as voice_mod
from nova import voice_conversation as vc_mod
from nova.gemini_client import (AUDIO_INPUT_SAMPLE_RATE,
                                AUDIO_OUTPUT_SAMPLE_RATE, LIVE_WS_PATH,
                                GeminiError, LiveSession, WebSocketClient,
                                WebSocketTimeout, build_setup_message,
                                build_ws_frame)
from nova.voice import (INPUT_SAMPLE_RATE, OUTPUT_SAMPLE_RATE,
                        AudioUnavailable, MicSource, SpeakerSink,
                        StreamingSpeaker, convert_pcm16, downmix_pcm16,
                        find_piper_model, pcm_rms_level,
                        piper_model_for_gender, resample_pcm16,
                        upmix_pcm16)
from nova.voice_conversation import VoiceConversation


def pcm(value=1000, samples=320):
    return array.array("h", [value] * samples).tobytes()


def wait_for(predicate, timeout=3.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return predicate()


# ── PCM helpers ─────────────────────────────────────────────────────────────

class TestPcmHelpers(unittest.TestCase):
    def test_rates_are_separate(self):
        self.assertEqual(INPUT_SAMPLE_RATE, 16000)
        self.assertEqual(OUTPUT_SAMPLE_RATE, 24000)
        self.assertEqual(voice_mod.SAMPLE_RATE, 16000)
        self.assertEqual(AUDIO_INPUT_SAMPLE_RATE, 16000)
        self.assertEqual(AUDIO_OUTPUT_SAMPLE_RATE, 24000)

    def test_rms_level(self):
        self.assertEqual(pcm_rms_level(b""), 0.0)
        self.assertEqual(pcm_rms_level(pcm(0)), 0.0)
        self.assertAlmostEqual(pcm_rms_level(pcm(32767)), 1.0, places=3)
        self.assertAlmostEqual(pcm_rms_level(pcm(16384)), 0.5, places=3)
        self.assertEqual(pcm_rms_level(b"\x01"), 0.0)  # odd byte safe

    def test_resample_24k_to_16k_and_back(self):
        down = resample_pcm16(pcm(5000, 2400), 24000, 16000)
        self.assertEqual(len(down), 1600 * 2)
        up = resample_pcm16(pcm(5000, 1600), 16000, 24000)
        self.assertEqual(len(up), 2400 * 2)
        same = resample_pcm16(pcm(5000, 100), 16000, 16000)
        self.assertEqual(same, pcm(5000, 100))

    def test_resample_linear_interpolation_and_odd_byte(self):
        ramp = array.array("h", [0, 1000, 2000, 3000]).tobytes() + b"\xff"
        out = array.array("h")
        out.frombytes(resample_pcm16(ramp, 4000, 8000))
        self.assertEqual(len(out), 8)
        self.assertEqual(out[0], 0)
        self.assertEqual(out[1], 500)   # interpolated midpoint
        self.assertEqual(out[-1], 3000)

    def test_downmix_upmix_convert(self):
        stereo = array.array("h", [1000, 3000, -2000, 2000]).tobytes()
        mono = array.array("h")
        mono.frombytes(downmix_pcm16(stereo, 2))
        self.assertEqual(list(mono), [2000, 0])
        back = array.array("h")
        back.frombytes(upmix_pcm16(mono.tobytes(), 2))
        self.assertEqual(list(back), [2000, 2000, 0, 0])
        converted = convert_pcm16(pcm(1000, 960), 48000, 16000, 1, 1)
        self.assertEqual(len(converted), 320 * 2)


# ── Piper lookup ────────────────────────────────────────────────────────────

class TestPiperLookup(unittest.TestCase):
    def test_env_model_honoured_for_gender_lookup(self):
        with tempfile.TemporaryDirectory() as tmp:
            model = Path(tmp) / "custom-voice.onnx"
            model.write_bytes(b"fake")
            with mock.patch.dict(os.environ,
                                 {"NOVA_PIPER_MODEL": str(model)}):
                self.assertEqual(piper_model_for_gender("female"), model)
                self.assertEqual(piper_model_for_gender("male"), model)
                self.assertEqual(find_piper_model("anything"), model)

    def test_app_voices_folder_is_app_root(self):
        # nova/voice.py -> app root is one parent up; voices/ sits
        # beside run.py, not above the app folder.
        app_root = Path(voice_mod.__file__).resolve().parent.parent
        self.assertTrue((app_root / "run.py").exists())


# ── fake sounddevice ────────────────────────────────────────────────────────

class FakeSDStream:
    def __init__(self, module, kind, kwargs):
        self.module = module
        self.kind = kind
        self.kwargs = kwargs
        self.callback = kwargs.get("callback")
        self.started = False
        self.aborted = 0
        self.closed = False

    def start(self):
        if self.module.start_error is not None:
            raise self.module.start_error
        self.started = True

    def stop(self):
        self.started = False

    def abort(self):
        self.aborted += 1
        self.started = False

    def close(self):
        self.closed = True


class FakeSoundDevice:
    def __init__(self, input_rate=48000, input_channels=2,
                 output_rate=48000, output_channels=2,
                 start_error=None, open_error=None):
        self.input_rate = input_rate
        self.input_channels = input_channels
        self.output_rate = output_rate
        self.output_channels = output_channels
        self.start_error = start_error
        self.open_error = open_error
        self.input_streams = []
        self.output_streams = []

    def query_devices(self, *args, **kwargs):
        if kwargs.get("kind") == "input":
            return {"max_input_channels": self.input_channels,
                    "max_output_channels": 0,
                    "default_samplerate": float(self.input_rate)}
        return {"max_input_channels": 0,
                "max_output_channels": self.output_channels,
                "default_samplerate": float(self.output_rate)}

    def RawInputStream(self, **kwargs):
        if self.open_error is not None:
            # Only the preferred 16k mono format fails, like a real
            # 48k-stereo-only Windows device; native format works
            # unless open_error is the string "always".
            if self.open_error == "always" or kwargs["channels"] == 1:
                raise Exception("Invalid sample rate [PaErrorCode -9997]")
        stream = FakeSDStream(self, "input", kwargs)
        self.input_streams.append(stream)
        return stream

    def RawOutputStream(self, **kwargs):
        if self.open_error is not None:
            if self.open_error == "always" or kwargs["channels"] == 1:
                raise Exception("Invalid sample rate [PaErrorCode -9997]")
        stream = FakeSDStream(self, "output", kwargs)
        self.output_streams.append(stream)
        return stream


class TestMicSource(unittest.TestCase):
    def test_native_48k_stereo_converted_to_16k_mono(self):
        sd = FakeSoundDevice(open_error="preferred")
        levels = []
        mic = MicSource(on_level=levels.append, chunk_ms=20,
                        sounddevice_module=sd)
        mic.start()
        self.assertTrue(mic.is_running)
        self.assertEqual((mic.device_rate, mic.device_channels),
                         (48000, 2))
        stream = sd.input_streams[-1]
        stereo = array.array("h", [4000, 4000] * 960).tobytes()
        stream.callback(stereo, 960, None, None)
        chunk = mic.read(timeout=1.0)
        self.assertEqual(len(chunk), 320 * 2)  # 20 ms at 16 kHz mono
        self.assertTrue(levels and levels[-1] > 0.1)
        mic.stop()
        self.assertFalse(mic.is_running)
        mic.stop()  # idempotent

    def test_permission_error_raises_from_start(self):
        sd = FakeSoundDevice(
            start_error=Exception("Permission denied by OS"))
        mic = MicSource(sounddevice_module=sd)
        with self.assertRaises(AudioUnavailable) as ctx:
            mic.start()
        self.assertIn("permission", str(ctx.exception).lower())
        self.assertIn("Microphone", str(ctx.exception))

    def test_no_device_classified(self):
        sd = FakeSoundDevice(input_channels=0)
        mic = MicSource(sounddevice_module=sd)
        with self.assertRaises(AudioUnavailable) as ctx:
            mic.start()
        self.assertIn("microphone nahi mila", str(ctx.exception).lower())

    def test_missing_library_classified(self):
        with mock.patch.object(voice_mod, "_load_backends",
                               return_value=[]):
            mic = MicSource()
            with self.assertRaises(AudioUnavailable) as ctx:
                mic.start()
        self.assertIn("pip install sounddevice", str(ctx.exception))


class TestStreamingSpeaker(unittest.TestCase):
    def _speaker(self, sd=None, **kwargs):
        sd = sd or FakeSoundDevice()
        speaker = StreamingSpeaker(sounddevice_module=sd, **kwargs)
        speaker.start()
        return speaker, sd

    def test_queue_order_and_drained(self):
        drained = []
        levels = []
        speaker, sd = self._speaker(on_drained=lambda: drained.append(1),
                                    on_level=levels.append)
        stream = sd.output_streams[-1]
        # Device opened at preferred 24k mono in this fake.
        self.assertEqual((speaker.device_rate, speaker.device_channels),
                         (24000, 1))
        speaker.enqueue(pcm(1000, 480), sample_rate=24000)
        speaker.enqueue(pcm(2000, 480), sample_rate=24000)
        self.assertTrue(speaker.is_playing)
        self.assertAlmostEqual(speaker.queued_seconds, 0.04, places=3)
        # Pre-buffer hold: nothing plays until flush (end of turn)
        # or enough audio is buffered — no stutter starts.
        out = bytearray(960 * 2)
        stream.callback(out, 960, None, None)
        self.assertEqual(bytes(out), b"\x00" * (960 * 2))
        self.assertTrue(speaker.is_playing)
        self.assertEqual(drained, [])
        speaker.flush()
        stream.callback(out, 960, None, None)
        played = array.array("h")
        played.frombytes(bytes(out))
        # 5 ms fade-in at the very start (no click), then exact.
        self.assertLess(played[0], 1000)
        self.assertEqual(list(played[200:480]), [1000] * 280)
        self.assertEqual(list(played[480:]), [2000] * 480)
        self.assertFalse(speaker.is_playing)
        self.assertEqual(drained, [1])
        self.assertEqual(len(levels), 2)
        speaker.stop()

    def test_enqueue_converts_16k_to_device_rate(self):
        speaker, sd = self._speaker()
        speaker.enqueue(pcm(1000, 1600), sample_rate=16000)
        self.assertAlmostEqual(speaker.queued_seconds, 0.1, places=3)
        speaker.stop()

    def test_interrupt_clears_queue_and_aborts(self):
        speaker, sd = self._speaker()
        stream = sd.output_streams[-1]
        speaker.enqueue(pcm(1000, 24000), sample_rate=24000)
        self.assertTrue(speaker.is_playing)
        speaker.interrupt()
        self.assertFalse(speaker.is_playing)
        self.assertEqual(speaker.queued_seconds, 0.0)
        self.assertEqual(stream.aborted, 1)
        out = bytearray(480 * 2)
        stream.callback(out, 480, None, None)
        self.assertEqual(bytes(out), b"\x00" * 960)  # silence now
        speaker.stop()
        speaker.stop()  # idempotent

    def test_native_stereo_device(self):
        sd = FakeSoundDevice(open_error="preferred")
        speaker, sd = self._speaker(sd)
        self.assertEqual((speaker.device_rate, speaker.device_channels),
                         (48000, 2))
        speaker.enqueue(pcm(1000, 2400), sample_rate=24000)
        # 0.1 s at 48 kHz stereo.
        self.assertAlmostEqual(speaker.queued_seconds, 0.1, places=3)
        speaker.stop()

    def test_start_failure_raises_roman_urdu(self):
        sd = FakeSoundDevice(output_channels=0)
        speaker = StreamingSpeaker(sounddevice_module=sd)
        with self.assertRaises(AudioUnavailable) as ctx:
            speaker.start()
        self.assertIn("speaker nahi mila", str(ctx.exception).lower())

    def test_enqueue_before_start_raises(self):
        speaker = StreamingSpeaker(sounddevice_module=FakeSoundDevice())
        with self.assertRaises(AudioUnavailable):
            speaker.enqueue(pcm(100, 10), sample_rate=24000)


class TestSpeakerSinkLegacy(unittest.TestCase):
    def test_play_passes_sample_rate_and_blocks(self):
        calls = {}

        class FakeStreaming:
            def __init__(self, sample_rate=None, on_error=None):
                calls["rate"] = sample_rate
                self.backend = "fake"

            def start(self):
                calls["started"] = True

            def enqueue(self, data, sample_rate=None):
                calls["enqueue"] = (len(data), sample_rate)

            def wait_drained(self):
                calls["waited"] = True
                return True

            def stop(self):
                calls["stopped"] = True

            def interrupt(self):
                calls["interrupted"] = True

        with mock.patch.object(voice_mod, "StreamingSpeaker",
                               FakeStreaming):
            sink = SpeakerSink()
            sink.play(pcm(100, 240), sample_rate=24000)
            sink.interrupt()  # no active speaker: no-op, no crash
        self.assertEqual(calls["rate"], 24000)
        self.assertEqual(calls["enqueue"], (480, 24000))
        self.assertTrue(calls["waited"] and calls["stopped"])


# ── WebSocket client ────────────────────────────────────────────────────────

class FakeSocket:
    """Scripted socket: handshake reply built from the client key."""

    def __init__(self, leftover=b"", status=b"101 Switching Protocols",
                 body=b"", extra_chunks=()):
        self.leftover = leftover
        self.status = status
        self.body = body
        self.chunks = list(extra_chunks)
        self.sent = bytearray()
        self.closed = False
        self._handshake_sent = False

    def settimeout(self, _timeout):
        pass

    def sendall(self, data):
        self.sent.extend(data)

    def recv(self, _size):
        if not self._handshake_sent:
            self._handshake_sent = True
            request = bytes(self.sent).decode("ascii", "replace")
            key = ""
            for line in request.split("\r\n"):
                if line.lower().startswith("sec-websocket-key:"):
                    key = line.split(":", 1)[1].strip()
            accept = base64.b64encode(hashlib.sha1(
                (key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11")
                .encode("ascii")).digest()).decode("ascii")
            head = (b"HTTP/1.1 " + self.status + b"\r\n"
                    b"Upgrade: websocket\r\n"
                    b"Sec-WebSocket-Accept: " + accept.encode() + b"\r\n"
                    b"Content-Length: " + str(len(self.body)).encode()
                    + b"\r\n\r\n")
            return head + self.body + self.leftover
        if self.chunks:
            chunk = self.chunks.pop(0)
            if isinstance(chunk, BaseException):
                raise chunk
            return chunk
        raise socket.timeout("timed out")

    def close(self):
        self.closed = True


def ws_with_fake(fake):
    return WebSocketClient(
        "example.test", "/ws?key=SECRETKEY123",
        socket_factory=lambda host, port, timeout: fake)


class TestWebSocketClient(unittest.TestCase):
    def test_handshake_leftover_bytes_preserved(self):
        frame = build_ws_frame(0x1, b'{"setupComplete":{}}',
                               masked=False)
        fake = FakeSocket(leftover=frame)
        ws = ws_with_fake(fake)
        ws.connect()
        self.assertEqual(ws.recv_text(timeout=0.1),
                         '{"setupComplete":{}}')
        ws.close()

    def test_handshake_failure_detail_without_key(self):
        fake = FakeSocket(status=b"403 Forbidden",
                          body=b'{"error":"API key not valid"}')
        ws = ws_with_fake(fake)
        with self.assertRaises(GeminiError) as ctx:
            ws.connect()
        message = str(ctx.exception)
        self.assertIn("403", message)
        self.assertIn("API key not valid", message)
        self.assertNotIn("SECRETKEY123", message)

    def test_recv_timeout_is_not_close(self):
        frame = build_ws_frame(0x1, b"hello", masked=False)
        fake = FakeSocket(extra_chunks=[socket.timeout("t"), frame])
        ws = ws_with_fake(fake)
        ws.connect()
        with self.assertRaises(WebSocketTimeout):
            ws.recv_text(timeout=0.1)
        self.assertFalse(ws.is_closed)
        self.assertEqual(ws.recv_text(timeout=0.1), "hello")
        ws.close()

    def test_close_code_and_reason_captured(self):
        payload = struct.pack(">H", 1008) + b"policy violation"
        fake = FakeSocket(
            extra_chunks=[build_ws_frame(0x8, payload, masked=False)])
        ws = ws_with_fake(fake)
        ws.connect()
        self.assertIsNone(ws.recv_text(timeout=0.1))
        self.assertEqual(ws.close_code, 1008)
        self.assertEqual(ws.close_reason, "policy violation")
        ws.close()
        ws.close()  # idempotent

    def test_concurrent_sends_do_not_interleave(self):
        fake = FakeSocket()
        ws = ws_with_fake(fake)
        ws.connect()
        fake.sent.clear()

        def send_many(tag):
            for i in range(30):
                ws.send_text(f"{tag}-{i}-" + "x" * 200)

        threads = [threading.Thread(target=send_many, args=(t,))
                   for t in "abcd"]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        # Parse the byte stream frame by frame (unmasking client
        # frames): every frame must be one whole message.
        buf = bytes(fake.sent)
        count = 0
        while buf:
            self.assertEqual(buf[0] & 0x0F, 0x1)
            length = buf[1] & 0x7F
            pos = 2
            if length == 126:
                length = struct.unpack(">H", buf[2:4])[0]
                pos = 4
            mask = buf[pos:pos + 4]
            pos += 4
            payload = bytes(b ^ mask[i % 4]
                            for i, b in enumerate(buf[pos:pos + length]))
            self.assertRegex(payload.decode(), r"^[abcd]-\d+-x{200}$")
            buf = buf[pos + length:]
            count += 1
        self.assertEqual(count, 120)
        ws.close()


# ── LiveSession with a fake WebSocket ───────────────────────────────────────

class FakeWS:
    def __init__(self, messages=(), connect_error=None):
        self.messages = queue.Queue()
        for message in messages:
            self.messages.put(message)
        self.connect_error = connect_error
        self.sent = []
        self.is_closed = False
        self.close_code = None
        self.close_reason = ""
        self._lock = threading.Lock()

    def connect(self):
        if self.connect_error is not None:
            raise self.connect_error

    def send_json(self, obj):
        with self._lock:
            self.sent.append(obj)

    def recv_text(self, timeout=None):
        try:
            message = self.messages.get(timeout=0.05)
        except queue.Empty:
            raise WebSocketTimeout("timed out")
        if message is None:  # close sentinel
            self.is_closed = True
            return None
        return message if isinstance(message, str) else json.dumps(message)

    def push(self, message):
        self.messages.put(message)

    def push_close(self, code=1006, reason="connection lost"):
        self.close_code = code
        self.close_reason = reason
        self.messages.put(None)

    def close(self):
        self.is_closed = True


def make_live(fake_ws, **kwargs):
    session = LiveSession("test-key-123",
                          ws_factory=lambda host, path: fake_ws,
                          **kwargs)
    events = {"states": [], "errors": [], "audio": [],
              "transcripts": [], "texts": []}
    session.on_state = events["states"].append
    session.on_error = events["errors"].append
    session.on_audio = lambda data, rate: events["audio"].append(
        (data, rate))
    session.on_transcript = lambda text, who, final: \
        events["transcripts"].append((text, who, final))
    session.on_text = events["texts"].append
    return session, events


class TestLiveSetup(unittest.TestCase):
    def test_setup_message_contents_and_v1beta(self):
        self.assertIn("v1beta", LIVE_WS_PATH)
        msg = build_setup_message("gemini-3.1-flash-live-preview",
                                  "Be warm.", "Aoede")
        setup = msg["setup"]
        self.assertEqual(
            setup["generationConfig"]["speechConfig"]["voiceConfig"]
            ["prebuiltVoiceConfig"]["voiceName"], "Aoede")
        self.assertIn("inputAudioTranscription", setup)
        self.assertIn("outputAudioTranscription", setup)
        realtime = setup["realtimeInputConfig"]
        self.assertFalse(
            realtime["automaticActivityDetection"]["disabled"])
        self.assertEqual(realtime["activityHandling"],
                         "START_OF_ACTIVITY_INTERRUPTS")
        self.assertEqual(realtime["turnCoverage"],
                         "TURN_INCLUDES_ONLY_ACTIVITY")

    def test_listening_only_after_setup_complete(self):
        # A message arriving during setup is buffered and handled
        # after setupComplete, in order.
        fake = FakeWS([
            {"serverContent": {"outputTranscription": {"text": "Salam"}}},
            {"setupComplete": {}},
        ])
        session, events = make_live(fake)
        self.assertEqual(events["states"], [])
        session.start(timeout=2)
        self.assertTrue(session.is_connected)
        self.assertTrue(session.is_setup_complete)
        self.assertEqual(events["states"][0], "listening")
        self.assertTrue(wait_for(lambda: events["transcripts"]))
        self.assertEqual(events["transcripts"][0],
                         ("Salam", "model", False))
        # Setup was the first thing sent.
        self.assertIn("setup", fake.sent[0])
        session.stop()
        session.stop()  # idempotent
        self.assertEqual(events["errors"], [])

    def test_setup_timeout(self):
        fake = FakeWS()
        session, events = make_live(fake)
        with self.assertRaises(GeminiError) as ctx:
            session.start(timeout=0.3)
        self.assertIn("timeout", str(ctx.exception).lower())
        self.assertNotIn("listening", events["states"])
        self.assertFalse(session.is_connected)

    def test_no_key_classified(self):
        session = LiveSession("")
        with self.assertRaises(GeminiError) as ctx:
            session.start()
        self.assertIn("API key nahi hai", str(ctx.exception))

    def test_error_classification(self):
        cases = [
            (GeminiError("WebSocket handshake failed: HTTP/1.1 403 "
                         "Forbidden API key not valid"),
             "key ghalat"),
            (GeminiError("HTTP 404 model not found"),
             "model is key par available nahi"),
            (GeminiError("HTTP 429 RESOURCE_EXHAUSTED quota"),
             "quota"),
            (OSError("getaddrinfo failed"),
             "Internet connection"),
        ]
        for error, expected in cases:
            with self.subTest(expected=expected):
                fake = FakeWS(connect_error=error)
                session, _events = make_live(fake)
                with self.assertRaises(GeminiError) as ctx:
                    session.start(timeout=2)
                self.assertIn(expected, str(ctx.exception))
                self.assertNotIn("test-key-123", str(ctx.exception))

    def test_setup_rejected_error_message(self):
        fake = FakeWS([{"error": {"code": 400, "status": "INVALID_ARGUMENT",
                                  "message": "setup rejected"}}])
        session, events = make_live(fake)
        with self.assertRaises(GeminiError):
            session.start(timeout=2)
        self.assertNotIn("listening", events["states"])


class TestLiveMessaging(unittest.TestCase):
    def setUp(self):
        self.fake = FakeWS([{"setupComplete": {}}])
        self.session, self.events = make_live(self.fake)
        self.session.start(timeout=2)
        self.fake.sent.clear()

    def tearDown(self):
        self.session.stop()

    def test_send_audio_text_activity_stream_end(self):
        self.session.send_audio(pcm(100, 320))
        self.session.send_text("Salam Nova")
        self.session.send_activity_start()
        self.session.send_activity_end()
        self.session.send_audio_stream_end()
        sent = self.fake.sent
        audio = sent[0]["realtimeInput"]["audio"]
        self.assertEqual(audio["mimeType"], "audio/pcm;rate=16000")
        self.assertEqual(base64.b64decode(audio["data"]), pcm(100, 320))
        self.assertEqual(sent[1], {"realtimeInput": {"text": "Salam Nova"}})
        self.assertEqual(sent[2], {"realtimeInput": {"activityStart": {}}})
        self.assertEqual(sent[3], {"realtimeInput": {"activityEnd": {}}})
        self.assertEqual(sent[4],
                         {"realtimeInput": {"audioStreamEnd": True}})

    def test_send_before_setup_raises(self):
        session, _ = make_live(FakeWS())
        with self.assertRaises(GeminiError):
            session.send_audio(pcm(1, 10))
        with self.assertRaises(GeminiError):
            session.send_text("hi")

    def test_receive_audio_at_24k_and_text(self):
        data = pcm(2000, 480)
        self.fake.push({"serverContent": {"modelTurn": {"parts": [
            {"inlineData": {"mimeType": "audio/pcm;rate=24000",
                            "data": base64.b64encode(data).decode()}},
            {"text": "Salam!"}]}}})
        self.assertTrue(wait_for(lambda: self.events["audio"]))
        self.assertEqual(self.events["audio"][0], (data, 24000))
        self.assertEqual(self.events["texts"], ["Salam!"])
        self.assertIn("speaking", self.events["states"])

    def test_transcript_aggregation_partial_and_final(self):
        self.fake.push({"serverContent": {
            "inputTranscription": {"text": "Salam "}}})
        self.fake.push({"serverContent": {
            "inputTranscription": {"text": "Nova"},
            "outputTranscription": {"text": "Wa alaikum "}}})
        self.fake.push({"serverContent": {
            "outputTranscription": {"text": "salam"},
            "generationComplete": True}})
        self.fake.push({"serverContent": {"turnComplete": True}})
        self.assertTrue(wait_for(
            lambda: ("Salam Nova", "user", True)
            in self.events["transcripts"]))
        transcripts = self.events["transcripts"]
        self.assertIn(("Salam ", "user", False), transcripts)
        self.assertIn(("Salam Nova", "user", False), transcripts)
        self.assertIn(("Wa alaikum salam", "model", True), transcripts)

    def test_interrupted_false_ignored_true_handled(self):
        self.fake.push({"serverContent": {"interrupted": False}})
        time.sleep(0.2)
        self.assertNotIn("interrupted", self.events["states"])
        self.fake.push({"serverContent": {"interrupted": True}})
        self.assertTrue(wait_for(
            lambda: "interrupted" in self.events["states"]))

    def test_tool_call_answered_with_error(self):
        self.fake.push({"toolCall": {"functionCalls": [
            {"id": "call-1", "name": "do_thing", "args": {}}]}})
        self.assertTrue(wait_for(lambda: any(
            "toolResponse" in item for item in self.fake.sent)))
        response = [item for item in self.fake.sent
                    if "toolResponse" in item][0]
        function_response = response["toolResponse"]["functionResponses"][0]
        self.assertEqual(function_response["id"], "call-1")
        self.assertIn("error", function_response["response"])

    def test_session_resumption_handle_stored(self):
        self.fake.push({"sessionResumptionUpdate": {
            "newHandle": "handle-abc", "resumable": True}})
        self.assertTrue(wait_for(
            lambda: self.session.resumption_handle == "handle-abc"))

    def test_silence_timeout_does_not_kill_session(self):
        time.sleep(0.4)  # many recv timeouts in the fake
        self.assertTrue(self.session.is_connected)
        self.assertEqual(self.events["errors"], [])


class TestLiveFailurePaths(unittest.TestCase):
    def _started(self):
        fake = FakeWS([{"setupComplete": {}}])
        session, events = make_live(fake)
        session.start(timeout=2)
        return fake, session, events

    def test_go_away_reports_once_and_closes(self):
        fake, session, events = self._started()
        fake.push({"goAway": {"timeLeft": "5s"}})
        self.assertTrue(wait_for(lambda: events["errors"]))
        self.assertIn("band kar raha hai", events["errors"][0])
        self.assertIn("error", events["states"])
        self.assertIn("closed", events["states"])
        self.assertFalse(session.is_connected)
        session.stop()
        self.assertEqual(len(events["errors"]), 1)

    def test_server_error_reports_once(self):
        fake, session, events = self._started()
        fake.push({"error": {"code": 429, "message": "quota exceeded"}})
        self.assertTrue(wait_for(lambda: events["errors"]))
        self.assertIn("quota", events["errors"][0])
        session.stop()
        self.assertEqual(len(events["errors"]), 1)

    def test_unexpected_close_reports_code_reason(self):
        fake, session, events = self._started()
        fake.push_close(code=1011, reason="internal error")
        self.assertTrue(wait_for(lambda: events["errors"]))
        self.assertIn("1011", events["errors"][0])
        self.assertIn("internal error", events["errors"][0])
        session.stop()
        self.assertEqual(len(events["errors"]), 1)

    def test_expected_stop_suppresses_error(self):
        fake, session, events = self._started()
        session.stop()
        time.sleep(0.2)
        self.assertEqual(events["errors"], [])
        self.assertEqual(events["states"][-1], "closed")


# ── VoiceConversation controller ────────────────────────────────────────────

class FakeMic:
    def __init__(self, on_error=None, start_error=None):
        self.on_error = on_error
        self.start_error = start_error
        self.chunks = queue.Queue()
        self.started = False
        self.stopped = False

    def start(self):
        if self.start_error is not None:
            raise self.start_error
        self.started = True

    def read(self, timeout=0.1):
        try:
            return self.chunks.get(timeout=timeout)
        except queue.Empty:
            return None

    def feed(self, chunk, count=1):
        for _ in range(count):
            self.chunks.put(chunk)

    def stop(self):
        self.stopped = True
        self.started = False

    @property
    def is_running(self):
        return self.started


class FakeSpeaker:
    def __init__(self, sample_rate=24000, on_error=None, on_drained=None):
        self.sample_rate = sample_rate
        self.on_error = on_error
        self.on_drained = on_drained
        self.enqueued = []
        self.interrupts = 0
        self.started = False
        self.stopped = False
        self._playing = False

    def start(self):
        self.started = True

    def enqueue(self, data, sample_rate=None):
        self.enqueued.append((data, sample_rate))
        self._playing = True

    def interrupt(self):
        self.interrupts += 1
        self._playing = False

    def drain(self):
        self._playing = False
        if self.on_drained is not None:
            self.on_drained()

    def stop(self):
        self.stopped = True
        self._playing = False

    @property
    def is_playing(self):
        return self._playing

    @property
    def queued_seconds(self):
        return 0.5 if self._playing else 0.0


class FakeLive:
    def __init__(self, api_key, system_instruction="", voice_name="Aoede",
                 start_error=None):
        self.api_key = api_key
        self.start_error = start_error
        self.sent_audio = []
        self.sent_texts = []
        self.stream_ends = 0
        self.started = False
        self.stopped = False
        self.on_audio = self.on_text = self.on_transcript = None
        self.on_state = self.on_error = None
        self.on_turn_complete = self.on_generation_complete = None
        self.on_interrupted = None

    def start(self, timeout=15):
        if self.start_error is not None:
            raise self.start_error
        self.started = True
        if self.on_state is not None:
            self.on_state("listening")

    def send_audio(self, chunk):
        self.sent_audio.append(chunk)

    def send_text(self, text):
        self.sent_texts.append(text)

    def send_audio_stream_end(self):
        self.stream_ends += 1

    def stop(self):
        self.stopped = True

    @property
    def is_connected(self):
        return self.started and not self.stopped

    @property
    def is_setup_complete(self):
        return self.started

    # server-side helpers
    def emit_audio(self, data=None, rate=24000):
        self.on_audio(data or pcm(3000, 480), rate)

    def complete_turn(self):
        if self.on_turn_complete is not None:
            self.on_turn_complete()
        self.on_state("listening")


def make_convo(mode="hands_free", mic=None, speaker=None, live=None,
               **kwargs):
    mic = mic or FakeMic()
    speaker = speaker or FakeSpeaker()
    live = live or FakeLive("key")
    convo = VoiceConversation(
        "key", mode=mode,
        mic_factory=lambda on_error=None: _wire_mic(mic, on_error),
        speaker_factory=lambda sample_rate=24000, on_error=None,
        on_drained=None: _wire_speaker(speaker, on_error, on_drained),
        live_factory=lambda api_key, system_instruction="",
        voice_name="Aoede": live,
        **kwargs)
    events = {"states": [], "errors": [], "levels": [],
              "transcripts": [], "texts": []}
    convo.on_state = events["states"].append
    convo.on_error = events["errors"].append
    convo.on_level = lambda level, source: events["levels"].append(
        (level, source))
    convo.on_transcript = lambda text, who, final: \
        events["transcripts"].append((text, who, final))
    convo.on_text = events["texts"].append
    return convo, mic, speaker, live, events


def _wire_mic(mic, on_error):
    mic.on_error = on_error
    return mic


def _wire_speaker(speaker, on_error, on_drained):
    speaker.on_error = on_error
    speaker.on_drained = on_drained
    return speaker


LOUD = pcm(12000, 320)    # RMS ~0.37, above barge threshold
SPEECH = pcm(2000, 320)   # RMS ~0.06, speech but not barge-loud
SILENCE = pcm(10, 320)


class TestControllerHandsFree(unittest.TestCase):
    def test_start_listening_mic_streams_model_speaks_drains(self):
        convo, mic, speaker, live, events = make_convo()
        convo.start()
        self.assertTrue(convo.is_active)
        self.assertEqual(convo.state, "listening")
        self.assertEqual(events["states"], ["connecting", "listening"])

        mic.feed(SPEECH, 3)
        self.assertTrue(wait_for(lambda: len(live.sent_audio) == 3))
        self.assertTrue(any(source == "mic"
                            for _level, source in events["levels"]))

        live.emit_audio()
        self.assertEqual(convo.state, "speaking")
        self.assertEqual(speaker.enqueued[0][1], 24000)
        self.assertTrue(any(source == "model"
                            for _level, source in events["levels"]))

        live.complete_turn()
        # Playback still queued: stay speaking until drained.
        self.assertEqual(convo.state, "speaking")
        speaker.drain()
        self.assertEqual(convo.state, "listening")

        convo.stop()
        self.assertFalse(convo.is_active)
        self.assertEqual(convo.state, "idle")
        self.assertTrue(mic.stopped and speaker.stopped and live.stopped)
        convo.stop()  # idempotent

    def test_speech_then_silence_enters_thinking(self):
        convo, mic, speaker, live, events = make_convo()
        with mock.patch.object(vc_mod, "SILENCE_SECONDS", 0.15):
            convo.start()
            mic.feed(SPEECH, 8)  # enough to count as speech
            self.assertTrue(wait_for(lambda: len(live.sent_audio) >= 8))
            mic.feed(SILENCE, 30)
            self.assertTrue(wait_for(lambda: convo.state == "thinking"))
            live.emit_audio()
            self.assertEqual(convo.state, "speaking")
            convo.stop()

    def test_barge_in_threshold_and_flush(self):
        convo, mic, speaker, live, events = make_convo()
        convo.start()
        live.emit_audio()
        self.assertEqual(convo.state, "speaking")
        sent_before = len(live.sent_audio)

        # Quiet/moderate mic audio while Nova speaks: suppressed.
        mic.feed(SPEECH, 6)
        time.sleep(0.3)
        self.assertEqual(len(live.sent_audio), sent_before)
        self.assertEqual(speaker.interrupts, 0)
        self.assertEqual(convo.state, "speaking")

        # Sustained loud speech barges in: playback interrupted,
        # buffered mic audio flushed, then streaming resumes.
        mic.feed(LOUD, 6)
        self.assertTrue(wait_for(lambda: speaker.interrupts >= 1))
        self.assertTrue(wait_for(
            lambda: len(live.sent_audio) > sent_before))
        self.assertEqual(convo.state, "listening")
        mic.feed(SPEECH, 2)
        self.assertTrue(wait_for(
            lambda: live.sent_audio[-1] == SPEECH))
        convo.stop()

    def test_server_interrupted_clears_playback(self):
        convo, mic, speaker, live, events = make_convo()
        convo.start()
        live.emit_audio()
        self.assertEqual(convo.state, "speaking")
        live.on_interrupted()
        self.assertEqual(speaker.interrupts, 1)
        self.assertEqual(convo.state, "listening")
        convo.stop()

    def test_send_text_and_interrupt(self):
        convo, mic, speaker, live, events = make_convo()
        self.assertFalse(convo.send_text("too early"))
        convo.start()
        self.assertTrue(convo.send_text("Salam Nova"))
        self.assertEqual(live.sent_texts, ["Salam Nova"])
        self.assertEqual(convo.state, "thinking")
        live.emit_audio()
        self.assertEqual(convo.state, "speaking")
        convo.interrupt()
        self.assertEqual(speaker.interrupts, 2)  # send_text + interrupt
        self.assertEqual(convo.state, "listening")
        self.assertTrue(convo.is_active)  # session survives interrupt
        convo.stop()


class TestControllerPtt(unittest.TestCase):
    def test_ptt_gate_press_interrupt_release_thinking(self):
        convo, mic, speaker, live, events = make_convo(mode="ptt")
        convo.start()
        # Gated off until pressed.
        mic.feed(SPEECH, 4)
        time.sleep(0.3)
        self.assertEqual(live.sent_audio, [])

        live.emit_audio()
        self.assertEqual(convo.state, "speaking")
        convo.set_ptt_pressed(True)
        self.assertEqual(speaker.interrupts, 1)  # barge-in on press
        self.assertEqual(convo.state, "listening")
        mic.feed(SPEECH, 8)
        self.assertTrue(wait_for(lambda: len(live.sent_audio) == 8))
        convo.set_ptt_pressed(False)
        self.assertEqual(live.stream_ends, 1)
        self.assertEqual(convo.state, "thinking")
        convo.stop()

    def test_ptt_release_without_speech_back_to_listening(self):
        convo, mic, speaker, live, events = make_convo(mode="ptt")
        convo.start()
        convo.set_ptt_pressed(True)
        mic.feed(SILENCE, 4)
        self.assertTrue(wait_for(lambda: len(live.sent_audio) == 4))
        convo.set_ptt_pressed(False)
        self.assertEqual(live.stream_ends, 1)
        self.assertEqual(convo.state, "listening")
        convo.stop()

    def test_set_mode_live(self):
        convo, mic, speaker, live, events = make_convo()
        convo.start()
        convo.set_mode("ptt")
        self.assertEqual(convo.mode, "ptt")
        mic.feed(SPEECH, 3)
        time.sleep(0.3)
        self.assertEqual(live.sent_audio, [])
        convo.set_mode("hands_free")
        mic.feed(SPEECH, 3)
        self.assertTrue(wait_for(lambda: len(live.sent_audio) == 3))
        with self.assertRaises(ValueError):
            convo.set_mode("shout")
        convo.stop()


class TestControllerErrors(unittest.TestCase):
    def test_start_failure_cleans_up_fully(self):
        live = FakeLive("key", start_error=GeminiError(
            "Gemini API key ghalat hai"))
        convo, mic, speaker, live, events = make_convo(live=live)
        with self.assertRaises(GeminiError):
            convo.start()
        self.assertFalse(convo.is_active)
        self.assertEqual(convo.state, "idle")
        self.assertTrue(mic.stopped and speaker.stopped)

    def test_mic_start_failure_cleans_speaker(self):
        mic = FakeMic(start_error=AudioUnavailable(
            "Microphone ki permission nahi mili"))
        convo, mic, speaker, live, events = make_convo(mic=mic)
        with self.assertRaises(AudioUnavailable):
            convo.start()
        self.assertTrue(speaker.stopped)
        self.assertFalse(live.started)
        self.assertEqual(convo.state, "idle")

    def test_live_error_cleanup_never_stuck_thinking(self):
        convo, mic, speaker, live, events = make_convo()
        convo.start()
        convo.send_text("Salam")
        self.assertEqual(convo.state, "thinking")
        live.on_error("Gemini Live connection band ho gaya")
        self.assertEqual(events["errors"],
                         ["Gemini Live connection band ho gaya"])
        self.assertIn("error", events["states"])
        self.assertEqual(convo.state, "idle")
        self.assertFalse(convo.is_active)
        self.assertTrue(mic.stopped and speaker.stopped and live.stopped)
        # A second error is not reported again.
        live.on_error("again")
        self.assertEqual(len(events["errors"]), 1)

    def test_device_error_cleanup(self):
        convo, mic, speaker, live, events = make_convo()
        convo.start()
        mic.on_error("Microphone band ho gaya")
        self.assertEqual(events["errors"], ["Microphone band ho gaya"])
        self.assertEqual(convo.state, "idle")
        self.assertFalse(convo.is_active)

    def test_restart_after_stop(self):
        convo, mic, speaker, live, events = make_convo()
        convo.start()
        convo.stop()
        convo.start()
        self.assertTrue(convo.is_active)
        self.assertEqual(convo.state, "listening")
        convo.stop()

    def test_stop_during_connecting_start(self):
        release = threading.Event()

        class SlowLive(FakeLive):
            def start(self, timeout=15):
                release.wait(timeout=5)
                super().start(timeout)

        live = SlowLive("key")
        convo, mic, speaker, live, events = make_convo(live=live)
        outcome = {}

        def run_start():
            try:
                convo.start()
                outcome["result"] = "started"
            except Exception as exc:  # noqa: BLE001 - test capture
                outcome["result"] = str(exc)

        thread = threading.Thread(target=run_start)
        thread.start()
        self.assertTrue(wait_for(lambda: convo.state == "connecting"))
        convo.stop()  # must not hang behind the blocking start
        release.set()
        thread.join(timeout=5)
        self.assertFalse(thread.is_alive())
        self.assertIn("rok diya gaya", outcome.get("result", ""))
        self.assertFalse(convo.is_active)
        self.assertEqual(convo.state, "idle")

    def test_no_key_raises_before_devices(self):
        convo, mic, speaker, live, events = make_convo()
        convo.api_key = ""
        with self.assertRaises(GeminiError) as ctx:
            convo.start()
        self.assertIn("API key nahi hai", str(ctx.exception))
        self.assertFalse(speaker.started)


if __name__ == "__main__":
    unittest.main()
