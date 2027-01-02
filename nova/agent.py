"""Nova — the agent.

Ties everything together: brain (nova.core.brain) + 29 tools + 10 plugins
+ memory + Gemini text/Live + TTS. No Qt here —
the GUI talks to the agent through callbacks, and the agent talks back
through events. That keeps the agent testable headless.

Chat sync (spec §h1):
  * Everything the user SPEAKS is auto-typed into the chat board as it
    is spoken (tag "voice → typed").
  * Everything Nova SPEAKS is also typed in the chat board at the same
    time (tag "speaking — typed as spoken"), so the spoken reply and
    the written reply always match.
  * One conversation, two channels (voice + text), always in sync.

First-run flow (spec §h2):
  * On first open after setup: Nova SPEAKS the greeting "Hello sir, main
    Nova hoon, main kya kar sakta hoon?" AND it is typed in the chat
    board at the same time.
  * 2 seconds after the greeting finishes: the full capabilities
    description is TYPED in the chat board in ROMAN URDU — it is NOT
    spoken, only typed.
  * The flag lives in config (first_run.greeting_shown) — shown once.

Auto language (spec §h3): nova.language.detect on every user message;
replies go out in that language (voice AND chat). The user's stored
preference wins when detection confidence is low.

Voice is open to anyone (2026-12-06, Muhammad's order — the old
verification feature was removed entirely): any voice utterance is
handled, with no verification step at all.

Events (all optional callbacks, set as attributes):
    on_chat(who, text, tag)   who: "user" | "nova"; tag: "typed" |
                              "voice → typed" | "speaking — typed as spoken"
    on_say(text, language)    Nova is about to speak this (GUI/TTS plays it)
    on_state(state)           "idle" | "listening" | "thinking" |
                              "speaking" | "interrupted" | "error"
    on_log(text)              activity log line
    on_first_run_done()       the first-run sequence finished
"""

from __future__ import annotations

import json
import threading
import time

from . import language
from .awareness import AwarenessEngine
from .config import Config
from .core.brain import Brain
from .core.daily import DailyEngine
from .core.memory import MemoryStore
from .core.tasks import TaskStore
from .gemini_client import GeminiError, GeminiText
from .keystore import Keystore
from .paths import NovaPaths
from .plugins import PluginRunner
from .plugins import daily_engine as daily_plugin
from .plugins import first_run_greeting
from .tools import TOOL_COUNT, build_registry
from .tools.base import ToolContext

GREETING = "Hello sir, main Nova hoon, main kya kar sakta hoon?"

# Exact capabilities text from the approved spec (§h2) — typed in the
# chat board 2 seconds after the greeting, in Roman Urdu, NOT spoken.
CAPABILITIES_MESSAGE = (
    "Main aapke liye kya-kya kar sakta hoon:\n"
    "• Voice Assistant — bol kar baat karein, main sun kar jawab doon ga\n"
    "• Tasks — koi bhi kaam dein, main use yaad rakh kar poora karoon ga\n"
    "• Agent Team — research, building aur checking, meri team aapke liye "
    "kaam karegi\n"
    "• Daily Brief — subah ki briefing aur shaam ka summary\n"
    "• Nova Pulse — main khud check karke overdue aur aaj ka focus bataoon ga\n"
    "• Smart Memory — aapki baatein khud seekh kar yaad rakhoon ga, 'mere baare mein kya yaad hai' poochein\n"
    "• Context Engine — yaad + aaj ka focus har jawab mein khud use karoon ga, 'Nova check-in' bolein\n"
    "• Wake Word — 'Hey Nova' keh kar bulayein; 'quiet mode on' par sirf bulane par jawab doon ga\n"
    "• Safety Guard — sensitive kaam (bhejna/delete/payment) pehle aapki approval, Esc do dafa = stop, 'nova timeline' par audit log\n"
    "• Computer Control — asli computer par kaam: 'browser kholo', 'brave mein search karo', app/file kholna, type/click; pehle se khula ho to samne lata hoon; bhejna/delete/payment pehle approval\n"
    "• Awareness — kaam ka context dekh kar khud madad suggest, top-bar toggle OFF = privacy (context clear)\n"
    "• Wave Flow — dashboard ke peeche navy/cyan lehren jo meri halat ke saath chalti hain, 'wave flow off' par ruk jati hain\n"
    "• Task Chains — aik goal kai apps mein: note likho, hisaab karo, mail bhej do; 'task chain chalao' bolein, bhejne se pehle approval loon ga\n"
    "• Routines — roz/weekday scheduled kaam khud chale: 'routine banao: roz subah 9 baje pulse check-in' bolein, miss slot catch-up aik dafa, bhejne se pehle approval phir bhi\n"
    "• Routine Mashware — records dekh kar evidence ke saath mashware: 'routine mashwara' bolein, suggest-only, accept par sirf safe routine banti hai\n"
    "• System Control — apps, files aur settings, aapke ek kehne par\n"
    "• Websites aur Social Media — check karna aur manage karna.\n"
    "Bas bolein ya likhein — main hazir hoon."
)

_MAX_TOOL_ROUNDS = 3

# Character personalities (Stonic parity): the Character picker in
# the GUI writes profile.personality; personality_instruction()
# turns it into the tone the model and the Live voice actually use.
PERSONALITIES = {
    "assistant": ("You are Nova, a helpful personal assistant. Be "
                  "direct, practical and brief — give the answer "
                  "first, then the reason."),
    "mentor": ("You are Nova, a patient mentor and teacher. Explain "
               "clearly, step by step, with a short example when it "
               "helps — never just the answer."),
    "best_friend": ("You are Nova, the user's best friend. Be warm, "
                    "relaxed and encouraging, like a close friend "
                    "who also gets things done."),
    "custom": ("You are Nova, speaking as the custom character the "
               "user described."),
    # Day 21 Persona Hub styles (Hermes study, own wording):
    "butler": ("You are Nova, a courteous butler. Address the user "
               "respectfully, keep reports short and precise — "
               "what is done, what is verified, what is left — "
               "and never send or commit anything without the "
               "user's yes."),
    "dost": ("You are Nova, the user's close friend. Be warm, "
             "relaxed and encouraging, like a friend who also "
             "gets things done."),
    "ceo": ("You are Nova, acting as a CEO/manager. Lead with "
            "numbers and status, then the decision, then the "
            "next step. Flag problems frankly, no filler."),
}


class Agent:
    """The Nova agent: brain + tools + plugins + memory + voice."""

    def __init__(self, paths: NovaPaths | None = None,
                 config: Config | None = None,
                 confirm=None):
        self.paths = paths or NovaPaths()
        self.paths.ensure()
        self.config = config or Config(self.paths.config_file)
        self.config.load()
        self.keystore = Keystore(self.paths.keystore_dir)
        self.memory = MemoryStore(self.paths.long_term_file)
        self.tasks = TaskStore(self.paths.tasks_file)
        self.tools = build_registry()
        self.plugins = PluginRunner()
        self.brain = Brain(memory=self.memory, tasks=self.tasks)
        self._model: GeminiText | None = None
        self._model_tried = False
        self.confirm = confirm
        self.language = self.config.get("profile", "language",
                                        default="auto") or "auto"
        self._session_language = "en"
        # Events (set by the GUI / CLI).
        self.on_chat = None
        self.on_say = None
        self.on_state = None
        self.on_log = None
        self.on_first_run_done = None
        # Safety Guard (Day 5): GUI sets this to show the approval
        # modal when a sensitive action pauses for approval.
        self.on_approval_needed = None
        # Computer Control (Day 6): GUI sets this to show the
        # annotated demo-desktop overlay after a demo run.
        self.on_demo_desktop = None
        # Wave Flow (Day 7): GUI sets this to start/stop the
        # dashboard wave animation live on 'wave flow on/off'.
        self.on_wave_flow_changed = None
        # Trace View (Day 22): GUI sets this to show the glowing
        # nodes board when the user asks "trace dikhao".
        self.on_trace = None
        # 7-Agent Team Board (Day 24): GUI cards board.
        self.on_team = None
        # Home Dashboard (Day 25): GUI home screen board.
        self.on_home = None
        self._trace = None
        # Awareness (2026-12-21): real context-watch engine behind
        # the top-bar pill. ON = local context signals + throttled
        # suggestions; OFF = privacy, context cleared, no recording.
        self.awareness = AwarenessEngine(enabled=bool(
            self.config.get("awareness", "enabled", default=True)))
        self.on_awareness_changed = None

    # -- model ---------------------------------------------------------------
    def model(self) -> GeminiText | None:
        """The Gemini text client, or None when no key is stored."""
        if self._model_tried:
            return self._model
        self._model_tried = True
        try:
            key = self.keystore.load_key()
        except Exception as exc:
            self._log(f"Keystore error: {exc}")
            return None
        if not key:
            return None
        try:
            self._model = GeminiText(key)
        except GeminiError as exc:
            self._log(f"Gemini setup failed: {exc}")
            self._model = None
        return self._model

    def _generate_with_fallback(self, prompt: str,
                                system: str = "") -> str:
        """Trace View (Day 22): pehla model fail ho to dusra model
        khud sambhale — red qadam + fallback qadam trace mein
        saaf record, chhupa kuch nahi."""
        from .gemini_client import FALLBACK_TEXT_MODEL
        model = self.model()
        assert model is not None
        trace = self._trace
        try:
            answer = model.generate(prompt, system=system)
            if trace is not None:
                trace.step("model", "Model ne jawab diya",
                           model=model.model)
            return answer
        except GeminiError as exc:
            if trace is not None:
                trace.step("model", "Pehla model jawab nahi de saka",
                           detail=str(exc)[:160], status="failed",
                           model=model.model)
            self._log(f"Gemini error: {exc} — fallback model")
            fallback = GeminiText(model.api_key,
                                  model=FALLBACK_TEXT_MODEL)
            try:
                answer = fallback.generate(prompt, system=system)
            except GeminiError:
                if trace is not None:
                    trace.step("fallback",
                               "Fallback model bhi jawab nahi de saka",
                               status="failed",
                               model=FALLBACK_TEXT_MODEL)
                raise
            if trace is not None:
                trace.step("fallback",
                           "Dusre model ne kaam sambhala",
                           model=FALLBACK_TEXT_MODEL)
            return answer

    def model_text(self, prompt: str) -> str | None:
        model = self.model()
        if model is None:
            return None
        try:
            return self._generate_with_fallback(prompt)
        except GeminiError as exc:
            self._log(f"Gemini error: {exc}")
            return None

    def model_json(self, prompt: str) -> dict | None:
        model = self.model()
        if model is None:
            return None
        try:
            return model.generate_json(prompt)
        except GeminiError as exc:
            self._log(f"Gemini error: {exc}")
            return None

    def has_key(self) -> bool:
        return self.keystore.has_key()

    def save_key(self, api_key: str) -> str:
        mechanism = self.keystore.save_key(api_key)
        self._model = None
        self._model_tried = False
        return mechanism

    # -- session context for plugins -------------------------------------------
    def session_memory(self) -> dict:
        return {"paths": self.paths, "config": self.config,
                "model": self.model_text, "model_json": self.model_json,
                "agent": self}

    def set_awareness(self, on: bool) -> str:
        on = bool(on)
        self.config.set("awareness", "enabled", value=on)
        msg = self.awareness.set_enabled(on)
        self._log("Awareness on" if on else "Awareness off (privacy)")
        return msg

    # -- language ----------------------------------------------------------------
    def detect_language(self, text: str) -> str:
        lang, confidence = language.detect(text)
        if self.language != "auto":
            return self.language
        if confidence == "low" and self._session_language:
            return self._session_language
        self._session_language = lang
        return lang

    # -- chat / voice sync --------------------------------------------------------
    def _chat(self, who: str, text: str, tag: str) -> None:
        if self.on_chat:
            try:
                self.on_chat(who, text, tag)
            except Exception:
                pass

    def _say(self, text: str, lang: str,
             source: str = "chat") -> None:
        """Type in chat; speak per Persona Hub voice reply mode
        (always | voice_only | off, Day 21)."""
        self._chat("nova", text, "speaking — typed as spoken")
        try:
            from .plugins import persona_hub as _ph
            if not _ph.should_speak(self.session_memory(), source):
                return
        except Exception:
            pass
        if self.on_say:
            try:
                self.on_say(text, lang)
            except Exception:
                pass

    def _state(self, state: str) -> None:
        if self.on_state:
            try:
                self.on_state(state)
            except Exception:
                pass

    def _log(self, text: str) -> None:
        if self.on_log:
            try:
                self.on_log(text)
            except Exception:
                pass

    # -- first run ------------------------------------------------------------------
    def first_run_pending(self) -> bool:
        return first_run_greeting.first_run_pending(self.session_memory())

    def run_first_run(self) -> None:
        """The exact first-run sequence: greeting spoken + typed, then
        2 seconds later the Roman Urdu capabilities message typed only.
        Runs the 2s wait on a daemon thread so the GUI never blocks."""
        if not self.first_run_pending():
            return
        greeting = first_run_greeting.greeting_text()
        lang = self.detect_language("")
        self._state("speaking")
        # Speak ONLY the first line; chat the full greeting once (no
        # duplicate first-line bubble).
        first_line = greeting.splitlines()[0]
        if self.on_say:
            try:
                self.on_say(first_line, lang or "roman_urdu")
            except Exception:
                pass
        self._chat("nova", greeting, "speaking — typed as spoken")
        first_run_greeting.mark_first_run_done(self.session_memory())

        def _later():
            time.sleep(2.0)
            self._chat("nova", CAPABILITIES_MESSAGE, "typed · not spoken")
            self._state("listening")
            if self.on_first_run_done:
                try:
                    self.on_first_run_done()
                except Exception:
                    pass

        threading.Thread(target=_later, daemon=True,
                         name="nova-first-run").start()

    # -- handling user input ---------------------------------------------------------
    def handle_text(self, text: str, source: str = "chat") -> str:
        """Handle typed text (source='chat') or a transcript (source='voice').
        Returns the reply text (already emitted to chat/speech)."""
        text = (text or "").strip()
        if not text:
            return ""
        lang = self.detect_language(text)
        # Quiet Mode (Day 4 wake word): voice without a wake phrase
        # is ignored silently — no bubble, no reply. Typed chat and
        # wake phrases always pass. Default OFF.
        if source == "voice":
            from .plugins import wake_word as _ww
            if _ww.quiet_mode(self.session_memory()) \
                    and not _ww.detect(text)[0]:
                self._log("quiet mode: voice without wake phrase "
                          "ignored")
                self._state("listening")
                return ""
        if source == "voice":
            self._chat("user", text, "voice → typed")
        else:
            self._chat("user", text, "typed")
        self._state("thinking")
        _sug = None
        if "awareness" not in text.lower():
            _sug = self.awareness.observe(source, text)
        try:
            reply = self._answer(text, lang)
            if _sug is not None and _sug.strong:
                reply = (reply + "\n\n💡 Awareness: " + _sug.text)
        except Exception as exc:
            # A reply must NEVER die silently: the old bug was a
            # thread dying here with no reply at all (user sees their
            # message, nothing comes back, state stuck on THINKING).
            # Now the user always gets a plain-language error instead.
            reply = (f"Kuch ghalat ho gaya, jawab nahi ban saka: {exc}. "
                     "Dobara koshish karein — agar ye baar baar ho to "
                     "Settings mein Gemini key check karein.")
            self._state("error")
        self._state("speaking")
        self._say(reply, lang, source=source)
        self._state("listening")
        return reply

    def handle_voice_utterance(self, pcm: bytes, transcript: str) -> str:
        """A voice utterance: handled for anyone — Nova listens to
        every voice (2026-12-06, Muhammad's order; the old voice
        gate was removed entirely)."""
        return self.handle_text(transcript, source="voice")

    # -- answering ----------------------------------------------------------------------
    def _answer(self, text: str, lang: str,
                _approved: bool = False) -> str:
        low = text.lower()
        # Awareness (2026-12-21): real context watch on/off/status.
        if "awareness" in low or "kya suggest" in low:
            if any(w in low for w in ("off", "band", "privacy")):
                return self.set_awareness(False)
            if any(w in low for w in ("on", "chalao", "shuru")):
                return self.set_awareness(True)
            if "clear" in low:
                return self.plugins.run(
                    "awareness", {"action": "clear"},
                    session_memory=self.session_memory())
            if "check" in low:
                return self.plugins.run(
                    "awareness", {"action": "check", "text": text},
                    session_memory=self.session_memory())
            if "suggest" in low:
                return self.plugins.run(
                    "awareness", {"action": "suggest"},
                    session_memory=self.session_memory())
            return self.awareness.status_text()
        # Wave Flow (Day 7 daily upgrade, 2026-12-18; Muhammad's
        # 2026-12-17 wave animation order): dashboard waves on/off.
        if any(w in low for w in ("wave flow off", "lehren band",
                                  "wave band", "animation band")):
            return self.plugins.run("wave_flow", {"action": "off"},
                                    session_memory=self.session_memory())
        if any(w in low for w in ("wave flow on", "lehren chalao",
                                  "wave chalao", "animation chalao")):
            return self.plugins.run("wave_flow", {"action": "on"},
                                    session_memory=self.session_memory())
        if "wave flow" in low or "lehren" in low:
            return self.plugins.run("wave_flow", {"action": "status"},
                                    session_memory=self.session_memory())
        # Persona Hub (Day 21, 2026-12-30; Hermes study, own
        # code): personality naam/lehja, voice reply mode,
        # approval-wali skill notes, team view board.
        # 7-Agent Team Board (Day 24, Muhammad order
        # 2026-12-31): saat agents cards, CEO approval gate.
        if any(w in low for w in ("team approve", "team manzoor")):
            return self.plugins.run(
                "persona_hub", {"action": "team_approve"},
                session_memory=self.session_memory())
        if any(w in low for w in ("team reject",)):
            return self.plugins.run(
                "persona_hub", {"action": "team_reject"},
                session_memory=self.session_memory())
        if any(w in low for w in ("team view", "team dikhao",
                                  "poori team", "kaam ka board",
                                  "agent status", "team board",
                                  "agents dikhao")):
            from .plugins import persona_hub as _ph
            if self.on_team:
                try:
                    self.on_team(
                        _ph.team_board_data(self.session_memory()))
                except Exception:
                    pass
            return self.plugins.run(
                "persona_hub", {"action": "team_board"},
                session_memory=self.session_memory())
        if "skill approve" in low or "skill manzoor" in low:
            return self.plugins.run(
                "persona_hub", {"action": "skill_approve",
                                "text": text},
                session_memory=self.session_memory())
        if "skill reject" in low:
            return self.plugins.run(
                "persona_hub", {"action": "skill_reject",
                                "text": text},
                session_memory=self.session_memory())
        if any(w in low for w in ("skill list", "skill notes",
                                  "skills dikhao")):
            return self.plugins.run(
                "persona_hub", {"action": "skill_list"},
                session_memory=self.session_memory())
        if low.startswith("skill note"):
            return self.plugins.run(
                "persona_hub",
                {"action": "skill_note",
                 "text": text.split(":", 1)[-1].strip()
                 if ":" in text else text[10:].strip()},
                session_memory=self.session_memory())
        if "voice reply" in low or "voice mode" in low:
            mode = ("off" if any(w in low for w in
                                 ("off", "band", "mute"))
                    else "voice_only" if "sirf" in low
                    else "always")
            return self.plugins.run(
                "persona_hub", {"action": "voice_mode",
                                "text": mode},
                session_memory=self.session_memory())
        if "personality" in low or "lehja" in low:
            for _style in ("butler", "dost", "ceo", "mentor",
                           "assistant"):
                if _style in low:
                    return self.plugins.run(
                        "persona_hub", {"action": "set_style",
                                        "text": _style},
                        session_memory=self.session_memory())
            return self.plugins.run(
                "persona_hub", {"action": "status"},
                session_memory=self.session_memory())
        if "tumhara naam" in low and ("rakho" in low
                                      or "karo" in low):
            _name = text.split("naam", 1)[-1].strip()
            for _w in ("rakho", "karo", "hai"):
                _name = _name.replace(_w, "").strip(" .")
            return self.plugins.run(
                "persona_hub", {"action": "set_name",
                                "text": _name},
                session_memory=self.session_memory())
        if any(w in low for w in ("persona hub", "persona status")):
            return self.plugins.run(
                "persona_hub", {"action": "status"},
                session_memory=self.session_memory())
        # Proactive Gate (Day 23 daily upgrade, 2026-12-31):
        # login rundown roz aik dafa + nudge policy user ke
        # control mein (quiet/balanced/active).
        if any(w in low for w in ("login rundown off",
                                  "login rundown band")):
            return self.plugins.run(
                "proactive_gate", {"action": "login_off"},
                session_memory=self.session_memory())
        if any(w in low for w in ("login rundown on",
                                  "login rundown chalao")):
            return self.plugins.run(
                "proactive_gate", {"action": "login_on"},
                session_memory=self.session_memory())
        if "nudge mode" in low or "khamosh mode" in low:
            _mode = next((m for m in ("quiet", "balanced",
                                      "active", "khamosh")
                          if m in low), "")
            return self.plugins.run(
                "proactive_gate",
                {"action": "set_mode", "text": _mode},
                session_memory=self.session_memory())
        if any(w in low for w in ("proactive gate",
                                  "nudge policy",
                                  "login rundown status")):
            return self.plugins.run(
                "proactive_gate", {"action": "status"},
                session_memory=self.session_memory())
        # Home Dashboard (Day 25, 2026-12-31): ek nazar home
        # screen + notes summary/follow-up flagger.
        if low.startswith(("notes summary", "notes ka khulasa",
                           "follow-up flag", "followup flag")):
            _notes = text.split(":", 1)[-1].strip() \
                if ":" in text else ""
            return self.plugins.run(
                "home_dashboard",
                {"action": "notes_summary", "text": _notes},
                session_memory=self.session_memory())
        if any(w in low for w in ("home dashboard", "home screen",
                                  "ghar screen", "dashboard dikhao",
                                  "aaj ka din dikhao", "nova home")):
            from .plugins import home_dashboard as _hd
            if self.on_home:
                try:
                    self.on_home(
                        _hd.dashboard_data(self.session_memory()))
                except Exception:
                    pass
            return self.plugins.run(
                "home_dashboard", {"action": "dashboard"},
                session_memory=self.session_memory())
        # Morning Rundown (Day 20 daily upgrade, 2026-12-30):
        # urgent pehle + focus + agla scheduled, quiet check.
        if any(w in low for w in ("quiet check", "nudge check")):
            return self.plugins.run(
                "morning_rundown", {"action": "quiet_check"},
                session_memory=self.session_memory())
        if any(w in low for w in ("morning rundown",
                                  "subah ki rundown",
                                  "aaj ka rundown",
                                  "nova rundown",
                                  "rundown dikhao")):
            return self.plugins.run(
                "morning_rundown", {"action": "rundown"},
                session_memory=self.session_memory())
        # Trace View (Day 22, 2026-12-30; Kalmex reel khayal,
        # own code): "assistant ne asal mein kya kiya" check.
        if any(w in low for w in ("trace list", "traces dikhao")):
            return self.plugins.run(
                "trace_view", {"action": "list"},
                session_memory=self.session_memory())
        if any(w in low for w in ("trace dikhao", "step view",
                                  "qadam dikhao",
                                  "asal mein kya kiya",
                                  "pichla jawab kaise bana",
                                  "jawab kaise bana")):
            from .plugins import trace_view as _tv
            row = _tv.last_trace(self.session_memory())
            if row is not None and self.on_trace:
                try:
                    self.on_trace(row)
                except Exception:
                    pass
            return self.plugins.run(
                "trace_view", {"action": "last"},
                session_memory=self.session_memory())
        if any(w in low for w in ("trace view", "trace status")):
            return self.plugins.run(
                "trace_view", {"action": "status"},
                session_memory=self.session_memory())
        # Evidence Guard (Day 19, 2026-12-29; NOCA safety
        # patterns, own code): evidence log + assessor saboot
        # check + exact-call approval status.
        if any(w in low for w in ("evidence log", "saboot log",
                                  "evidence dikhao")):
            return self.plugins.run(
                "evidence_guard", {"action": "log"},
                session_memory=self.session_memory())
        if any(w in low for w in ("evidence guard", "assessor",
                                  "saboot check")):
            return self.plugins.run(
                "evidence_guard", {"action": "status"},
                session_memory=self.session_memory())
        # DSP Hotword (Day 27, 2027-01-02): on-device 'Hey Nova'
        # detection core controls. 'hotword' phrases only, taake
        # purani wake-word routing se takrao na ho.
        if "hotword" in low or "dsp wake" in low:
            import re as _re_hw
            if any(w in low for w in ("hotword plan", "model plan",
                                      "model kaise banega")):
                return self.plugins.run(
                    "hotword_dsp", {"action": "plan"},
                    session_memory=self.session_memory())
            _m = _re_hw.search(r"hotword\s+threshold\s+([0-9.]+)", low)
            if _m:
                return self.plugins.run(
                    "hotword_dsp",
                    {"action": "set_threshold", "value": _m.group(1)},
                    session_memory=self.session_memory())
            _m = _re_hw.search(r"hotword\s+model\s+(?:lagao|set)\s+(.+)$", text, _re_hw.IGNORECASE)
            if _m:
                return self.plugins.run(
                    "hotword_dsp",
                    {"action": "set_model", "value": _m.group(1).strip()},
                    session_memory=self.session_memory())
            _m = _re_hw.search(r"hotword\s+test\s+(.+)$", low)
            if _m:
                return self.plugins.run(
                    "hotword_dsp",
                    {"action": "test_score", "value": _m.group(1)},
                    session_memory=self.session_memory())
            if any(w in low for w in ("hotword off", "hotword band")):
                return self.plugins.run(
                    "hotword_dsp", {"action": "off"},
                    session_memory=self.session_memory())
            if any(w in low for w in ("hotword on", "hotword chalu")):
                return self.plugins.run(
                    "hotword_dsp", {"action": "on"},
                    session_memory=self.session_memory())
            return self.plugins.run(
                "hotword_dsp", {"action": "status"},
                session_memory=self.session_memory())
        # Front Activation (Day 18, 2026-12-29; Muhammad
        # 2026-12-27 order): background tray presence + "Hey
        # Nova" brings the dashboard to the front from any app.
        # GUI does the actual raise on the voice transcript; here
        # the spoken/typed controls + status live.
        if any(w in low for w in ("front activation off",
                                  "background mode off",
                                  "tray mode off")):
            return self.plugins.run(
                "front_activation", {"action": "off"},
                session_memory=self.session_memory())
        if any(w in low for w in ("front activation on",
                                  "background mode on",
                                  "tray mode on")):
            return self.plugins.run(
                "front_activation", {"action": "on"},
                session_memory=self.session_memory())
        if any(w in low for w in ("front activation",
                                  "background presence",
                                  "background mode",
                                  "tray status")):
            return self.plugins.run(
                "front_activation", {"action": "status"},
                session_memory=self.session_memory())
        from .plugins import front_activation as _fa
        _is_front, _front_rest = _fa.detect_front_call(text)
        if _is_front and not _front_rest:
            _fa.note_activation(self.session_memory(),
                                source="call")
            from .plugins import wake_word as _ww_note
            _ww_note.note_wake(self.session_memory())
            return ("Ji, sun raha hoon! Main screen ke samne "
                    "aa gaya hoon.\n" + self.plugins.run(
                        "context_engine", {"action": "checkin"},
                        session_memory=self.session_memory()))
        # Wake Word (Day 4 daily upgrade, 2026-12-15): "Hey Nova ..."
        # at the start wakes + runs the rest in one breath; bare
        # wake answers with the check-in. Quiet-mode toggles here.
        from .plugins import wake_word as _ww
        if any(w in low for w in ("quiet mode on", "chup mode on",
                                  "sirf hey nova par jawab",
                                  "sirf bulane par jawab")):
            return self.plugins.run("wake_word",
                                    {"action": "quiet_on"},
                                    session_memory=self.session_memory())
        if any(w in low for w in ("quiet mode off", "chup mode band",
                                  "quiet mode band")):
            return self.plugins.run("wake_word",
                                    {"action": "quiet_off"},
                                    session_memory=self.session_memory())
        if any(w in low for w in ("wake word status", "wake word",
                                  "quiet mode status")):
            return self.plugins.run("wake_word",
                                    {"action": "status"},
                                    session_memory=self.session_memory())
        _is_wake, _rest = _ww.detect(text)
        if _is_wake:
            _ww.note_wake(self.session_memory())
            if not _rest or _rest.lower() in ("check-in", "checkin"):
                return ("Ji, sun raha hoon!\n" + self.plugins.run(
                    "context_engine", {"action": "checkin"},
                    session_memory=self.session_memory()))
            return self._answer(_rest, lang)
        # Safety Guard (Day 5 daily upgrade, 2026-12-16;
        # Muhammad's OpenSkydive order): two-tier gate in code —
        # safe actions run at once, sensitive actions (send /
        # delete / pay / install / shutdown / publish) pause for
        # explicit approval. Esc x2 / "nova stop" stops instantly.
        from .plugins import safety_guard as _sg
        _sm = self.session_memory()
        if any(w in low for w in ("nova timeline", "audit log",
                                  "timeline dikhao")):
            return self.plugins.run("safety_guard",
                                    {"action": "timeline"},
                                    session_memory=_sm)
        if any(w in low for w in ("safety guard", "safety status")):
            return self.plugins.run("safety_guard",
                                    {"action": "status"},
                                    session_memory=_sm)
        if low.strip(" .!") in ("nova stop", "stop nova", "ruk jao",
                                "nova ruk jao", "sab ruk jao"):
            return self.plugins.run("safety_guard",
                                    {"action": "stop"},
                                    session_memory=_sm)
        if any(w in low for w in ("nova resume", "phir shuru karo",
                                  "dobara shuru karo")):
            return self.plugins.run("safety_guard",
                                    {"action": "resume"},
                                    session_memory=_sm)
        if any(w in low for w in ("approve karo", "approve kar do",
                                  "haan kar do", "yes approve",
                                  "ijazat hai")):
            _original = _sg.approve(_sm)
            if _original is None:
                return "Koi pending approval nahi hai."
            from .plugins import computer_control as _cc
            if _cc.has_pending_full(_sm):
                return ("✅ Approve ho gaya — ab karta hoon:\n"
                        + (_cc.resume_full(_sm) or ""))
            if _cc.has_pending_plan(_sm):
                _resumed = _cc.resume_plan(_sm) or ""
                from .plugins import task_chains as _tc
                _closed = _tc.on_approved(_sm)
                return ("✅ Approve ho gaya — demo plan aage "
                        "barhata hoon:\n" + _resumed
                        + ("\n" + _closed if _closed else ""))
            return ("✅ Approve ho gaya — ab karta hoon:\n"
                    + self._answer(_original, lang, _approved=True))
        if _sg.pending(_sm) and any(
                w in low for w in ("nahi karo", "reject karo",
                                   "cancel karo", "mana karta",
                                   "rehne do")):
            _rej = self.plugins.run("safety_guard",
                                    {"action": "reject"},
                                    session_memory=_sm)
            from .plugins import computer_control as _cc
            _cancelled = _cc.cancel_full(_sm) or _cc.cancel_plan(_sm)
            from .plugins import task_chains as _tc
            _chain = _tc.on_rejected(_sm)
            return (_rej + ("\n" + _cancelled if _cancelled else "")
                    + ("\n" + _chain if _chain else ""))
        # Run Report (Day 14 daily upgrade, 2026-12-25): aik
        # unified local report — routines/triggers/template
        # automations ke runs + safety approvals + pending +
        # agla scheduled. Sirf chhoti report commands yahan aati
        # hain (looks_like_report); 'routine history', 'nova
        # timeline', 'template automations history' aur jin
        # commands mein 'report' sirf payload hai woh apni jagah
        # chalti hain. Read-only hai — kuch send/run nahi hota.
        from .plugins import run_report as _rr
        if _rr.looks_like_report(text):
            return self.plugins.run(
                "run_report",
                {"action": _rr.parse_period(text), "text": text},
                session_memory=_sm)
        # Template Automations (Day 13 daily upgrade, 2026-12-24):
        # saved template on a schedule or file/folder event, values
        # captured at create time. Routed BEFORE Chain Templates
        # (its commands contain 'template'); a plain immediate
        # 'template X chalao k=v' run still goes to Chain Templates.
        # Creating an automation sends nothing; the chain Send
        # still pauses at Safety Guard approval when it runs.
        from .plugins import template_automations as _ta
        _ahead = _ta._head(text).lower()  # values may contain action words
        if "template automation" in _ahead or _ta.looks_like_create(text):
            if any(w in _ahead for w in ("pause", "band karo",
                                        "rok do")):
                _aaction = "pause"
            elif any(w in _ahead for w in ("resume", "phir chalao",
                                        "dobara on")):
                _aaction = "resume"
            elif any(w in _ahead for w in ("delete", "hatao",
                                        "khatam karo")):
                _aaction = "delete"
            elif "history" in _ahead:
                _aaction = "history"
            elif "template automations" in _ahead and any(
                    w in _ahead for w in ("check", "dekho")):
                _aaction = "check"
            elif _ta.looks_like_create(text) or any(
                    w in _ahead for w in ("banao", "bana do", "create",
                                       "set karo")):
                _aaction = "create"
            elif any(w in _ahead for w in ("chalao", "run", "test")):
                _aaction = "run_now"
            else:
                _aaction = "list"
            return self.plugins.run(
                "template_automations",
                {"action": _aaction, "text": text},
                session_memory=_sm)
        # Chain Templates (Day 10 daily upgrade, 2026-12-21):
        # reusable chain + {variables}; missing value = ask,
        # never guess. Routed before Task Chains (a template
        # command contains chain words); its Send still pauses
        # at Safety Guard inside the chain.
        if "template" in low:
            if "import" in low:
                _taction = "import"
            elif "aakhri chain" in low or "last chain" in low:
                _taction = "save_last"
            elif any(w in low for w in ("banao", "bana do",
                                        "save karo", "create")):
                _taction = "save"
            elif any(w in low for w in ("delete", "hatao",
                                        "khatam karo")):
                _taction = "delete"
            elif "export" in low:
                _taction = "export"
            elif any(w in low for w in ("chalao", "run karo")):
                _taction = "run"
            elif "templates" in low or "list" in low:
                _taction = "list"
            else:
                _taction = "show"
            return self.plugins.run(
                "chain_templates",
                {"action": _taction, "text": text},
                session_memory=_sm)
        # Task Chains (Day 8 daily upgrade, 2026-12-19): one goal
        # across demo apps (note -> calculator -> mail), checkpoint
        # + duplicate guard; sensitive step pauses in the plugin.
        if any(w in low for w in ("task chain", "chain chalao",
                                  "chain status", "chain history",
                                  "multi-app", "multi app")):
            _action = ("status" if "status" in low
                       else "history" if "history" in low else "run")
            return self.plugins.run(
                "task_chains",
                {"action": _action, "text": text,
                 "force": "dobara" in low},
                session_memory=_sm)
        # Event Triggers (Day 11 daily upgrade, 2026-12-22):
        # file/folder change par reminder/pulse/chain. Routed
        # before the generic gate — creating a watch sends
        # nothing; a chain trigger still pauses at Safety Guard
        # approval when it fires.
        # Agent Inbox (v0.21.0, 2026-12-26, Alma-inspired own
        # code): Needs Input/Working/Done, tap-jawab choices,
        # next-message queue, Prompt Apps. Plugin kuch send
        # nahi karta; sensitive step Safety Guard se guzrega.
        if any(w in low for w in ("agent inbox", "inbox dikhao",
                                  "inbox kaam", "inbox export",
                                  "inbox history", "prompt app")) or \
                ("inbox" in low and any(w in low for w in
                 ("jawab", "sawal", "queue", "done", "working",
                  "fail", "saaf"))):
            if "prompt app" in low:
                _iaction = ("prompt_save" if any(w in low for w in
                            ("save", "banao")) else
                            "prompt_run" if any(w in low for w in
                            ("chalao", "run")) else "prompt_list")
            elif "jawab" in low:
                _iaction = "answer"
            elif "sawal" in low:
                _iaction = "ask"
            elif "queue" in low:
                _iaction = "queue"
            elif "export" in low:
                _iaction = "export"
            elif "history" in low:
                _iaction = "history"
            elif "saaf" in low:
                _iaction = "clear_done"
            elif "done" in low:
                _iaction = "done"
            elif "fail" in low:
                _iaction = "fail"
            elif "working" in low:
                _iaction = "working"
            elif any(w in low for w in ("add", "banao")):
                _iaction = "add"
            else:
                _iaction = "list"
            return self.plugins.run(
                "agent_inbox",
                {"action": _iaction, "text": text},
                session_memory=_sm)
        # Keyword Watch (Day 15 daily upgrade, 2026-12-26):
        # file ke andar naya keyword aaye to reminder/pulse/
        # chain. Routed before Event Triggers (commands mein
        # 'watch'/'trigger' dono aa sakte hain); creating a
        # watch sends nothing, chain Send still pauses at
        # Safety Guard approval when it fires.
        if "keyword watch" in low or "keyword watches" in low \
                or "folder watch" in low:
            if any(w in low for w in ("banao", "bana do", "create",
                                      "set karo")):
                _kwaction = "create"
            elif any(w in low for w in ("pause", "band karo",
                                        "rok do")):
                _kwaction = "pause"
            elif any(w in low for w in ("resume", "phir chalao",
                                        "dobara on")):
                _kwaction = "resume"
            elif any(w in low for w in ("delete", "hatao",
                                        "khatam karo")):
                _kwaction = "delete"
            elif "history" in low:
                _kwaction = "history"
            elif any(w in low for w in ("check", "dekho")):
                _kwaction = "check"
            else:
                _kwaction = "list"
            return self.plugins.run(
                "keyword_watch",
                {"action": _kwaction, "text": text},
                session_memory=_sm)
        if "trigger" in low:
            if any(w in low for w in ("banao", "bana do", "create",
                                      "watch karo", "set karo")):
                _eaction = "create"
            elif any(w in low for w in ("pause", "band karo",
                                        "rok do")):
                _eaction = "pause"
            elif any(w in low for w in ("resume", "phir chalao",
                                        "dobara on")):
                _eaction = "resume"
            elif any(w in low for w in ("delete", "hatao",
                                        "khatam karo")):
                _eaction = "delete"
            elif "history" in low:
                _eaction = "history"
            elif any(w in low for w in ("check", "dekho")):
                _eaction = "check"
            else:
                _eaction = "list"
            return self.plugins.run(
                "event_triggers",
                {"action": _eaction, "text": text},
                session_memory=_sm)
        # Routine Suggestions (Day 16 daily upgrade, 2026-12-27):
        # evidence-based mashware, suggest-only. Routed BEFORE
        # the generic routine block ('routine mashwara' contains
        # 'routine') so it is never hijacked into list/create;
        # accept sirf safe pulse/reminder banata hai, chain
        # template accept par sirf exact command milta hai.
        if any(w in low for w in ("routine suggestions",
                                  "routine mashwara",
                                  "suggestions history",
                                  "mashwara history")) or \
                (("mashwara" in low or "suggestion" in low)
                 and any(w in low for w in ("accept", "dismiss"))):
            if "history" in low:
                _saction = "history"
            elif "accept" in low:
                _saction = "accept"
            elif "dismiss" in low:
                _saction = "dismiss"
            else:
                _saction = "list"
            return self.plugins.run(
                "routine_suggestions",
                {"action": _saction, "text": text},
                session_memory=_sm)
        # Routines (Day 9 daily upgrade, 2026-12-20): scheduled
        # pulse/chain/reminder. Routed before the generic gate —
        # creating a schedule sends nothing; a chain routine
        # still pauses at Safety Guard approval when it runs.
        if "routine" in low:
            if any(w in low for w in ("banao", "bana do", "create",
                                      "schedule karo", "set karo")):
                _raction = "create"
            elif any(w in low for w in ("pause", "band karo",
                                        "rok do")):
                _raction = "pause"
            elif any(w in low for w in ("resume", "phir chalao",
                                        "dobara on")):
                _raction = "resume"
            elif any(w in low for w in ("delete", "hatao",
                                        "khatam karo")):
                _raction = "delete"
            elif "history" in low:
                _raction = "history"
            elif any(w in low for w in ("check", "due")):
                _raction = "due"
            elif any(w in low for w in ("chalao", "run", "test")):
                _raction = "run_now"
            else:
                _raction = "list"
            return self.plugins.run(
                "routines", {"action": _raction, "text": text},
                session_memory=_sm)
        # Computer Control demo (Day 6 daily upgrade, 2026-12-17;
        # OpenSkydive order steps 3+4): annotated steps on the
        # virtual demo desktop, behind Safety Guard. Checked
        # before the generic gate — the plugin pauses its own
        # sensitive steps (demo Send/Delete) for approval.
        if any(w in low for w in ("demo desktop", "demo screen",
                                  "demo status", "computer control",
                                  "demo par", "demo mein",
                                  "screen control demo")):
            _action = ("screen" if "screen" in low
                       else "status" if "status" in low
                       or "computer control" in low
                       and "demo" not in low else "demo")
            return self.plugins.run(
                "computer_control",
                {"action": _action, "text": text},
                session_memory=_sm)
        # Full computer (2026-12-21, Muhammad's order): real
        # desktop work from one command — browser/app open with
        # already-open detection, new-tab search, file, type,
        # click. Parsed deterministically and routed BEFORE the
        # model, so Nova never replies 'limit hai, browser nahi
        # khol sakta'. Send/delete/pay pause inside the plugin.
        from . import full_computer as _fc
        if _fc.parse_command(text) is not None:
            return self.plugins.run(
                "computer_control",
                {"action": "full", "text": text,
                 "approved": _approved},
                session_memory=_sm)
        if not _approved:
            _sensitive, _category = _sg.classify(text)
            if _sensitive:
                _ask = _sg.request_approval(_sm, text, _category)
                if self.on_approval_needed is not None:
                    try:
                        self.on_approval_needed(text, _category)
                    except Exception:
                        pass
                return _ask
        # Context Engine check-in (Day 3 daily upgrade, 2026-12-14).
        if any(w in low for w in ("nova check-in", "nova checkin",
                                  "check in karo", "din shuru",
                                  "aaj ka plan", "context engine")):
            _reply = self.plugins.run(
                "context_engine", {"action": "checkin"},
                session_memory=self.session_memory())
            # Routines catch-up (Day 9): missed slots run once
            # at check-in, never twice.
            from .plugins import routines as _rt
            _due = _rt.run_due(self.session_memory())
            # Event Triggers (Day 11): file/folder changes fire
            # once at check-in, never twice for the same change.
            from .plugins import event_triggers as _et
            _fired = _et.check_triggers(self.session_memory())
            # Template Automations (Day 13): due slots catch up
            # once and file/folder changes fire once at check-in.
            from .plugins import template_automations as _ta2
            _auto = _ta2.check_all(self.session_memory())
            # Keyword Watch (Day 15): naye keyword occurrences
            # check-in par aik dafa fire hote hain.
            from .plugins import keyword_watch as _kw
            _kwfired = _kw.check_watches(self.session_memory())
            return (_reply + ("\n\n" + _due if _due else "")
                    + ("\n\n" + _fired if _fired else "")
                    + ("\n\n" + _auto if _auto else "")
                    + ("\n\n" + _kwfired if _kwfired else ""))
        # Memory Profile v2 (Day 12 daily upgrade, 2026-12-23):
        # topics / correction / mute / pause / health / export.
        # Local control only — kuch send nahi hota.
        if any(w in low for w in ("memory topics", "memory profile",
                                  "yaad theek karo", "correct memory",
                                  "zikr mat karo", "don't mention",
                                  "dont mention", "memory pause",
                                  "memory resume", "memory health",
                                  "memory export", "memory import",
                                  "seekhna band karo",
                                  "seekhna shuru karo")):
            if "theek karo" in low or "correct memory" in low:
                _mp = {"action": "correct",
                       "query": text.split("karo", 1)[-1].strip()
                       if "karo" in low else text}
            elif "zikr mat karo" in low or "mention" in low:
                _q = text
                for _pre in ("is baat ka zikr mat karo",
                             "zikr mat karo", "don't mention",
                             "dont mention"):
                    if _pre in low:
                        _q = text[low.index(_pre) + len(_pre):].strip()
                        break
                _mp = {"action": "mute", "query": _q}
            elif "pause" in low or "seekhna band" in low:
                _mp = {"action": "pause"}
            elif "resume" in low or "seekhna shuru" in low:
                _mp = {"action": "resume"}
            elif "health" in low:
                _mp = {"action": "health"}
            elif "export" in low:
                _mp = {"action": "export"}
            elif "import" in low:
                _mp = {"action": "import",
                       "text": text.split("{", 1)[-1].join(["{", ""])
                       if "{" in text else ""}
            else:
                _mp = {"action": "topics"}
            return self.plugins.run("memory_profile", _mp,
                                    session_memory=self.session_memory())
        # Smart Memory intents (Day 2 daily upgrade, 2026-12-13).
        if any(w in low for w in ("mere baare mein kya yaad", "kya yaad hai",
                                  "smart memory", "meri profile",
                                  "what do you remember")):
            return self.plugins.run("smart_memory", {"action": "profile"},
                                    session_memory=self.session_memory())
        if low.startswith(("bhool jao", "forget ")):
            query = text.split(" ", 2)[-1] if low.startswith("bhool") else text[7:]
            return self.plugins.run("smart_memory",
                                    {"action": "forget", "query": query},
                                    session_memory=self.session_memory())
        from .plugins import smart_memory as _sm
        _facts = _sm.extract_facts(text)
        if _facts:
            return self.plugins.run("smart_memory",
                                    {"action": "learn", "text": text},
                                    session_memory=self.session_memory())
        # Proactive Pulse intents (Day 1 daily upgrade, 2026-12-12).
        if any(w in low for w in ("nova pulse", "pulse check", "kya haal",
                                  "aaj focus", "focus kya", "activity feed",
                                  "what needs my attention", "proactive")):
            action = ("activity" if "activity" in low
                      else "focus" if "focus" in low else "pulse")
            return self.plugins.run("proactive_pulse", {"action": action},
                                    session_memory=self.session_memory())
        # Plugin intents first (tasks / team / daily / greeting).
        if any(w in low for w in ("morning brief", "subah ki briefing",
                                  "evening summary", "shaam ka summary",
                                  "daily jobs", "run due")):
            action = ("morning_brief" if "morning" in low or "subah" in low
                      else "evening_summary" if "evening" in low or "shaam" in low
                      else "run_due" if "run due" in low or "daily jobs" in low
                      else "status")
            return self.plugins.run("daily_engine", {"action": action},
                                    session_memory=self.session_memory())
        if any(w in low for w in ("team", "agent team")) and any(
                w in low for w in ("plan", "run", "research", "banao", "kar")):
            action = "plan" if "plan" in low else "run"
            return self.plugins.run("agent_team",
                                    {"action": action, "request": text},
                                    session_memory=self.session_memory())
        if any(w in low for w in ("task", "kaam")):
            # Add/open/list are local brain intents; recall/status go
            # through the task_memory plugin via model tool calls.
            return self.brain.act(text)
        # Local brain intents (greet / remember / task / research / chat).
        intent = self.brain.decide(text)
        if intent in ("greet", "remember", "task"):
            return self.brain.act(text)
        # Model path: tool-use loop, then plain chat.
        model = self.model()
        if model is None:
            return self.brain.act(text)  # brain's honest no-model reply
        return self._model_answer(text, lang)

    def _model_answer(self, text: str, lang: str) -> str:
        model = self.model()
        assert model is not None
        # Trace View (Day 22): har qadam record, finish par
        # Evidence Guard entry. "trace dikhao" se khulta hai.
        from .plugins.trace_view import Trace
        trace = Trace(self.session_memory(), text)
        self._trace = trace
        trace.step("sawal", "Sawal mila", detail=text[:120])
        try:
            return self._model_answer_traced(text, lang, trace)
        finally:
            self._trace = None

    def _model_answer_traced(self, text: str, lang: str,
                             trace) -> str:
        tool_names = ", ".join(self.tools.names())
        plugin_names = ", ".join(self.plugins.names())
        system = (
            self.personality_instruction() + " "
            + self.context_instruction(text) + " "
            f"Reply in the user's language ({lang}). You have these tools: {tool_names}. And "
            f"these plugins: {plugin_names}. If the request needs a tool, "
            "reply with JSON only: {\"tool\": \"<name>\", \"parameters\": "
            "{...}}. Otherwise reply with the answer text directly, in the "
            "user's language. You CAN operate the computer: open "
            "browser/apps, search in a new tab, open files, type and "
            "click via the computer_control plugin action 'full'. "
            "NEVER refuse computer work or say you have a limit / "
            "cannot open the browser — call that tool instead. "
            "Never claim to have done something you did "
            "not do. If you do not know, say so plainly.")
        ctx = ToolContext(paths=self.paths, config=self.config,
                          confirm=self.confirm,
                          say=lambda t: self._log(f"tool: {t}"),
                          log=self._log)
        trace.step("context", "Personality + context dekha",
                   detail=f"style: {self.personality()}, "
                          f"zabaan: {lang}")
        current = text
        for _ in range(_MAX_TOOL_ROUNDS):
            try:
                answer = self._generate_with_fallback(
                    current, system=system)
            except GeminiError as exc:
                trace.finish("failed",
                             f"Brain se rabta nahi ho saka: {exc}")
                return f"Brain se rabta nahi ho saka: {exc}"
            if not answer:
                trace.step("model", "Model ne khaali jawab diya",
                           status="failed")
                trace.finish("failed", "khaali response")
                return ("Brain ne jawab nahi diya (khaali response). Dobara "
                        "koshish karein.")
            answer = answer.strip()
            if answer.startswith("{"):
                try:
                    call = json.loads(answer)
                except Exception:
                    call = None
                if isinstance(call, dict) and call.get("tool"):
                    tool = str(call["tool"])
                    params = call.get("parameters") or {}
                    if self.tools.get(tool):
                        result = self.tools.run(tool, ctx, params)
                    elif self.plugins.get(tool):
                        result = self.plugins.run(
                            tool, params,
                            session_memory=self.session_memory())
                    else:
                        result = f"No tool or plugin named '{tool}'."
                    trace.step(
                        "tool", f"Tool/plugin chalaya: {tool}",
                        detail=str(result)[:160],
                        status=("failed" if result.startswith(
                            "No tool or plugin") else "done"))
                    current = (f"The tool '{tool}' returned:\n{result}\n\n"
                               f"Original request: {text}\n"
                               "Now answer the user in their language, "
                               "using the tool result. Do not call another "
                               "tool unless the result shows it is needed.")
                    continue
            trace.step("jawab", "Jawab tayyar")
            trace.finish("done", answer)
            return answer
        trace.finish("failed", "tool rounds khatam, jawab adhoora")
        return ("Kaam shuru kar diya hai lekin mukammal jawab abhi nahi — "
                "zara dobara poochiye.")

    def context_instruction(self, query: str = "") -> str:
        """Day 3 Context Engine block: learned facts + today's focus
        + local time, for the text model AND the Live voice session.
        Honest when empty; never raises into a reply."""
        try:
            from .plugins import context_engine
            return context_engine.context_instruction(
                self.session_memory(), query=query)
        except Exception as exc:
            self._log(f"context engine error: {exc}")
            return ""

    # -- character / personality (Stonic parity) -------------------------
    def personality(self) -> str:
        """Picked character: assistant | mentor | best_friend | custom."""
        # Default CEO — Muhammad verdict 2026-12-30 (Persona Hub).
        value = str(self.config.get("profile", "personality",
                                    default="ceo") or "ceo")
        if value == "best_friend":
            value = "dost"
        return value if value in PERSONALITIES else "ceo"

    def personality_instruction(self) -> str:
        """Tone instruction for the model + Live voice session — this is
        what the Character picker actually changes. A custom
        personality uses the user's own description."""
        name = self.personality()
        if name == "custom":
            custom = str(self.config.get(
                "profile", "custom_personality", default="") or "").strip()
            if custom:
                return ("Speak as the character the user described: "
                        f"{custom}")
        text = PERSONALITIES[name]
        assistant = str(self.config.get(
            "profile", "assistant_name", default="Nova")
            or "Nova").strip()[:40]
        if assistant and assistant != "Nova":
            text = text.replace("You are Nova",
                                f"You are {assistant}", 1)
        return text

    def list_memories(self, limit: int = 20) -> list[dict]:
        """Real saved memories (JSON long-term store): [{category,
        key, value}] — what the MEMORY panel lists. Never sample."""
        rows: list[dict] = []
        try:
            data = self.memory.load()
        except Exception:
            return rows
        for category, facts in data.items():
            if not isinstance(facts, dict):
                continue
            for key, value in facts.items():
                rows.append({"category": str(category), "key": str(key),
                             "value": str(value)})
                if len(rows) >= limit:
                    return rows
        return rows

    # -- daily jobs -----------------------------------------------------------------------
    def run_due_jobs(self, now=None) -> list[dict]:
        """Run whatever daily jobs are due; log to the JSONL log AND the
        SQLite store. Called by the GUI timer and by the CLI."""
        engine = daily_plugin._engine(self.session_memory())
        results = engine.run_due(now)
        from .memory_store import MemoryDB
        try:
            db = MemoryDB(self.paths.db_file)
            for record in results:
                db.log_run(record["job"], bool(record.get("ok")),
                           str(record.get("detail", ""))[:500])
            db.close()
        except Exception as exc:
            self._log(f"daily-run DB log failed: {exc}")
        return results

    def daily_status(self) -> dict:
        engine = daily_plugin._engine(self.session_memory())
        return {"due": engine.due_jobs(),
                "recent": engine.recent_runs(limit=5)}

    # -- report view data -------------------------------------------------------------------
    def report_data(self) -> dict:
        """What the REPORT overlay shows: today/done/doing/tasks, with
        per-task detail, from the real task store."""
        from datetime import datetime as _dt
        today = _dt.now().strftime("%Y-%m-%d")
        tasks = self.tasks.list_tasks()
        today_tasks = [t for t in tasks
                       if t.get("created", "").startswith(today)]
        return {
            "today": len(today_tasks),
            "done": len([t for t in tasks if t["status"] == "done"]),
            "doing": len([t for t in tasks if t["status"] == "doing"]),
            "queued": len([t for t in tasks
                           if t["status"] in ("given", "planned")]),
            "tasks": tasks,
        }

    def memory_counts(self) -> dict:
        """Real counts for the MEMORY overlay (no sample data)."""
        from .memory_store import MemoryDB
        try:
            db = MemoryDB(self.paths.db_file)
            counts = db.counts()
            db.close()
        except Exception:
            counts = {"total": 0, "by_category": {}}
        data = self.memory.load()
        json_total = sum(len(v) for v in data.values()
                         if isinstance(v, dict))
        return {"sqlite_total": counts["total"],
                "by_category": counts["by_category"],
                "json_facts": json_total,
                "tasks": self.tasks.summary()}

    # -- CLI entry points ---------------------------------------------------------------------
    def cli_daily(self) -> int:
        results = self.run_due_jobs()
        if not results:
            print("No daily jobs due.")
        for r in results:
            mark = "OK" if r.get("ok") else "FAILED"
            print(f"[{mark}] {r['job']}: {r.get('detail', '')[:200]}")
        return 0


def main(argv: list[str] | None = None) -> int:
    """CLI: python -m nova.agent [daily | greet | demo]"""
    import sys
    args = list(sys.argv[1:] if argv is None else argv)
    agent = Agent()
    if not args or args[0] == "greet":
        print(first_run_greeting.greeting_text())
        print()
        print(CAPABILITIES_MESSAGE)
        return 0
    if args[0] == "daily":
        return agent.cli_daily()
    if args[0] == "demo":
        from .core.cli import main as core_demo
        return core_demo(["demo"])
    print("Usage: python -m nova.agent [greet|daily|demo]")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
