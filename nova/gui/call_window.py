"""Nova — Nova Remote / Call screen (Stonic parity, 2026-12-06).

"Nova, in your pocket": an in-app voice-call interface to the same
character, in the same voice — timer, mute, end, live waveform,
listening indicator, male/female voice pick.

HONEST LIMIT, stated on the screen itself: this is a voice call
INSIDE the Nova app — it is NOT an internet/PSTN phone call and it
does NOT dial a real phone number. It needs the PC on and, for the
full two-way conversation, the free Gemini key (Gemini Live). Without
a key it still works locally: the mic waveform is real, and typed
messages are spoken aloud by the local TTS voice.

Voice is open to anyone (2026-12-06): no verification step.
"""

from __future__ import annotations

import array
import math
import threading
import time

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import (QComboBox, QDialog, QHBoxLayout, QLabel,
                             QLineEdit, QPushButton, QScrollArea, QVBoxLayout,
                             QWidget)

from ..agent import Agent
from ..voice import (AudioUnavailable, MicSource, SpeakerSink,
                     build_tts_engine, describe_voice)
try:
    from ..voice_conversation import VoiceConversation
except Exception:  # pragma: no cover - core not present yet
    VoiceConversation = None  # type: ignore[assignment]
from .theme import (BG, GREY_DIM, GREY_TEXT, PANEL, PANEL_2, PANEL_BORDER,
                    STONIC_CYAN, WHITE, display_font, mono_font)
from .widgets import VoiceOrb

_CALL_LIMIT = ("This is an in-app voice call — not a phone call. "
               "It does not dial a phone number.")


class CallDialog(QDialog):
    """Nova Remote — call the character from inside the app."""

    _level_sig = pyqtSignal(float)
    _log_sig = pyqtSignal(str, str)   # who, text
    # VoiceConversation callbacks -> Qt thread (signals only).
    _state_sig = pyqtSignal(str)
    _error_sig = pyqtSignal(str)
    _transcript_sig = pyqtSignal(str, str, bool)
    _voice_level_sig = pyqtSignal(float, str)   # level, mic|model
    _text_sig = pyqtSignal(str)
    _started_sig = pyqtSignal(int)
    _start_failed_sig = pyqtSignal(int, str)

    def __init__(self, parent, agent: Agent):
        super().__init__(parent)
        self.agent = agent
        self.setWindowTitle("Nova Remote — Call")
        self.setMinimumSize(460, 640)
        self.resize(480, 660)
        # Scoped to the dialog itself (unqualified rules cascade).
        self.setStyleSheet(f"QDialog {{ background: {BG}; }}")
        self._voice = None
        self._live = None
        self._mic: MicSource | None = None
        self._starting = False
        self._gen = 0
        self._call_state = "idle"
        self._live_log: dict = {}
        self._last_error = ""
        self._last_error_at = 0.0
        self._last_text = ""
        self._pending_typed_echo = ""
        self._last_mic_level = 0.0
        self._last_model_level = 0.0
        self._speaker = SpeakerSink()
        self._mic_thread: threading.Thread | None = None
        self._mic_stop = threading.Event()
        self._muted = False
        self._seconds = 0
        self._started = False
        self._tts = build_tts_engine(agent.config)
        self._build()
        self._level_sig.connect(self._on_level)
        self._log_sig.connect(self._add_log_line)
        self._state_sig.connect(self._on_call_state)
        self._error_sig.connect(self._on_call_error)
        self._transcript_sig.connect(self._on_transcript)
        self._voice_level_sig.connect(self._on_level)
        self._text_sig.connect(self._on_text)
        self._started_sig.connect(self._on_call_started)
        self._start_failed_sig.connect(self._on_call_start_failed)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick_clock)

    # ── layout ─────────────────────────────────────────────────────────────
    def _build(self) -> None:
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(10)
        title = QLabel("NOVA REMOTE — CALL")
        title.setFont(display_font(14, 700))
        title.setStyleSheet(f"color: {WHITE}; letter-spacing: 2px;")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(title)
        sub = QLabel("Same character, same voice — inside the app.")
        sub.setFont(display_font(12))
        sub.setStyleSheet(f"color: {GREY_TEXT};")
        sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(sub)
        limit = QLabel(_CALL_LIMIT)
        limit.setFont(display_font(11))
        limit.setStyleSheet(f"color: {GREY_TEXT};")
        limit.setWordWrap(True)
        limit.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(limit)
        self.orb = VoiceOrb(size=170)
        lay.addWidget(self.orb, alignment=Qt.AlignmentFlag.AlignCenter)
        self.status = QLabel("Not in a call — press Start call.")
        self.status.setFont(display_font(13, 600))
        self.status.setStyleSheet(f"color: {WHITE};")
        self.status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.status)
        self.clock = QLabel("00:00")
        self.clock.setFont(mono_font(18))
        self.clock.setStyleSheet(f"color: {GREY_TEXT};")
        self.clock.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.clock)
        # Voice pick (male/female) — real: rebuilds the TTS engine.
        vrow = QHBoxLayout()
        voice_lab = QLabel("Voice:")
        voice_lab.setFont(display_font(12, 600))
        voice_lab.setStyleSheet(f"color: {GREY_TEXT};")
        voice_lab.setMinimumWidth(50)
        vrow.addWidget(voice_lab)
        self.voice_pick = QComboBox()
        self.voice_pick.addItems(["male", "female"])
        # Dark combo: the default palette renders the field white.
        self.voice_pick.setStyleSheet(
            f"QComboBox {{ background: {PANEL_2}; color: {WHITE}; "
            f"border: 1px solid {PANEL_BORDER}; border-radius: 10px; "
            f"padding: 6px 10px; }} "
            f"QComboBox::drop-down {{ border: none; }} "
            f"QComboBox QAbstractItemView {{ background: {PANEL_2}; "
            f"color: {WHITE}; "
            f"selection-background-color: {STONIC_CYAN}; }}")
        gender = str(self.agent.config.get("voice", "gender",
                                           default="female") or "female")
        self.voice_pick.setCurrentText(gender)
        self.voice_pick.currentTextChanged.connect(self._on_voice_changed)
        vrow.addWidget(self.voice_pick, 1)
        self.voice_status = QLabel(describe_voice(gender))
        self.voice_status.setFont(mono_font(10))
        self.voice_status.setStyleSheet(f"color: {GREY_DIM};")
        self.voice_status.setWordWrap(True)
        vrow.addWidget(self.voice_status)
        lay.addLayout(vrow)
        # Call log (transcripts + spoken replies) — dark panel, not
        # the default white viewport a bare QScrollArea shows.
        self.log_area = QScrollArea()
        self.log_area.setWidgetResizable(True)
        self.log_area.setStyleSheet(
            f"border: 1px solid {PANEL_BORDER}; background: {PANEL_2}; "
            f"border-radius: 12px;")
        self.log_inner = QWidget()
        self.log_inner.setStyleSheet("background: transparent;")
        self.log_layout = QVBoxLayout(self.log_inner)
        self.log_layout.addStretch()
        self.log_area.setWidget(self.log_inner)
        lay.addWidget(self.log_area, 1)
        # Local-mode speak box (works without a key).
        speak_row = QHBoxLayout()
        self.speak_input = QLineEdit()
        self.speak_input.setPlaceholderText("Type here — Nova speaks it aloud…")
        self.speak_input.setFont(display_font(12))
        self.speak_input.setStyleSheet(
            f"background: {PANEL_2}; border: 1px solid {PANEL_BORDER}; "
            f"border-radius: 999px; padding: 9px 14px; color: {WHITE};")
        self.speak_input.returnPressed.connect(self._speak_typed)
        speak_row.addWidget(self.speak_input, 1)
        speak = QPushButton("Speak")
        speak.setFont(display_font(12, 700))
        speak.setCursor(Qt.CursorShape.PointingHandCursor)
        speak.setStyleSheet(
            f"color: {STONIC_CYAN}; background: {PANEL_2}; "
            f"border: 1px solid {STONIC_CYAN}; border-radius: 999px; "
            f"padding: 9px 14px;")
        speak.clicked.connect(self._speak_typed)
        speak_row.addWidget(speak)
        lay.addLayout(speak_row)
        # Controls: Start / Mute / End.
        ctl = QHBoxLayout()
        self.start_btn = QPushButton("Start call")
        from .icons import icon as _icon
        self.start_btn.setIcon(_icon("play", STONIC_CYAN, 15))
        self.start_btn.setFont(display_font(12, 700))
        self.start_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.start_btn.setStyleSheet(
            f"color: {STONIC_CYAN}; background: {PANEL_2}; "
            f"border: 1px solid {STONIC_CYAN}; border-radius: 999px; "
            f"padding: 11px;")
        self.start_btn.clicked.connect(self._start_call)
        ctl.addWidget(self.start_btn, 1)
        self.mute_btn = QPushButton("Mute")
        self.mute_btn.setFont(display_font(12, 600))
        self.mute_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.mute_btn.setCheckable(True)
        self.mute_btn.setStyleSheet(
            f"color: {WHITE}; background: {PANEL_2}; "
            f"border: 1px solid {PANEL_BORDER}; border-radius: 999px; "
            f"padding: 11px;")
        self.mute_btn.clicked.connect(self._toggle_mute)
        ctl.addWidget(self.mute_btn)
        end = QPushButton("End")
        end.setObjectName("end_btn")
        self.end_btn = end
        end.setFont(display_font(12, 700))
        end.setCursor(Qt.CursorShape.PointingHandCursor)
        end.setStyleSheet(
            f"color: #F87171; background: transparent; "
            f"border: 1px solid #7F2D2D; border-radius: 999px; "
            f"padding: 11px 18px;")
        end.clicked.connect(self._end_call)
        ctl.addWidget(end)
        lay.addLayout(ctl)

    # ── call control ───────────────────────────────────────────────────────
    def _on_voice_changed(self, gender: str) -> None:
        self.agent.config.set("voice", "gender", value=gender)
        self._tts = build_tts_engine(self.agent.config)
        self.voice_status.setText(describe_voice(gender))

    def _tick_clock(self) -> None:
        self._seconds += 1
        self.clock.setText(f"{self._seconds // 60:02d}:{self._seconds % 60:02d}")

    def _on_level(self, level: float, source: str | None = None) -> None:
        """Orb level from REAL mic/model levels. Source decides the
        orb state (mic = listening, model = speaking); a bare level
        (local TTS envelope) keeps the old threshold behaviour."""
        level = max(0.0, min(1.0, float(level)))
        if source == "model":
            self._last_model_level = level
        elif source == "mic":
            self._last_mic_level = level
        self.orb.set_audio_level(level)
        if self._muted:
            return
        if source == "model":
            self.orb.set_state("speaking")
        elif source == "mic":
            if self._started:
                self.orb.set_state("listening")
        elif level > 0.05:
            self.orb.set_state("speaking")
        elif self._started:
            self.orb.set_state("listening")

    @staticmethod
    def _rms(pcm: bytes) -> float:
        if not pcm or len(pcm) < 2:
            return 0.0
        samples = array.array("h")
        samples.frombytes(pcm[:len(pcm) - len(pcm) % 2])
        if not samples:
            return 0.0
        rms = math.sqrt(sum(v * v for v in samples) / len(samples))
        return max(0.0, min(1.0, rms / 12000.0))

    def _start_call(self) -> None:
        """Start call: with a key, real Live voice via
        VoiceConversation on a worker thread (connecting ->
        listening, or a plain Roman Urdu error). Without a key,
        the local typed-speak fallback with a real mic waveform."""
        if self._started or self._starting:
            return
        if self.agent.has_key():
            self._start_live_voice()
        else:
            self._start_local()

    def _begin_call_ui(self, status: str) -> None:
        self._started = True
        self._seconds = 0
        self.clock.setText("00:00")
        self._timer.start(1000)
        self.start_btn.setEnabled(False)
        self.status.setText(status)
        self.orb.set_state("listening")

    def _start_live_voice(self) -> None:
        if VoiceConversation is None:
            msg = ("Voice engine abhi available nahi hai — call "
                   "start nahi ho sakti.")
            self.status.setText(msg)
            self._add_log_line("nova", msg)
            return
        key = self.agent.keystore.load_key()
        if not key:
            self._start_local()
            return
        live_voice = str(self.agent.config.get(
            "voice", "live_voice", default="Aoede") or "Aoede")
        try:
            controller = VoiceConversation(
                key,
                system_instruction=(
                    self.agent.personality_instruction()
                    + " " + self.agent.context_instruction()
                    + " Reply in the user's language (English, Roman "
                    "Urdu, or Sindhi). Keep answers short and spoken "
                    "naturally, like a friendly woman assistant. "
                    "This is a voice call inside the Nova app."),
                voice_name=live_voice,
                mode="ptt" if self._muted else "hands_free")
        except Exception as exc:
            msg = f"Call start nahi hui: {exc}"
            self.status.setText(msg)
            self._add_log_line("nova", msg)
            return
        # Callbacks on controller threads only emit Qt signals.
        controller.on_state = lambda s: self._state_sig.emit(str(s))
        controller.on_error = lambda e: self._error_sig.emit(str(e))
        controller.on_transcript = (
            lambda text, who, final=False:
            self._transcript_sig.emit(str(text), str(who), bool(final)))
        controller.on_level = (
            lambda level, source="mic":
            self._voice_level_sig.emit(float(level), str(source)))
        controller.on_text = lambda t: self._text_sig.emit(str(t))
        self._gen += 1
        gen = self._gen
        self._voice = controller
        self._live = controller
        self._starting = True
        self._begin_call_ui("Opening the voice channel...")

        def run() -> None:
            try:
                controller.start()
            except Exception as exc:
                msg = str(exc).strip() or (
                    "Call start nahi hui — mic aur internet check "
                    "karke dobara koshish karein.")
                self._start_failed_sig.emit(gen, msg)
                return
            if gen != self._gen:
                try:
                    controller.stop()
                except Exception:
                    pass
                return
            self._started_sig.emit(gen)

        threading.Thread(target=run, daemon=True,
                         name="nova-call-start").start()

    def _on_call_started(self, gen: int) -> None:
        if gen != self._gen or self._voice is None:
            return
        self._starting = False
        if self._muted:
            self._apply_mute()
        if "Opening" in self.status.text():
            self.status.setText("Live call — speak now.")

    def _on_call_start_failed(self, gen: int, message: str) -> None:
        if gen != self._gen:
            return
        self._voice = None
        self._live = None
        self._starting = False
        self._started = False
        self._timer.stop()
        self.start_btn.setEnabled(True)
        self.orb.set_state("idle")
        self.orb.set_audio_level(0.0)
        self._show_error(message)

    def _show_error(self, message: str) -> None:
        message = (message or "").strip()
        if not message:
            return
        now = time.monotonic()
        if (message == self._last_error
                and now - self._last_error_at < 5.0):
            return
        self._last_error = message
        self._last_error_at = now
        self.status.setText(message)
        self._add_log_line("nova", message)

    def _on_call_error(self, message: str) -> None:
        self._show_error(message)

    def _on_call_state(self, state: str) -> None:
        self._call_state = state
        labels = {
            "connecting": "Opening the voice channel...",
            "listening": "Listening…",
            "thinking": "Thinking…",
            "speaking": "Nova speaking…",
            "interrupted": "Interrupted — boliye",
            "error": "Call mein masla aa gaya",
            "idle": "Call ended.",
            "closed": "Call ended.",
        }
        if state in labels and not self._muted:
            self.status.setText(labels[state])
        orb_state = {"connecting": "thinking", "listening": "listening",
                     "thinking": "thinking", "speaking": "speaking",
                     "interrupted": "listening"}.get(state, "idle")
        self.orb.set_state(orb_state)
        if state in ("closed", "idle") and not self._starting:
            if self._voice is not None and not getattr(
                    self._voice, "is_active", False):
                self._voice = None
                self._live = None
                self._started = False
                self._timer.stop()
                self.start_btn.setEnabled(True)
                self.orb.set_audio_level(0.0)

    def _on_transcript(self, text: str, who: str, final: bool) -> None:
        """One live log line per turn; final settles it."""
        text = (text or "").strip()
        if not text:
            return
        who = "user" if who == "user" else "nova"
        if (who == "user" and self._pending_typed_echo
                and text == self._pending_typed_echo):
            self._pending_typed_echo = ""
            return
        prefix = "You" if who == "user" else "Nova"
        live = self._live_log.get(who)
        if live is not None:
            try:
                live.setText(f"{prefix}: {text}")
            except RuntimeError:
                live = None
        if live is None:
            lab = self._add_log_line(who, text)
            if not final:
                self._live_log[who] = lab
        if final:
            self._live_log.pop(who, None)
            if who == "nova":
                self._last_text = text

    def _on_text(self, text: str) -> None:
        text = (text or "").strip()
        if not text or text == self._last_text:
            return
        live = self._live_log.get("nova")
        if live is not None and live.text().strip() == f"Nova: {text}":
            return
        self._last_text = text
        self._add_log_line("nova", text)

    def _start_local(self) -> None:
        """No key: local mode only — real mic waveform + typed
        messages spoken by the local TTS voice."""
        try:
            self._mic = MicSource()
            self._mic.start()
        except AudioUnavailable as exc:
            self.status.setText(f"Mic unavailable: {exc}")
            self._log_sig.emit("nova", f"Mic unavailable: {exc}")
            self._mic = None
            return
        except Exception as exc:
            self.status.setText(f"Mic unavailable: {exc}")
            self._log_sig.emit("nova", f"Mic unavailable: {exc}")
            self._mic = None
            return
        self._begin_call_ui(
            "Listening… (local mode — no key: type below and Nova "
            "speaks it)")
        self._log_sig.emit(
            "nova", "Local mode: Gemini key nahi hai, is liye "
            "two-way Live call nahi — mic waveform real hai, aur "
            "neeche likha hua Nova bol kar sunaye ga.")
        self._mic_stop.clear()
        self._mic_thread = threading.Thread(
            target=self._mic_loop, daemon=True, name="nova-call-mic")
        self._mic_thread.start()

    def _mic_loop(self) -> None:
        # Local mode only: real mic level drives the waveform.
        mic = self._mic
        if mic is None:
            return
        while not self._mic_stop.is_set():
            try:
                chunk = mic.read(timeout=0.5)
            except Exception:
                break
            if not chunk or self._muted:
                continue
            self._voice_level_sig.emit(self._rms(chunk), "mic")
        try:
            mic.stop()
        except Exception:
            pass

    def _apply_mute(self) -> None:
        """Mute gates the mic: PTT mode, unpressed. Unmute returns
        to hands-free. Local TTS playback is interrupted too."""
        if self._voice is not None and not self._starting:
            try:
                if self._muted:
                    self._voice.set_mode("ptt")
                    self._voice.set_ptt_pressed(False)
                else:
                    self._voice.set_mode("hands_free")
            except Exception:
                pass
        if self._muted:
            self._interrupt_speaker()
            self.orb.set_state("idle")
            self.orb.set_audio_level(0.0)
            self.status.setText("Muted — mic band hai.")
        elif self._started:
            self.orb.set_state("listening")
            self.status.setText("Listening…")

    def _toggle_mute(self) -> None:
        self._muted = self.mute_btn.isChecked()
        self.mute_btn.setText("Muted" if self._muted else "Mute")
        self._apply_mute()

    def _interrupt_speaker(self) -> None:
        interrupt = getattr(self._speaker, "interrupt", None)
        if callable(interrupt):
            try:
                interrupt()
            except Exception:
                pass

    def _speak_typed(self) -> None:
        text = self.speak_input.text().strip()
        if not text:
            return
        self.speak_input.clear()
        if self._voice is not None:
            # Live call: typed text goes into the voice session.
            self._add_log_line("user", text)
            self._pending_typed_echo = text
            try:
                sent = bool(self._voice.send_text(text))
            except Exception:
                sent = False
            if not sent and not self._starting:
                self._add_log_line(
                    "nova", "Message call tak nahi gaya — dobara "
                    "bhejein.")
            return
        if self.agent.has_key():
            self._add_log_line(
                "nova", "Pehle Start call dabayein — phir likha hua "
                "message seedha Live voice ko jaye ga.")
            return
        # Local fallback (no key only).
        self._log_sig.emit("user", text)
        threading.Thread(target=self._speak_reply, args=(text,),
                         daemon=True, name="nova-call-speak").start()

    def _speak_reply(self, text: str) -> None:
        # Local spoken reply: the agent answers, Nova speaks it.
        # _answer (not handle_text) so the main window does not speak
        # the same reply a second time through its own on_say hook.
        try:
            lang = self.agent.detect_language(text)
            reply = self.agent._answer(text, lang)
        except Exception as exc:
            reply = f"Jawab nahi de saka: {exc}"
        self._log_sig.emit("nova", reply)
        if self._muted:
            return
        pcm = self._tts.speak(reply, language=self.agent.detect_language(reply))
        if not pcm:
            return
        step = 3200  # 100 ms @ 16 kHz 16-bit
        for i in range(0, len(pcm), step):
            if self._muted or not self._started:
                return
            self._level_sig.emit(self._rms(pcm[i:i + step]))
            time.sleep(0.1)
        if self._muted or not self._started:
            return
        # One blocking play on this worker thread, correct rate;
        # mute/end interrupt it via the shared SpeakerSink.
        try:
            try:
                self._speaker.play(pcm, sample_rate=16000)
            except TypeError:
                self._speaker.play(pcm)
        except Exception:
            pass

    def _add_log_line(self, who: str, text: str):
        lab = QLabel(f"{'You' if who == 'user' else 'Nova'}: {text}")
        lab.setWordWrap(True)
        lab.setFont(display_font(12))
        lab.setStyleSheet(f"color: {WHITE if who == 'nova' else GREY_TEXT};")
        self.log_layout.insertWidget(self.log_layout.count() - 1, lab)
        bar = self.log_area.verticalScrollBar()
        bar.setValue(bar.maximum())
        return lab

    def _cleanup_call(self) -> None:
        self._gen += 1
        controller = self._voice
        self._voice = None
        self._live = None
        self._starting = False
        self._started = False
        self._live_log = {}
        self._timer.stop()
        self._mic_stop.set()
        self._interrupt_speaker()
        stop = getattr(self._speaker, "stop", None)
        if callable(stop):
            try:
                stop()
            except Exception:
                pass
        if controller is not None:
            def _stop() -> None:
                try:
                    controller.stop()
                except Exception:
                    pass
            threading.Thread(target=_stop, daemon=True,
                             name="nova-call-stop").start()
        self.orb.set_audio_level(0.0)
        self.orb.set_state("idle")
        self.start_btn.setEnabled(True)

    def _end_call(self) -> None:
        self._cleanup_call()
        self.status.setText("Call ended.")
        self.close()

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt naming
        if self._started or self._starting or self._voice is not None:
            self._cleanup_call()
            self.status.setText("Call ended.")
        super().closeEvent(event)
