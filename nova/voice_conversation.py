"""Nova — real voice conversation controller (Gemini Live).

One object the GUI drives:

    convo = VoiceConversation(api_key, system_instruction=...)
    convo.on_state = ...        # idle|connecting|listening|thinking|
                                # speaking|error
    convo.on_error = ...        # Roman Urdu message
    convo.on_transcript = ...   # (text, who, final) who=user|model
    convo.on_level = ...        # (level 0..1, source mic|model)
    convo.on_text = ...         # model text parts
    convo.start()               # blocking; raises Roman Urdu error
    convo.set_mode("ptt"); convo.set_ptt_pressed(True/False)
    convo.send_text("...")      # typed text into the same session
    convo.interrupt()           # stop playback, keep session
    convo.stop()                # idempotent

Modes:
  hands_free — mic streams continuously, server VAD decides turns;
               local speech/silence detection drives "thinking";
               while Nova speaks, mic audio is suppressed (echo) but
               sustained loud user speech barges in: playback stops,
               the buffered mic audio is flushed, streaming resumes.
  ptt        — mic audio is gated off until the button is held;
               pressing interrupts playback; releasing sends
               audioStreamEnd and enters "thinking" if speech heard.

Factories (mic_factory / speaker_factory / live_factory) exist so
tests can inject fakes — no network, mic or speaker needed. They are
called with the same keyword arguments as the real classes
(MicSource(on_error=...), StreamingSpeaker(sample_rate=24000,
on_error=..., on_drained=...), LiveSession(api_key,
system_instruction=..., voice_name=...)); a factory that accepts
fewer arguments is called with only what it accepts.
"""

from __future__ import annotations

import inspect
import threading
import time
from collections import deque

from .gemini_client import GeminiError, LiveSession
from .voice import (INPUT_SAMPLE_RATE, OUTPUT_SAMPLE_RATE,
                    AudioUnavailable, MicSource,
                    StreamingSpeaker, pcm_rms_level)

# Local voice-activity thresholds (normalised RMS of 16 kHz PCM).
SPEECH_RMS = 0.018        # user is talking
BARGE_RMS = 0.09          # clearly louder than speaker echo
BARGE_CHUNKS = 4          # sustained ~80 ms at 20 ms chunks
MIN_SPEECH_CHUNKS = 6     # ~120 ms before it counts as speech
SILENCE_SECONDS = 0.7     # speech ended -> thinking
BARGE_BUFFER_CHUNKS = 25  # ~500 ms of mic audio kept for the flush
DROP_MODEL_AUDIO_SECONDS = 2.5  # after barge-in, until user pauses


def _call_factory(factory, positional, kwargs):
    """Call a factory with only the arguments it accepts."""
    try:
        params = list(inspect.signature(factory).parameters.values())
    except (TypeError, ValueError):
        return factory(*positional, **kwargs)
    if any(p.kind == p.VAR_KEYWORD for p in params):
        return factory(*positional, **kwargs)
    accepted = {p.name for p in params}
    filtered = {k: v for k, v in kwargs.items() if k in accepted}
    positional_params = [p for p in params if p.kind in
                         (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)]
    if any(p.kind == p.VAR_POSITIONAL for p in params):
        return factory(*positional, **filtered)
    return factory(*positional[:len(positional_params)], **filtered)


class VoiceConversation:
    def __init__(self, api_key, system_instruction: str = "",
                 voice_name: str = "Aoede", mode: str = "hands_free",
                 mic_factory=None, speaker_factory=None,
                 live_factory=None):
        self.api_key = api_key or ""
        self.system_instruction = system_instruction
        self.voice_name = voice_name or "Aoede"
        if mode not in ("hands_free", "ptt"):
            raise ValueError(f"unknown voice mode: {mode!r}")
        self._mode = mode
        self._mic_factory = mic_factory
        self._speaker_factory = speaker_factory
        self._live_factory = live_factory

        self.on_state = None
        self.on_error = None
        self.on_transcript = None
        self.on_level = None
        self.on_text = None

        self._lock = threading.RLock()
        self._state = "idle"
        self._active = False
        self._starting = False
        self._stopping = False
        self._mic = None
        self._speaker = None
        self._live = None
        self._mic_thread: threading.Thread | None = None
        self._ptt_pressed = False
        self._ptt_speech = False
        self._speech_chunks = 0
        self._user_speaking = False
        self._last_speech_at = 0.0
        self._turn_complete = True
        self._generation_complete = True
        self._barge_buffer: deque[bytes] = deque(
            maxlen=BARGE_BUFFER_CHUNKS)
        self._barge_loud_chunks = 0
        self._drop_model_audio_until = 0.0

    # -- properties -----------------------------------------------------------
    @property
    def is_active(self) -> bool:
        return self._active

    @property
    def mode(self) -> str:
        return self._mode

    @property
    def state(self) -> str:
        return self._state

    # -- lifecycle --------------------------------------------------------------
    def start(self) -> None:
        """Blocking start. Devices open first (permission/no-device
        errors surface before any network use), then Live connects;
        'listening' is emitted only after setupComplete with both
        devices open. Any failure cleans up fully and raises a clear
        Roman Urdu error. The lock is not held across the blocking
        connect, so stop() from another thread can interrupt it."""
        with self._lock:
            if self._active or self._starting:
                return
            if not self.api_key:
                raise GeminiError(
                    "Gemini API key nahi hai — Settings mein apni "
                    "Gemini API key daalein, phir voice start karein.")
            self._starting = True
            self._stopping = False
            self._set_state("connecting")
        try:
            speaker_factory = self._speaker_factory or StreamingSpeaker
            self._speaker = _call_factory(
                speaker_factory, (),
                {"sample_rate": OUTPUT_SAMPLE_RATE,
                 "on_error": self._on_device_error,
                 "on_drained": self._on_speaker_drained})
            self._speaker.start()

            mic_factory = self._mic_factory or MicSource
            self._mic = _call_factory(
                mic_factory, (), {"on_error": self._on_device_error})
            self._mic.start()

            live_factory = self._live_factory or LiveSession
            self._live = _call_factory(
                live_factory, (self.api_key,),
                {"system_instruction": self.system_instruction,
                 "voice_name": self.voice_name})
            self._wire_live(self._live)
            self._live.start()
        except Exception as exc:
            with self._lock:
                self._stopping = True
                self._cleanup_locked()
                self._starting = False
                self._set_state("idle")
            if isinstance(exc, (AudioUnavailable, GeminiError)):
                raise
            raise GeminiError(
                "Voice conversation start nahi ho saki — dobara try "
                f"karein. [detail: {str(exc)[:200]}]") from exc
        with self._lock:
            self._starting = False
            if self._stopping:
                self._cleanup_locked()
                self._set_state("idle")
                raise GeminiError(
                    "Voice start rok diya gaya — dobara start karein "
                    "jab baat karni ho.")
            self._active = True
            self._turn_complete = True
            self._generation_complete = True
            self._user_speaking = False
            self._speech_chunks = 0
            self._ptt_pressed = False
            self._mic_thread = threading.Thread(
                target=self._mic_loop, daemon=True, name="nova-voice-mic")
            self._mic_thread.start()
            if self._state == "connecting":
                self._set_state("listening")

    def _wire_live(self, live) -> None:
        live.on_audio = self._on_model_audio
        live.on_text = self._on_model_text
        live.on_transcript = self._on_live_transcript
        live.on_state = self._on_live_state
        live.on_error = self._on_live_error
        # Optional richer signals (real LiveSession provides them).
        try:
            live.on_turn_complete = self._on_turn_complete
            live.on_generation_complete = self._on_generation_complete
            live.on_interrupted = self._on_interrupted
        except Exception:
            pass

    def stop(self) -> None:
        """Idempotent. Stops mic, speaker and Live; state -> idle."""
        with self._lock:
            if not self._active and not self._starting \
                    and self._mic is None \
                    and self._live is None and self._speaker is None:
                if self._state != "idle":
                    self._set_state("idle")
                return
            self._stopping = True
            self._cleanup_locked()
            self._set_state("idle")

    def _cleanup_locked(self) -> None:
        self._active = False
        self._ptt_pressed = False
        mic, speaker, live = self._mic, self._speaker, self._live
        self._mic = self._speaker = self._live = None
        # Live first so no new model audio arrives while closing.
        for obj in (live, mic, speaker):
            if obj is not None:
                try:
                    obj.stop()
                except Exception:
                    pass
        thread = self._mic_thread
        self._mic_thread = None
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=1.0)

    def _fail(self, message: str) -> None:
        """Any mic/speaker/Live error: report once, clean up fully,
        state error -> idle. Never stuck in thinking/speaking."""
        with self._lock:
            if self._stopping or not self._active:
                return
            self._stopping = True
            if self.on_error is not None:
                try:
                    self.on_error(message)
                except Exception:
                    pass
            self._set_state("error")
            self._cleanup_locked()
            self._set_state("idle")

    # -- controls -----------------------------------------------------------------
    def set_mode(self, mode: str) -> None:
        if mode not in ("hands_free", "ptt"):
            raise ValueError(f"unknown voice mode: {mode!r}")
        with self._lock:
            if mode == self._mode:
                return
            self._mode = mode
            self._ptt_pressed = False
            self._ptt_speech = False
            self._barge_buffer.clear()
            self._barge_loud_chunks = 0
            if self._active and self._state in ("thinking", "listening"):
                self._set_state("listening")

    def set_ptt_pressed(self, pressed: bool) -> None:
        with self._lock:
            if self._mode != "ptt" or not self._active:
                self._ptt_pressed = bool(pressed) and self._mode == "ptt"
                return
            if pressed and not self._ptt_pressed:
                self._ptt_pressed = True
                self._ptt_speech = False
                self._speech_chunks = 0
                # Barge-in: stop Nova talking, drop the rest of that
                # turn's audio until the user releases/pauses.
                self._interrupt_playback_locked()
                self._drop_model_audio_until = \
                    time.monotonic() + DROP_MODEL_AUDIO_SECONDS
                self._set_state("listening")
            elif not pressed and self._ptt_pressed:
                self._ptt_pressed = False
                self._drop_model_audio_until = 0.0
                live = self._live
                speech = self._ptt_speech
                if live is not None:
                    try:
                        live.send_audio_stream_end()
                    except Exception as exc:
                        self._fail(str(exc))
                        return
                self._set_state("thinking" if speech else "listening")

    def send_text(self, text: str) -> bool:
        """Typed text into the Live session. False when not active."""
        text = str(text or "")
        with self._lock:
            if not self._active or self._live is None or not text.strip():
                return False
            self._interrupt_playback_locked()
            try:
                self._live.send_text(text)
            except Exception as exc:
                self._fail(str(exc))
                return False
            self._turn_complete = False
            self._generation_complete = False
            self._set_state("thinking")
            return True

    def greet(self, prompt: str) -> bool:
        """Nova speaks FIRST (login greeting): send an internal
        prompt into the Live session so she greets the user by
        name, unprompted. No playback interrupt — nothing is
        playing yet. False when not active."""
        text = str(prompt or "")
        with self._lock:
            if not self._active or self._live is None or not text.strip():
                return False
            try:
                self._live.send_text(text)
            except Exception as exc:
                self._fail(str(exc))
                return False
            self._turn_complete = False
            self._generation_complete = False
            self._set_state("thinking")
            return True

    def interrupt(self) -> None:
        """Clear playback without ending the session."""
        with self._lock:
            if not self._active:
                return
            self._interrupt_playback_locked()
            if self._state == "speaking":
                self._set_state("listening")

    def _interrupt_playback_locked(self) -> None:
        if self._speaker is not None:
            try:
                self._speaker.interrupt()
            except Exception:
                pass

    # -- mic loop -------------------------------------------------------------------
    def _mic_loop(self) -> None:
        mic = self._mic
        while True:
            if not self._active or self._stopping:
                return
            with self._lock:
                if not self._active or self._stopping or mic is None:
                    return
            try:
                chunk = mic.read(timeout=0.1)
            except Exception as exc:
                self._fail(str(exc))
                return
            if not chunk:
                self._check_silence()
                continue
            self._handle_mic_chunk(chunk)
            # Silence chunks arrive continuously, so the speech-ended
            # check must run on chunks too, not only on read timeout.
            self._check_silence()

    def _handle_mic_chunk(self, chunk: bytes) -> None:
        if self._stopping or not self._active:
            return
        level = pcm_rms_level(chunk)
        self._emit_level(level, "mic")
        now = time.monotonic()
        with self._lock:
            if not self._active or self._stopping:
                return
            live = self._live
            if live is None:
                return
            if level >= SPEECH_RMS:
                self._speech_chunks += 1
                self._last_speech_at = now
                if self._speech_chunks >= MIN_SPEECH_CHUNKS:
                    self._user_speaking = True
                    if self._mode == "ptt" and self._ptt_pressed:
                        self._ptt_speech = True
            else:
                if level < SPEECH_RMS * 0.7:
                    self._speech_chunks = 0

            if self._mode == "ptt":
                if not self._ptt_pressed:
                    return  # gated off
                self._send_audio_locked(chunk)
                return

            # Hands-free.
            if self._model_playing_locked():
                # Suppress mic audio while Nova speaks (echo), keep a
                # short buffer, and barge in on sustained loud speech.
                self._barge_buffer.append(chunk)
                if level >= BARGE_RMS:
                    self._barge_loud_chunks += 1
                else:
                    self._barge_loud_chunks = 0
                if self._barge_loud_chunks >= BARGE_CHUNKS:
                    self._barge_loud_chunks = 0
                    buffered = list(self._barge_buffer)
                    self._barge_buffer.clear()
                    self._interrupt_playback_locked()
                    self._drop_model_audio_until = \
                        now + DROP_MODEL_AUDIO_SECONDS
                    self._turn_complete = True
                    self._user_speaking = True
                    self._set_state("listening")
                    for buffered_chunk in buffered:
                        if not self._send_audio_locked(buffered_chunk):
                            return
                return
            self._barge_buffer.clear()
            self._barge_loud_chunks = 0
            self._send_audio_locked(chunk)

    def _send_audio_locked(self, chunk: bytes) -> bool:
        live = self._live
        if live is None:
            return False
        try:
            live.send_audio(chunk)
            return True
        except Exception as exc:
            self._fail(str(exc))
            return False

    def _check_silence(self) -> None:
        if self._stopping or not self._active:
            return
        with self._lock:
            if not self._active or self._stopping:
                return
            if self._mode != "hands_free" or not self._user_speaking:
                return
            if self._model_playing_locked():
                return
            if time.monotonic() - self._last_speech_at >= SILENCE_SECONDS:
                self._user_speaking = False
                self._speech_chunks = 0
                self._drop_model_audio_until = 0.0
                if self._state == "listening":
                    self._turn_complete = False
                    self._generation_complete = False
                    self._set_state("thinking")

    def _model_playing_locked(self) -> bool:
        speaker = self._speaker
        if speaker is not None:
            try:
                if speaker.is_playing:
                    return True
            except Exception:
                pass
        return self._state == "speaking" and not self._turn_complete

    # -- Live / device callbacks ------------------------------------------------------
    def _on_model_audio(self, pcm: bytes,
                        sample_rate: int = OUTPUT_SAMPLE_RATE) -> None:
        if not pcm or self._stopping or \
                not (self._active or self._starting):
            return
        with self._lock:
            if not (self._active or self._starting) or self._stopping:
                return
            if time.monotonic() < self._drop_model_audio_until:
                return  # rest of the interrupted turn; user is talking
            self._emit_level(pcm_rms_level(pcm), "model")
            speaker = self._speaker
            if speaker is None:
                return
            try:
                speaker.enqueue(pcm, sample_rate=sample_rate)
            except Exception as exc:
                self._fail(str(exc))
                return
            self._turn_complete = False
            self._set_state("speaking")

    def _on_model_text(self, text: str) -> None:
        if self.on_text is not None:
            try:
                self.on_text(text)
            except Exception:
                pass

    def _on_live_transcript(self, text: str, who: str,
                            final: bool = True) -> None:
        if self.on_transcript is not None:
            try:
                self.on_transcript(text, who, final)
            except TypeError:
                try:
                    self.on_transcript(text, who)
                except Exception:
                    pass
            except Exception:
                pass

    def _on_live_state(self, state: str) -> None:
        if self._stopping:
            return
        with self._lock:
            if self._stopping:
                return
            if state == "speaking":
                if self._active or self._starting:
                    self._set_state("speaking")
            elif state == "interrupted":
                self._on_interrupted_locked()
            elif state == "listening":
                # Turn finished on the server. Only show listening
                # once playback has actually drained.
                self._turn_complete = True
                if self._active and not self._model_playing_locked() \
                        and not self._user_speaking \
                        and not self._ptt_pressed:
                    self._set_state("listening")
            elif state in ("error", "closed"):
                # on_error carries the message; _on_live_error does
                # the cleanup. A bare close without an error still
                # must not leave the controller stuck.
                if self._active and state == "closed":
                    self._fail("Gemini Live connection band ho gaya "
                               "— dobara voice start karein.")


    def _flush_speaker_locked(self) -> None:
        """End of model turn: release the jitter-buffer pre-buffer
        hold so the tail plays out smoothly, then drained fires."""
        speaker = self._speaker
        flush = getattr(speaker, "flush", None)
        if flush is not None:
            try:
                flush()
            except Exception:
                pass

    def _on_turn_complete(self) -> None:
        with self._lock:
            self._turn_complete = True
            self._generation_complete = True
            self._flush_speaker_locked()
            self._drop_model_audio_until = 0.0
            if self._active and not self._model_playing_locked() \
                    and not self._user_speaking and not self._ptt_pressed:
                self._set_state("listening")

    def _on_generation_complete(self) -> None:
        with self._lock:
            self._generation_complete = True
            # Audio generation finished: flush so a short reply
            # held in the pre-buffer plays out now, gapless.
            self._flush_speaker_locked()

    def _on_interrupted(self) -> None:
        with self._lock:
            self._on_interrupted_locked()

    def _on_interrupted_locked(self) -> None:
        # Server confirms the interrupt: clear playback at once.
        self._interrupt_playback_locked()
        self._turn_complete = True
        self._generation_complete = True
        self._drop_model_audio_until = 0.0
        if self._active and not self._ptt_pressed:
            self._set_state("listening")

    def _on_live_error(self, message: str) -> None:
        self._fail(str(message))

    def _on_device_error(self, message: str) -> None:
        self._fail(str(message))

    def _on_speaker_drained(self) -> None:
        with self._lock:
            if not self._active or self._stopping:
                return
            if self._state == "speaking" and \
                    (self._turn_complete or self._generation_complete) \
                    and not self._user_speaking and not self._ptt_pressed:
                self._set_state("listening")

    # -- emit helpers -------------------------------------------------------------------
    def _set_state(self, state: str) -> None:
        if state == self._state:
            return
        self._state = state
        if self.on_state is not None:
            try:
                self.on_state(state)
            except Exception:
                pass

    def _emit_level(self, level: float, source: str) -> None:
        if self.on_level is not None:
            try:
                self.on_level(level, source)
            except Exception:
                pass
