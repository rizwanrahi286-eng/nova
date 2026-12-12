"""Nova — voice input/output interfaces.

Nova's voice is synthetic; the plan says so plainly, never claims a
human voice. Two optional local TTS engines, both detected at runtime:

    Piper   (ur_PK-aegis_female-medium default) — Roman Urdu / Urdu
    Kokoro  (af_heart)                          — English

Real voice conversation (nova.voice_conversation) uses Gemini Live:
mic audio goes UP at 16 kHz 16-bit mono PCM and model audio comes
DOWN at 24 kHz 16-bit mono PCM. Those two rates are different —
treating the 24 kHz reply as 16 kHz was the root cause of the slow,
deep, broken playback. INPUT_SAMPLE_RATE / OUTPUT_SAMPLE_RATE keep
them separate everywhere; SAMPLE_RATE stays as the input alias.

Mic capture and speaker playback use sounddevice (primary) or PyAudio
(fallback), both optional at import time. Devices whose native format
is e.g. 48 kHz stereo (common on Windows) are opened at their native
format and converted in stdlib code — no numpy needed for raw
capture/playback. Every failure raises AudioUnavailable with a plain
Roman Urdu message naming the actual problem (permission, no device,
busy, unsupported format, missing library) instead of dying silently
in a capture thread.
"""

from __future__ import annotations

import array
import math
import os
import queue
import shutil
import subprocess
import threading
import time
import wave
from collections import deque
from pathlib import Path

INPUT_SAMPLE_RATE = 16000   # mic -> Gemini Live
OUTPUT_SAMPLE_RATE = 24000  # Gemini Live -> speaker
SAMPLE_RATE = INPUT_SAMPLE_RATE  # legacy alias (input rate)
CHANNELS = 1
SAMPLE_WIDTH = 2  # 16-bit

# The voice (Stonic spec): Piper ur_PK-fasih-medium (male) /
# ur_PK-aegis_female-medium (female) for Roman Urdu / Urdu, Kokoro
# af_heart for English, speed 1.0x, voice "auto" (language decides).
# DEFAULT IS FEMALE (2026-12-07, Muhammad's order): Nova sounds
# like Stonic's woman — warm, natural, emotional, never flat.
# The Gemini Live voice is Aoede by default (Puck/Charon are male).
# NOTE: the female file name uses an UNDERSCORE (aegis_female).
PIPER_VOICE = "ur_PK-fasih-medium"
PIPER_VOICE_FEMALE = "ur_PK-aegis_female-medium"
PIPER_VOICES = {"male": PIPER_VOICE, "female": PIPER_VOICE_FEMALE}
DEFAULT_VOICE_GENDER = "female"
KOKORO_VOICE = "af_heart"
LIVE_VOICES = {"Aoede": "female", "Puck": "male", "Charon": "male"}
DEFAULT_LIVE_VOICE = "Aoede"


# ── PCM helpers (stdlib only) ──────────────────────────────────────────────

def _pcm_samples(pcm: bytes) -> array.array:
    """int16 samples from PCM bytes; a trailing odd byte is dropped."""
    if not pcm or len(pcm) < 2:
        return array.array("h")
    samples = array.array("h")
    samples.frombytes(bytes(pcm[:len(pcm) - (len(pcm) % 2)]))
    return samples


def pcm_rms_level(pcm: bytes) -> float:
    """Normalised RMS level of 16-bit PCM, 0.0 (silence) .. ~1.0."""
    samples = _pcm_samples(pcm)
    if not samples:
        return 0.0
    rms = math.sqrt(sum(v * v for v in samples) / len(samples))
    return max(0.0, min(1.0, rms / 32768.0))


def resample_pcm16(pcm: bytes, from_rate: int, to_rate: int) -> bytes:
    """Linear-interpolation resample of mono 16-bit PCM.

    Odd trailing bytes are ignored; empty input stays empty; equal
    rates return the (even-trimmed) input unchanged."""
    if not pcm:
        return b""
    from_rate = int(from_rate)
    to_rate = int(to_rate)
    if from_rate <= 0 or to_rate <= 0:
        raise ValueError("sample rates must be positive")
    samples = _pcm_samples(pcm)
    if not samples:
        return b""
    if from_rate == to_rate:
        return samples.tobytes()
    out_len = max(1, int(round(len(samples) * to_rate / from_rate)))
    out = array.array("h", bytes(2 * out_len))
    ratio = from_rate / to_rate
    last = len(samples) - 1
    for i in range(out_len):
        pos = i * ratio
        idx = int(pos)
        if idx >= last:
            out[i] = samples[last]
        else:
            frac = pos - idx
            value = samples[idx] * (1.0 - frac) + samples[idx + 1] * frac
            out[i] = max(-32768, min(32767, int(round(value))))
    return out.tobytes()


def downmix_pcm16(pcm: bytes, channels: int) -> bytes:
    """Interleaved multi-channel 16-bit PCM -> mono (channel average)."""
    channels = int(channels or 1)
    samples = _pcm_samples(pcm)
    if channels <= 1 or not samples:
        return samples.tobytes()
    frames = len(samples) // channels
    out = array.array("h", bytes(2 * frames))
    for f in range(frames):
        base = f * channels
        out[f] = int(sum(samples[base:base + channels]) / channels)
    return out.tobytes()


def upmix_pcm16(pcm: bytes, channels: int) -> bytes:
    """Mono 16-bit PCM -> interleaved multi-channel (same signal)."""
    channels = int(channels or 1)
    samples = _pcm_samples(pcm)
    if channels <= 1 or not samples:
        return samples.tobytes()
    out = array.array("h", bytes(2 * len(samples) * channels))
    for i, value in enumerate(samples):
        base = i * channels
        for c in range(channels):
            out[base + c] = value
    return out.tobytes()


def convert_pcm16(pcm: bytes, from_rate: int, to_rate: int,
                  from_channels: int = 1, to_channels: int = 1) -> bytes:
    """Mono-mix, resample, then up-mix — the full device conversion."""
    mono = downmix_pcm16(pcm, from_channels)
    resampled = resample_pcm16(mono, from_rate, to_rate)
    return upmix_pcm16(resampled, to_channels)


# ── Piper model lookup ─────────────────────────────────────────────────────

def _piper_name_variants(name: str) -> tuple[str, ...]:
    """Filename variants for a Piper voice: the real file is
    ur_PK-aegis_female-medium.onnx (underscore), but the old
    hyphen spelling circulated too — accept both."""
    variants = [f"{name}.onnx"]
    if "aegis-female" in name:
        variants.append(f"{name.replace('aegis-female', 'aegis_female')}.onnx")
    elif "aegis_female" in name:
        variants.append(f"{name.replace('aegis_female', 'aegis-female')}.onnx")
    return tuple(dict.fromkeys(variants))


def find_piper_model(name: str | None = None,
                     roots: list | None = None) -> Path | None:
    """Find the Piper voice model file, if the user installed one.

    Search order: NOVA_PIPER_MODEL env var (an explicit override —
    honoured for every lookup, including gender-specific ones; the
    old code ignored it whenever a name was passed), then the app's
    own voices/ folder (next to run.py — the old code looked one
    parent too high, above the app folder), then the usual per-user
    voice folders. `roots` overrides the folders (tests only) and
    skips the env var so tests stay hermetic."""
    if roots is None:
        env = os.environ.get("NOVA_PIPER_MODEL")
        if env and Path(env).exists():
            return Path(env)
        roots = [
            Path(__file__).resolve().parent.parent / "voices",
            Path.home() / "piper" / "voices",
            Path.home() / ".local" / "share" / "nova" / "voices",
        ]
        local_app = os.environ.get("LOCALAPPDATA")
        if local_app:
            roots.append(Path(local_app) / "Nova" / "voices")
        appdata = os.environ.get("APPDATA")
        if appdata:
            roots.append(Path(appdata) / "Nova" / "voices")
    wanted = name or PIPER_VOICE
    names = _piper_name_variants(wanted)
    for root in roots:
        for fname in names:
            cand = Path(root) / fname
            if cand.exists():
                return cand
    return None


def piper_model_for_gender(gender: str = DEFAULT_VOICE_GENDER) -> Path | None:
    """Piper model for the picked voice gender ('male'/'female')."""
    return find_piper_model(PIPER_VOICES.get(
        gender or DEFAULT_VOICE_GENDER, PIPER_VOICE_FEMALE))


def build_tts_engine(config=None) -> "TTSEngine":
    """TTSEngine from the stored voice settings. Default gender is
    FEMALE (2026-12-07) — Nova sounds like Stonic's woman."""
    gender = DEFAULT_VOICE_GENDER
    speed = 1.0
    choice = "auto"
    kokoro_voice = KOKORO_VOICE
    if config is not None:
        gender = str(config.get("voice", "gender",
                                default=DEFAULT_VOICE_GENDER)
                     or DEFAULT_VOICE_GENDER)
        speed = config.get("voice", "speed", default=1.0)
        choice = str(config.get("voice", "voice", default="auto") or "auto")
        kokoro_voice = str(config.get("voice", "kokoro_voice",
                                      default=KOKORO_VOICE) or KOKORO_VOICE)
    return TTSEngine(
        piper_model=piper_model_for_gender(gender),
        kokoro_voice=kokoro_voice, speed=speed, voice_choice=choice)


def kokoro_available() -> bool:
    """Is Kokoro usable for English — the `kokoro-tts` CLI, or the
    kokoro Python package (KPipeline)?"""
    if shutil.which("kokoro-tts") or shutil.which("kokoro"):
        return True
    try:
        __import__("kokoro")
        return True
    except Exception:
        return False


def tts_blocker(gender: str = DEFAULT_VOICE_GENDER) -> str | None:
    """Why Nova cannot speak right now — None when speaking works.
    Plain Roman Urdu, shown instead of failing silently."""
    model = piper_model_for_gender(gender)
    voice_name = PIPER_VOICES.get(gender or DEFAULT_VOICE_GENDER,
                                  PIPER_VOICE_FEMALE)
    if shutil.which("piper") and model:
        return None
    if kokoro_available():
        return None
    if not shutil.which("piper"):
        return ("Main bol nahi sakti — Piper (voice engine) installed "
                "nahi hai. Piper install karein (github.com/rhasspy/piper "
                "— Windows release), aur voice model file "
                f"{voice_name}.onnx "
                "%APPDATA%\\Nova\\voices\\ mein rakhein (ya Nova/voices/ "
                "folder mein). Tab tak main sirf likh kar jawab doon gi.")
    return ("Main bol nahi sakti — voice model file nahi mili. "
            f"{voice_name}.onnx "
            "download karein (Hugging Face: rhasspy/piper-voices) aur "
            "%APPDATA%\\Nova\\voices\\ mein rakhein. Tab tak main sirf "
            "likh kar jawab doon gi.")


def describe_voice(gender: str = DEFAULT_VOICE_GENDER) -> str:
    """Plain-language status of the spoken voice (for Settings)."""
    tts = available_tts()
    model = piper_model_for_gender(gender)
    if model:
        return f"Piper {model.stem} (found: {model.name})"
    if kokoro_available():
        return f"Kokoro {KOKORO_VOICE} (English only)"
    if "piper" in tts:
        return "Piper installed, but no voice model file found"
    return "No TTS engine installed — text mode only"


# ── audio errors ───────────────────────────────────────────────────────────

class AudioUnavailable(Exception):
    """Mic/speaker cannot be used; message is plain Roman Urdu."""


def available_tts() -> list[str]:
    found = []
    if shutil.which("piper"):
        found.append("piper")
    if shutil.which("kokoro") or shutil.which("kokoro-tts"):
        found.append("kokoro")
    return found


def available_audio_libs() -> list[str]:
    found = []
    for name in ("sounddevice", "pyaudio"):
        try:
            __import__(name)
            found.append(name)
        except Exception:
            pass
    return found


def classify_audio_error(exc: BaseException, kind: str = "mic") -> AudioUnavailable:
    """Turn a backend exception into a clear Roman Urdu message.

    kind is 'mic' or 'speaker'. The original detail is kept at the
    end in brackets so a real bug is still diagnosable."""
    if isinstance(exc, AudioUnavailable):
        return exc
    detail = str(exc).strip() or exc.__class__.__name__
    low = detail.lower()
    device = "Microphone" if kind == "mic" else "Speaker"
    if isinstance(exc, (ImportError, ModuleNotFoundError)) or \
            "no module named" in low or "portaudio library not found" in low \
            or "cannot load library" in low:
        msg = ("Audio library installed nahi hai — Nova folder mein "
               "`pip install sounddevice` chalayein (ya run.bat dobara "
               "chalayein, woh khud install kar dega). Tab tak text "
               "mode mein baat karein.")
    elif any(k in low for k in ("permission", "access denied", "denied",
                                "unauthorized", "not authorized",
                                "privacy")):
        msg = (f"{device} ki permission nahi mili. Windows Settings > "
               "Privacy & security > Microphone mein ja kar desktop "
               "apps ko microphone access ON karein, phir dobara "
               "try karein." if kind == "mic" else
               f"{device} ki permission nahi mili. Windows sound "
               "settings check karein, phir dobara try karein.")
    elif any(k in low for k in ("no default", "no input device",
                                "no output device", "invalid device",
                                "no device", "device not found",
                                "-9996", "no audio")):
        msg = (f"Koi {device.lower()} nahi mila. {device} connect "
               "karein aur Windows sound settings mein usay default "
               "device banayein, phir dobara try karein.")
    elif any(k in low for k in ("busy", "unavailable", "-9985",
                                "in use", "already open")):
        msg = (f"{device} kisi aur app mein busy hai. Woh app band "
               "karein (ya wahan mic/speaker chhorein), phir dobara "
               "try karein.")
    elif any(k in low for k in ("sample rate", "samplerate", "format",
                                "channels", "-9997", "-9994",
                                "invalid number")):
        msg = (f"{device} ka audio format support nahi ho raha. "
               "Windows sound settings mein device ka format "
               "48000 Hz par set kar ke dobara try karein.")
    else:
        msg = (f"{device} start nahi ho saka. Device connect aur "
               "Windows mein default check kar ke dobara try karein.")
    return AudioUnavailable(f"{msg} [detail: {detail[:200]}]")


def _missing_lib_error() -> AudioUnavailable:
    return AudioUnavailable(
        "Audio library installed nahi hai — Nova folder mein "
        "`pip install sounddevice` chalayein (ya run.bat dobara "
        "chalayein, woh khud install kar dega). Tab tak text mode "
        "mein baat karein.")


def _load_backends(sounddevice_module, pyaudio_module):
    """[(name, module)] in preference order. Explicitly injected
    modules (tests) are used as-is and exclusively."""
    backends = []
    if sounddevice_module is not None:
        backends.append(("sounddevice", sounddevice_module))
    if pyaudio_module is not None:
        backends.append(("pyaudio", pyaudio_module))
    if backends:
        return backends
    for name in ("sounddevice", "pyaudio"):
        try:
            backends.append((name, __import__(name)))
        except Exception:
            continue
    return backends


def _candidate_formats(preferred_rate: int, native_rate, max_channels):
    """(rate, channels) attempts: preferred mono first, then the
    device's native format (e.g. 48 kHz stereo on Windows)."""
    native = int(native_rate) if native_rate else 48000
    max_ch = int(max_channels) if max_channels else 2
    raw = [(preferred_rate, 1), (native, 1), (native, min(2, max_ch)),
           (48000, min(2, max_ch)), (44100, min(2, max_ch)),
           (48000, 1), (preferred_rate, min(2, max_ch))]
    seen, out = set(), []
    for rate, ch in raw:
        if rate <= 0 or ch <= 0 or ch > max_ch:
            continue
        if (rate, ch) not in seen:
            seen.add((rate, ch))
            out.append((rate, ch))
    return out


def _sd_device_info(sd, kind: str) -> dict:
    """Default device info via sounddevice, {} when unavailable."""
    try:
        info = sd.query_devices(kind=kind)
        if isinstance(info, dict):
            return info
    except Exception:
        pass
    try:
        default = sd.default.device
        index = default[0] if kind == "input" else default[1]
        if index is not None and int(index) >= 0:
            info = sd.query_devices(int(index))
            if isinstance(info, dict):
                return info
    except Exception:
        pass
    return {}


# ── microphone ─────────────────────────────────────────────────────────────

class MicSource:
    """Mic capture as 16 kHz 16-bit mono PCM chunks.

    start() opens the device synchronously: permission / no-device /
    format problems raise AudioUnavailable from start() itself, never
    silently inside a thread. If the device only supports its native
    format (48 kHz stereo etc.) capture runs at that format and each
    chunk is downmixed + resampled to 16 kHz mono here. Errors after
    a successful start are reported once via on_error.
    """

    CHUNK_MS = 20

    def __init__(self, on_error=None, on_level=None, chunk_ms: int = 20,
                 sounddevice_module=None, pyaudio_module=None):
        self.on_error = on_error
        self.on_level = on_level
        self.chunk_ms = max(5, int(chunk_ms or 20))
        self._sd_module = sounddevice_module
        self._pa_module = pyaudio_module
        self.backend: str | None = None
        self.device_rate = INPUT_SAMPLE_RATE
        self.device_channels = 1
        self.dropped_chunks = 0
        self._queue: queue.Queue[bytes] = queue.Queue(maxsize=250)
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._stream = None
        self._pa = None
        self._running = False
        self._error_reported = False
        self._lock = threading.Lock()

    @property
    def is_running(self) -> bool:
        return self._running and not self._stop.is_set()

    def start(self) -> None:
        with self._lock:
            if self._running:
                return
            self._stop.clear()
            self._error_reported = False
            # Drop stale audio from a previous run.
            while True:
                try:
                    self._queue.get_nowait()
                except queue.Empty:
                    break
            backends = _load_backends(self._sd_module, self._pa_module)
            if not backends:
                raise _missing_lib_error()
            errors: list[BaseException] = []
            for name, module in backends:
                try:
                    if name == "sounddevice":
                        self._start_sounddevice(module)
                    else:
                        self._start_pyaudio(module)
                    self.backend = name
                    self._running = True
                    return
                except Exception as exc:  # try the fallback backend
                    errors.append(exc)
                    self._close_quietly()
            raise classify_audio_error(errors[-1], "mic")

    def _start_sounddevice(self, sd) -> None:
        info = _sd_device_info(sd, "input")
        if info and int(info.get("max_input_channels") or 0) <= 0:
            raise AudioUnavailable(
                "Koi microphone nahi mila. Microphone connect karein "
                "aur Windows sound settings mein usay default device "
                "banayein, phir dobara try karein.")
        candidates = _candidate_formats(
            INPUT_SAMPLE_RATE, info.get("default_samplerate"),
            info.get("max_input_channels"))
        last_exc: BaseException | None = None
        for rate, channels in candidates:
            frames = max(1, int(rate * self.chunk_ms / 1000))

            def callback(indata, _frames, _time, _status,
                         _rate=rate, _ch=channels):
                if self._stop.is_set():
                    return
                try:
                    pcm = convert_pcm16(bytes(indata), _rate,
                                        INPUT_SAMPLE_RATE, _ch, 1)
                except Exception as exc:
                    self._report_error(exc)
                    return
                self._enqueue(pcm)

            try:
                stream = sd.RawInputStream(
                    samplerate=rate, channels=channels, dtype="int16",
                    blocksize=frames, callback=callback)
                stream.start()
            except Exception as exc:
                last_exc = exc
                continue
            self._stream = stream
            self.device_rate = rate
            self.device_channels = channels
            return
        raise last_exc or AudioUnavailable("microphone open failed")

    def _start_pyaudio(self, pyaudio) -> None:
        pa = pyaudio.PyAudio()
        self._pa = pa
        try:
            info = pa.get_default_input_device_info()
        except Exception as exc:
            raise classify_audio_error(exc, "mic")
        candidates = _candidate_formats(
            INPUT_SAMPLE_RATE, info.get("defaultSampleRate"),
            info.get("maxInputChannels"))
        last_exc: BaseException | None = None
        for rate, channels in candidates:
            frames = max(1, int(rate * self.chunk_ms / 1000))
            try:
                stream = pa.open(format=pyaudio.paInt16, channels=channels,
                                 rate=rate, input=True,
                                 frames_per_buffer=frames)
            except Exception as exc:
                last_exc = exc
                continue
            self._stream = stream
            self.device_rate = rate
            self.device_channels = channels
            self._thread = threading.Thread(
                target=self._capture_pyaudio, args=(frames,),
                daemon=True, name="nova-mic")
            self._thread.start()
            return
        raise last_exc or AudioUnavailable("microphone open failed")

    def _capture_pyaudio(self, frames: int) -> None:
        stream = self._stream
        while not self._stop.is_set():
            try:
                data = stream.read(frames, exception_on_overflow=False)
            except Exception as exc:
                if not self._stop.is_set():
                    self._report_error(exc)
                return
            try:
                pcm = convert_pcm16(data, self.device_rate,
                                    INPUT_SAMPLE_RATE,
                                    self.device_channels, 1)
            except Exception as exc:
                self._report_error(exc)
                return
            self._enqueue(pcm)

    def _enqueue(self, pcm: bytes) -> None:
        if not pcm:
            return
        try:
            self._queue.put_nowait(pcm)
        except queue.Full:
            # Keep latency low: drop the oldest chunk, count it —
            # never drop silently without a trace.
            try:
                self._queue.get_nowait()
                self.dropped_chunks += 1
            except queue.Empty:
                pass
            try:
                self._queue.put_nowait(pcm)
            except queue.Full:
                self.dropped_chunks += 1
        if self.on_level is not None:
            try:
                self.on_level(pcm_rms_level(pcm))
            except Exception:
                pass

    def _report_error(self, exc: BaseException) -> None:
        if self._error_reported or self._stop.is_set():
            return
        self._error_reported = True
        self._running = False
        if self.on_error is not None:
            try:
                self.on_error(str(classify_audio_error(exc, "mic")))
            except Exception:
                pass

    def read(self, timeout: float = 1.0) -> bytes | None:
        try:
            return self._queue.get(timeout=max(0.0, timeout))
        except queue.Empty:
            return None

    def _close_quietly(self) -> None:
        stream, self._stream = self._stream, None
        if stream is not None:
            for method in ("stop_stream", "stop", "close"):
                try:
                    getattr(stream, method)()
                except Exception:
                    pass
        pa, self._pa = self._pa, None
        if pa is not None:
            try:
                pa.terminate()
            except Exception:
                pass

    def stop(self) -> None:
        self._stop.set()
        self._running = False
        self._close_quietly()
        thread, self._thread = self._thread, None
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=2.0)



class StatefulResampler:
    """Continuous mono PCM16 resampling across chunk boundaries.

    Resampling each network chunk on its own restarts the
    interpolation at every boundary — the last sample is held, then
    the next chunk jumps — which is heard as clicks/stutter
    ("jhijhakti hai"). This keeps the fractional phase and the
    neighbouring samples across feeds, so a chunked stream comes
    out identical to resampling the whole utterance at once."""

    def __init__(self, from_rate: int, to_rate: int):
        self.from_rate = int(from_rate)
        self.to_rate = int(to_rate)
        if self.from_rate <= 0 or self.to_rate <= 0:
            raise ValueError("sample rates must be positive")
        self._samples: list[int] = []   # input samples not yet consumed
        self._base = 0                  # absolute index of _samples[0]
        self._next_pos = 0.0            # next output pos (input coords)
        self._step = self.from_rate / self.to_rate

    def reset(self) -> None:
        self._samples = []
        self._base = 0
        self._next_pos = 0.0

    def feed(self, pcm: bytes) -> bytes:
        samples = _pcm_samples(pcm)
        if not samples:
            return b""
        if self.from_rate == self.to_rate:
            return samples.tobytes()
        self._samples.extend(samples)
        last = self._base + len(self._samples) - 1
        out = array.array("h")
        # Only emit positions whose right neighbour has arrived, so
        # interpolation never has to guess/hold at a chunk boundary.
        while self._next_pos < last:
            pos = self._next_pos
            idx = int(pos)
            frac = pos - idx
            a = self._samples[idx - self._base]
            b = self._samples[idx + 1 - self._base]
            value = a * (1.0 - frac) + b * frac
            out.append(max(-32768, min(32767, int(round(value)))))
            self._next_pos += self._step
        # Drop input samples no future output position can touch.
        keep_from = int(self._next_pos)
        drop = keep_from - self._base
        if drop > 0:
            del self._samples[:drop]
            self._base = keep_from
        return out.tobytes()

    def flush(self) -> bytes:
        """Emit the held tail (end of utterance), then reset."""
        if self.from_rate == self.to_rate or not self._samples:
            self.reset()
            return b""
        last = self._base + len(self._samples) - 1
        out = array.array("h")
        while self._next_pos <= last:
            pos = min(self._next_pos, float(last))
            idx = int(pos)
            frac = pos - idx
            a = self._samples[idx - self._base]
            b = self._samples[min(idx + 1, last) - self._base]
            value = a * (1.0 - frac) + b * frac
            out.append(max(-32768, min(32767, int(round(value)))))
            self._next_pos += self._step
        self.reset()
        return out.tobytes()


class PlaybackBuffer:
    """Jitter buffer between the network and the speaker.

    Gemini Live audio arrives in irregular chunks. Playing the
    first tiny chunk immediately starves the device a moment
    later — heard as hesitation/stutter. This buffer:

    * pre-buffers ~0.4 s before speech starts, so ordinary network
      jitter never reaches the speaker;
    * on underrun (buffer empty mid-utterance) pauses cleanly and
      re-buffers instead of dribbling fragments, and does NOT
      report "drained" — Nova is still speaking;
    * only reports drained after flush() (end of turn) once every
      buffered sample has played;
    * fades in over 5 ms after silence so starts never click;
    * a short utterance (< pre-buffer) still plays: flush(), or
      no new audio for `start_timeout`, releases it.

    Pure logic + injected clock: fully testable without a device.
    Audio is device-format PCM16 bytes throughout."""

    PREBUFFER_SECONDS = 0.40
    REBUFFER_SECONDS = 0.30
    START_TIMEOUT = 0.35
    FADE_MS = 5.0

    def __init__(self, sample_rate: int, channels: int = 1,
                 now_fn=None):
        self.sample_rate = int(sample_rate)
        self.channels = max(1, int(channels))
        self._now = now_fn or time.monotonic
        self._buffer = bytearray()
        self._state = "idle"  # idle|buffering|playing|rebuffering
        self._flushed = False
        self._last_enqueue_at = 0.0
        self.underruns = 0
        self._fade_frames_left = 0

    @property
    def state(self) -> str:
        return self._state

    @property
    def playing(self) -> bool:
        return self._state != "idle"

    @property
    def buffered_seconds(self) -> float:
        bps = self.sample_rate * self.channels * 2
        return len(self._buffer) / bps if bps else 0.0

    def enqueue(self, pcm: bytes) -> None:
        if not pcm:
            return
        if self._state == "idle":
            self._state = "buffering"
            self._flushed = False
        elif self._flushed and self._state == "playing":
            # More audio after an end-of-turn flush but before the
            # buffer drained: same utterance continues, un-flush.
            self._flushed = False
        self._buffer.extend(pcm)
        self._last_enqueue_at = self._now()

    def flush(self) -> None:
        """End of turn: play out everything, then report drained."""
        if self._state != "idle":
            self._flushed = True

    def clear(self) -> None:
        self._buffer.clear()
        self._state = "idle"
        self._flushed = False
        self._fade_frames_left = 0

    def _ready_to_play(self, threshold: float) -> bool:
        if not self._buffer:
            return False
        if self._flushed:
            return True
        if self.buffered_seconds >= threshold:
            return True
        return (self._now() - self._last_enqueue_at
                >= self.START_TIMEOUT)

    def read(self, nbytes: int) -> tuple[bytes, bool]:
        """Next device chunk (silence-padded) + drained flag.

        drained=True exactly once, when a flushed utterance has
        fully played out."""
        frame = self.channels * 2
        nbytes = max(frame, (nbytes // frame) * frame)
        if self._state == "buffering":
            if self._ready_to_play(self.PREBUFFER_SECONDS):
                self._state = "playing"
                self._fade_frames_left = int(
                    self.sample_rate * self.FADE_MS / 1000)
            else:
                return b"\x00" * nbytes, False
        elif self._state == "rebuffering":
            if self._ready_to_play(self.REBUFFER_SECONDS):
                self._state = "playing"
                self._fade_frames_left = int(
                    self.sample_rate * self.FADE_MS / 1000)
            elif self._flushed and not self._buffer:
                self._state = "idle"
                self._flushed = False
                return b"\x00" * nbytes, True
            else:
                return b"\x00" * nbytes, False
        if self._state == "idle":
            return b"\x00" * nbytes, False
        # playing
        chunk = bytes(self._buffer[:nbytes])
        del self._buffer[:len(chunk)]
        drained = False
        if not self._buffer:
            if self._flushed:
                self._state = "idle"
                self._flushed = False
                drained = True
            elif len(chunk) < nbytes:
                # Starved mid-utterance: clean pause + re-buffer,
                # never fragment stutter, never fake "drained".
                self._state = "rebuffering"
                self.underruns += 1
        if len(chunk) < nbytes:
            chunk += b"\x00" * (nbytes - len(chunk))
        return self._apply_fade(chunk), drained

    def _apply_fade(self, chunk: bytes) -> bytes:
        if self._fade_frames_left <= 0:
            return chunk
        samples = _pcm_samples(chunk)
        total = max(1, int(self.sample_rate * self.FADE_MS / 1000))
        frames = len(samples) // self.channels
        for f in range(min(frames, self._fade_frames_left)):
            done = total - self._fade_frames_left + f
            gain = (done + 1) / (total + 1)
            for c in range(self.channels):
                i = f * self.channels + c
                samples[i] = int(samples[i] * gain)
        self._fade_frames_left = max(
            0, self._fade_frames_left - frames)
        return samples.tobytes()


# ── speaker ────────────────────────────────────────────────────────────────

class StreamingSpeaker:
    """One playback stream fed through a PlaybackBuffer jitter buffer.

    enqueue(pcm, sample_rate) converts to the device format with a
    STATEFUL resampler (no chunk-boundary clicks) and queues it;
    playback pre-buffers ~0.4 s so network jitter never stutters
    the speech. flush() marks end-of-turn: everything plays out,
    then on_drained fires exactly once. interrupt() clears queued
    + current audio immediately (barge-in). on_level gets the real
    RMS of each enqueued chunk; on_error fires once.
    """

    def __init__(self, sample_rate: int = OUTPUT_SAMPLE_RATE,
                 on_level=None, on_error=None, on_drained=None,
                 sounddevice_module=None, pyaudio_module=None):
        self.sample_rate = int(sample_rate)
        self.on_level = on_level
        self.on_error = on_error
        self.on_drained = on_drained
        self._sd_module = sounddevice_module
        self._pa_module = pyaudio_module
        self.backend: str | None = None
        self.device_rate = self.sample_rate
        self.device_channels = 1
        self._playback = PlaybackBuffer(self.device_rate, 1)
        self._resampler: StatefulResampler | None = None
        self._resampler_rate: int | None = None
        self._cond = threading.Condition()
        self._stream = None
        self._pa = None
        self._thread: threading.Thread | None = None
        self._running = False
        self._generation = 0
        self._error_reported = False

    @property
    def is_playing(self) -> bool:
        with self._cond:
            return self._playback.playing

    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def queued_seconds(self) -> float:
        with self._cond:
            return self._playback.buffered_seconds

    @property
    def underruns(self) -> int:
        with self._cond:
            return self._playback.underruns

    def _reset_playback_locked(self) -> None:
        self._playback = PlaybackBuffer(self.device_rate,
                                        self.device_channels)
        self._resampler = None
        self._resampler_rate = None

    def start(self) -> None:
        with self._cond:
            if self._running:
                return
            self._error_reported = False
            backends = _load_backends(self._sd_module, self._pa_module)
            if not backends:
                raise _missing_lib_error()
            errors: list[BaseException] = []
            for name, module in backends:
                try:
                    if name == "sounddevice":
                        self._start_sounddevice(module)
                    else:
                        self._start_pyaudio(module)
                    self.backend = name
                    self._running = True
                    self._reset_playback_locked()
                    return
                except Exception as exc:
                    errors.append(exc)
                    self._close_quietly_locked()
            raise classify_audio_error(errors[-1], "speaker")

    def _start_sounddevice(self, sd) -> None:
        info = _sd_device_info(sd, "output")
        if info and int(info.get("max_output_channels") or 0) <= 0:
            raise AudioUnavailable(
                "Koi speaker nahi mila. Speaker/headphone connect "
                "karein aur Windows sound settings mein usay default "
                "device banayein, phir dobara try karein.")
        candidates = _candidate_formats(
            self.sample_rate, info.get("default_samplerate"),
            info.get("max_output_channels"))
        last_exc: BaseException | None = None
        for rate, channels in candidates:
            blocksize = max(1, int(rate * 0.02))  # 20 ms blocks

            def callback(outdata, frames, _time, _status,
                         _rate=rate, _ch=channels):
                need = frames * _ch * 2
                with self._cond:
                    chunk, drained = self._playback.read(need)
                    self._cond.notify_all()
                try:
                    outdata[:] = chunk
                except Exception:
                    view = memoryview(outdata).cast("B")
                    view[:len(chunk)] = chunk[:len(view)]
                if drained:
                    self._fire_drained()

            try:
                stream = sd.RawOutputStream(
                    samplerate=rate, channels=channels, dtype="int16",
                    blocksize=blocksize, callback=callback)
                stream.start()
            except Exception as exc:
                last_exc = exc
                continue
            self._stream = stream
            self.device_rate = rate
            self.device_channels = channels
            return
        raise last_exc or AudioUnavailable("speaker open failed")

    def _start_pyaudio(self, pyaudio) -> None:
        pa = pyaudio.PyAudio()
        self._pa = pa
        try:
            info = pa.get_default_output_device_info()
        except Exception as exc:
            raise classify_audio_error(exc, "speaker")
        candidates = _candidate_formats(
            self.sample_rate, info.get("defaultSampleRate"),
            info.get("maxOutputChannels"))
        last_exc: BaseException | None = None
        for rate, channels in candidates:
            try:
                stream = pa.open(format=pyaudio.paInt16, channels=channels,
                                 rate=rate, output=True)
            except Exception as exc:
                last_exc = exc
                continue
            self._stream = stream
            self.device_rate = rate
            self.device_channels = channels
            self._reset_playback_locked()
            self._thread = threading.Thread(
                target=self._play_pyaudio, daemon=True,
                name="nova-speaker")
            self._thread.start()
            return
        raise last_exc or AudioUnavailable("speaker open failed")

    def _play_pyaudio(self) -> None:
        slice_bytes = max(2, int(self.device_rate * 0.02)
                          * self.device_channels * 2)
        while True:
            with self._cond:
                while self._running_or_starting() \
                        and not self._playback.playing:
                    self._cond.wait(timeout=0.5)
                if not self._running_or_starting():
                    return
                chunk, drained = self._playback.read(slice_bytes)
                stream = self._stream
                self._cond.notify_all()
            if stream is None:
                continue
            try:
                stream.write(chunk)
            except Exception as exc:
                if self._running:
                    self._report_error(exc)
                return
            if drained:
                self._fire_drained()

    def _running_or_starting(self) -> bool:
        return self._running or self._stream is not None

    def enqueue(self, pcm: bytes, sample_rate: int | None = None) -> None:
        if not pcm:
            return
        rate = int(sample_rate or self.sample_rate)
        with self._cond:
            if not self._running:
                raise AudioUnavailable(
                    "Speaker start nahi hua — pehle speaker start "
                    "karein, phir audio bhejein.")
            if self._resampler is None or self._resampler_rate != rate:
                self._resampler = StatefulResampler(rate,
                                                    self.device_rate)
                self._resampler_rate = rate
            converted = self._resampler.feed(pcm)
            converted = upmix_pcm16(converted, self.device_channels)
            if converted:
                self._playback.enqueue(converted)
            else:
                # Resampler is holding a sub-chunk tail; still mark
                # playback active so state/mic suppression is right.
                self._playback.enqueue(
                    b"\x00" * (self.device_channels * 2))
            self._cond.notify_all()
        if self.on_level is not None:
            try:
                self.on_level(pcm_rms_level(pcm))
            except Exception:
                pass

    def flush(self) -> None:
        """End of turn: release the pre-buffer hold, play out the
        resampler tail, then on_drained fires once fully played."""
        with self._cond:
            if self._resampler is not None:
                tail = self._resampler.flush()
                tail = upmix_pcm16(tail, self.device_channels)
                if tail:
                    self._playback.enqueue(tail)
                self._resampler = None
                self._resampler_rate = None
            self._playback.flush()
            self._cond.notify_all()

    def interrupt(self) -> None:
        """Stop current + queued audio right now (barge-in)."""
        stream = None
        with self._cond:
            self._playback.clear()
            self._resampler = None
            self._resampler_rate = None
            self._generation += 1
            stream = self._stream if self.backend == "sounddevice" \
                else None
            self._cond.notify_all()
        if stream is not None:
            try:
                stream.abort()
                stream.start()
            except Exception:
                pass

    def wait_drained(self, timeout: float | None = None) -> bool:
        self.flush()
        with self._cond:
            return self._cond.wait_for(
                lambda: not self._playback.playing, timeout=timeout)

    def _fire_drained(self) -> None:
        if self.on_drained is not None:
            try:
                self.on_drained()
            except Exception:
                pass

    def _report_error(self, exc: BaseException) -> None:
        if self._error_reported:
            return
        self._error_reported = True
        with self._cond:
            self._playback.clear()
            self._cond.notify_all()
        if self.on_error is not None:
            try:
                self.on_error(str(classify_audio_error(exc, "speaker")))
            except Exception:
                pass

    def _close_quietly_locked(self) -> None:
        stream, self._stream = self._stream, None
        if stream is not None:
            for method in ("stop_stream", "abort", "stop", "close"):
                try:
                    getattr(stream, method)()
                except Exception:
                    pass
        pa, self._pa = self._pa, None
        if pa is not None:
            try:
                pa.terminate()
            except Exception:
                pass

    def stop(self) -> None:
        with self._cond:
            self._running = False
            self._playback.clear()
            self._generation += 1
            self._cond.notify_all()
            self._close_quietly_locked()
        thread, self._thread = self._thread, None
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=2.0)


class SpeakerSink:
    """Legacy blocking sink: play(pcm, sample_rate) via one
    StreamingSpeaker. Default rate stays 16 kHz for local TTS PCM;
    Live audio must pass sample_rate=24000."""

    def __init__(self, on_error=None):
        self.on_error = on_error
        self.backend: str | None = None
        self._speaker: StreamingSpeaker | None = None
        self._lock = threading.Lock()

    def play(self, pcm: bytes, sample_rate: int = INPUT_SAMPLE_RATE) -> None:
        if not pcm:
            return
        with self._lock:
            speaker = StreamingSpeaker(sample_rate=sample_rate,
                                       on_error=self.on_error)
            self._speaker = speaker
            try:
                speaker.start()
                self.backend = speaker.backend
                speaker.enqueue(pcm, sample_rate=sample_rate)
                speaker.wait_drained()
            finally:
                speaker.stop()
                self._speaker = None

    def interrupt(self) -> None:
        speaker = self._speaker
        if speaker is not None:
            speaker.interrupt()

    def stop(self) -> None:
        speaker = self._speaker
        if speaker is not None:
            speaker.stop()


class TTSEngine:
    """Text-to-speech via a local engine binary, if one is installed.

    Piper:  `piper --model <voice>.onnx --output_file <wav>`
    Kokoro: `kokoro-tts` CLI (when present) or the kokoro Python package.
    speak() returns 16 kHz 16-bit mono PCM bytes, or None when no engine
    is available — the caller then shows the text instead of speaking it.
    """

    def __init__(self, piper_model: str | Path | None = None,
                 kokoro_voice: str = "af_heart",
                 speed: float = 1.0,
                 voice_choice: str = "auto"):
        self.piper_model = Path(piper_model) if piper_model else None
        self.kokoro_voice = kokoro_voice
        # Speaking speed, 1.0 = normal (the original setting).
        # Piper's --length-scale is the inverse: faster speech =
        # smaller length-scale. Clamped so a bad config value can
        # never make speech unintelligible.
        self.speed = max(0.5, min(2.0, float(speed or 1.0)))
        # "auto" (language decides) | "piper_fasih" | "kokoro_heart"
        self.voice_choice = voice_choice or "auto"

    def available(self) -> list[str]:
        return available_tts()

    def speak(self, text: str, language: str = "en") -> bytes | None:
        text = (text or "").strip()
        if not text:
            return None
        if self.voice_choice == "piper_fasih":
            if shutil.which("piper") and self.piper_model:
                return self._speak_piper(text)
            return None
        if self.voice_choice == "kokoro_heart":
            if shutil.which("kokoro-tts"):
                return self._speak_kokoro(text)
            return self._speak_kokoro_py(text)
        # auto: Roman Urdu -> Piper aegis (female, the default voice);
        # English -> Kokoro af_heart (female, natural); anything else
        # falls back to whichever engine is actually installed.
        # NOTE: English is NEVER read by the Piper Urdu voice — that
        # sounded like garbage. No Kokoro = no English speech, and
        # the caller says so plainly.
        if language == "roman_urdu" and shutil.which("piper") and self.piper_model:
            return self._speak_piper(text)
        if language == "en":
            if shutil.which("kokoro-tts"):
                return self._speak_kokoro(text)
            return self._speak_kokoro_py(text)
        if shutil.which("piper") and self.piper_model:
            return self._speak_piper(text)
        return None  # no TTS engine — caller shows text instead

    def _speak_piper(self, text: str) -> bytes | None:
        import tempfile
        with tempfile.TemporaryDirectory(prefix="nova-tts-") as tmp:
            out = Path(tmp) / "out.wav"
            cmd = ["piper", "--model", str(self.piper_model),
                   "--output_file", str(out),
                   # Natural pauses between sentences — flat, rushed
                   # reading is what made the voice sound robotic.
                   "--sentence-silence", "0.4"]
            if self.speed != 1.0:
                cmd += ["--length-scale", f"{1.0 / self.speed:.2f}"]
            proc = subprocess.run(cmd, input=text.encode("utf-8"),
                                  capture_output=True, timeout=120)
            if proc.returncode != 0 or not out.exists():
                return None
            return _wav_to_pcm(out)

    def _speak_kokoro(self, text: str) -> bytes | None:
        import tempfile
        with tempfile.TemporaryDirectory(prefix="nova-tts-") as tmp:
            out = Path(tmp) / "out.wav"
            cmd = ["kokoro-tts", "--voice", self.kokoro_voice,
                   "--output", str(out), text]
            proc = subprocess.run(cmd, capture_output=True, timeout=120)
            if proc.returncode != 0 or not out.exists():
                return None
            return _wav_to_pcm(out)

    def _speak_kokoro_py(self, text: str) -> bytes | None:
        """English via the kokoro Python package (KPipeline) — the
        real Kokoro distribution has no `kokoro-tts` CLI, so this is
        the path that actually works. Returns None when the package
        (or torch) is not installed; the caller says so plainly."""
        try:
            import numpy as _np
        except Exception:
            return None
        try:
            pipe = _get_kokoro_pipeline()
            if pipe is None:
                return None
            chunks: list = []
            for _gs, _ps, audio in pipe(text, voice=self.kokoro_voice):
                chunks.append(_np.asarray(audio, dtype=_np.float32))
            if not chunks:
                return None
            audio = _np.concatenate(chunks)
            # Kokoro outputs 24 kHz float32 in [-1, 1]; resample to
            # 16 kHz int16 PCM like everything else.
            import array as _array
            import wave as _wave
            import tempfile
            with tempfile.TemporaryDirectory(prefix="nova-tts-") as tmp:
                out = Path(tmp) / "out.wav"
                pcm24 = (audio * 32767).astype(_np.int16)
                with _wave.open(str(out), "wb") as wf:
                    wf.setnchannels(1)
                    wf.setsampwidth(2)
                    wf.setframerate(24000)
                    wf.writeframes(pcm24.tobytes())
                return _wav_to_pcm(out)
        except Exception:
            return None


_KOKORO_PIPELINE = None
_KOKORO_PIPELINE_TRIED = False


def _get_kokoro_pipeline():
    """One shared KPipeline (lazy — importing kokoro pulls torch)."""
    global _KOKORO_PIPELINE, _KOKORO_PIPELINE_TRIED
    if _KOKORO_PIPELINE_TRIED:
        return _KOKORO_PIPELINE
    _KOKORO_PIPELINE_TRIED = True
    try:
        from kokoro import KPipeline
        _KOKORO_PIPELINE = KPipeline(lang_code="a")
    except Exception:
        _KOKORO_PIPELINE = None
    return _KOKORO_PIPELINE


def _wav_to_pcm(path: str | Path) -> bytes | None:
    """Read a WAV file and return 16 kHz 16-bit mono PCM bytes
    (proper channel-average downmix + linear resample)."""
    try:
        with wave.open(str(path), "rb") as wf:
            channels = wf.getnchannels()
            width = wf.getsampwidth()
            rate = wf.getframerate()
            frames = wf.readframes(wf.getnframes())
    except Exception:
        return None
    if width == 2:
        pcm = frames[:len(frames) - (len(frames) % 2)]
    elif width == 1:
        samples = array.array("h", [(b - 128) * 256 for b in frames])
        pcm = samples.tobytes()
    else:
        return None
    return convert_pcm16(pcm, rate, INPUT_SAMPLE_RATE, channels, 1)
