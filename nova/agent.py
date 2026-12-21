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
    "• Computer Control — demo desktop par annotated steps mein click/type + verify, 'demo desktop kholo' bolein (asli computer aapki OK ke baad)\n"
    "• Wave Flow — dashboard ke peeche navy/cyan lehren jo meri halat ke saath chalti hain, 'wave flow off' par ruk jati hain\n"
    "• Task Chains — aik goal kai apps mein: note likho, hisaab karo, mail bhej do; 'task chain chalao' bolein, bhejne se pehle approval loon ga\n"
    "• Routines — roz/weekday scheduled kaam khud chale: 'routine banao: roz subah 9 baje pulse check-in' bolein, miss slot catch-up aik dafa, bhejne se pehle approval phir bhi\n"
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

    def model_text(self, prompt: str) -> str | None:
        model = self.model()
        if model is None:
            return None
        try:
            return model.generate(prompt)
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

    def _say(self, text: str, lang: str) -> None:
        """Speak (via the GUI/TTS) AND type in the chat at the same time."""
        self._chat("nova", text, "speaking — typed as spoken")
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
        try:
            reply = self._answer(text, lang)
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
        self._say(reply, lang)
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
            _cancelled = _cc.cancel_plan(_sm)
            from .plugins import task_chains as _tc
            _chain = _tc.on_rejected(_sm)
            return (_rej + ("\n" + _cancelled if _cancelled else "")
                    + ("\n" + _chain if _chain else ""))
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
            return _reply + ("\n\n" + _due if _due else "")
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
        tool_names = ", ".join(self.tools.names())
        plugin_names = ", ".join(self.plugins.names())
        system = (
            self.personality_instruction() + " "
            + self.context_instruction(text) + " "
            f"Reply in the user's language ({lang}). You have these tools: {tool_names}. And "
            f"these plugins: {plugin_names}. If the request needs a tool, "
            "reply with JSON only: {\"tool\": \"<name>\", \"parameters\": "
            "{...}}. Otherwise reply with the answer text directly, in the "
            "user's language. Never claim to have done something you did "
            "not do. If you do not know, say so plainly.")
        ctx = ToolContext(paths=self.paths, config=self.config,
                          confirm=self.confirm,
                          say=lambda t: self._log(f"tool: {t}"),
                          log=self._log)
        current = text
        for _ in range(_MAX_TOOL_ROUNDS):
            try:
                answer = model.generate(current, system=system)
            except GeminiError as exc:
                return f"Brain se rabta nahi ho saka: {exc}"
            if not answer:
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
                    current = (f"The tool '{tool}' returned:\n{result}\n\n"
                               f"Original request: {text}\n"
                               "Now answer the user in their language, "
                               "using the tool result. Do not call another "
                               "tool unless the result shows it is needed.")
                    continue
            return answer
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
        value = str(self.config.get("profile", "personality",
                                    default="assistant") or "assistant")
        return value if value in PERSONALITIES else "assistant"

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
        return PERSONALITIES[name]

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
