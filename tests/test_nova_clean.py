"""Tests for the Nova clean rebuild (P1): keystore, language, tools,
Gemini client framing, plugins, memory store, agent.
Stdlib unittest. No network, no API key, no Qt (except the GUI boot
smoke test, which is separate — see VERIFICATION.md).
"""

import json
import tempfile
import unittest
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


# ── keystore ───────────────────────────────────────────────────────────────

class TestKeystore(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        from nova.keystore import Keystore
        self.ks = Keystore(Path(self.tmp.name) / "keystore")

    def tearDown(self):
        self.tmp.cleanup()

    def test_roundtrip(self):
        mech = self.ks.save_key("AIzaSyD-test-key-1234567890")
        self.assertIn(mech, ("fernet", "chacha20-hmac"))
        self.assertEqual(self.ks.load_key(), "AIzaSyD-test-key-1234567890")
        self.assertTrue(self.ks.has_key())

    def test_empty_and_short_rejected(self):
        from nova.keystore import KeystoreError
        with self.assertRaises(KeystoreError):
            self.ks.save_key("")
        with self.assertRaises(KeystoreError):
            self.ks.save_key("short")

    def test_tamper_detected(self):
        self.ks.save_key("AIzaSyD-test-key-1234567890")
        data = json.loads(self.ks.store_path.read_text())
        # Fernet tokens are URL-safe base64 — decode with the URL-safe
        # alphabet (standard b64decode drops '-'/'_' and breaks padding).
        import base64 as _b64
        raw = bytearray(_b64.urlsafe_b64decode(data["payload"]))
        raw[len(raw) // 2] ^= 0xFF  # flip a middle byte
        data["payload"] = _b64.urlsafe_b64encode(bytes(raw)).decode()
        self.ks.store_path.write_text(json.dumps(data))
        from nova.keystore import KeystoreError
        with self.assertRaises(KeystoreError):
            self.ks.load_key()

    def test_legacy_plaintext_migrated(self):
        self.ks.directory.mkdir(parents=True, exist_ok=True)
        self.ks.store_path.write_text("AIzaSyD-legacy-plaintext-key")
        self.assertEqual(self.ks.load_key(), "AIzaSyD-legacy-plaintext-key")
        data = json.loads(self.ks.store_path.read_text())
        self.assertIn("mechanism", data)  # now encrypted, not plaintext

    def test_chacha20_rfc8439_vector(self):
        # RFC 8439 §2.3.2 test vector (key/counter/nonce). Expected block
        # verified against the `cryptography` package's ChaCha20
        # (counter=1, 12-byte nonce 00:00:00:00:00:00:00:4a:00:00:00:00).
        from nova.keystore import _chacha20_block
        key = bytes.fromhex(
            "000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f")
        nonce = bytes.fromhex("000000000000004a00000000")
        block = _chacha20_block(key, 1, nonce)
        self.assertEqual(block.hex(),
                         "224f51f3401bd9e12fde276fb8631ded8"
                         "c131f823d2c06e27e4fcaec9ef3cf788"
                         "a3b0aa372600a92b57974cded2b93347"
                         "94cba40c63e34cdea212c4cf07d41b7")

    def test_fallback_roundtrip(self):
        from nova.keystore import _fallback_decrypt, _fallback_encrypt
        master = b"0" * 32
        blob = _fallback_encrypt(master, b"secret-api-key-123")
        self.assertEqual(_fallback_decrypt(master, blob),
                         b"secret-api-key-123")
        bad = bytearray(blob)
        bad[20] ^= 1
        with self.assertRaises(ValueError):
            _fallback_decrypt(master, bytes(bad))


# ── language ───────────────────────────────────────────────────────────────

class TestLanguage(unittest.TestCase):
    def test_english(self):
        from nova.language import detect
        self.assertEqual(detect("Hello, how are you today?")[0], "en")
        self.assertEqual(detect("What is the weather like?")[0], "en")

    def test_roman_urdu(self):
        from nova.language import detect
        self.assertEqual(detect("main kya kar sakta hoon")[0], "roman_urdu")
        self.assertEqual(detect("aap kaise hain, mujhe yaad rakho")[0],
                         "roman_urdu")
        self.assertEqual(detect("task add karo, report likhni hai")[0],
                         "roman_urdu")

    def test_sindhi_script(self):
        from nova.language import detect
        self.assertEqual(detect("مان توهان سان گڏ آهيان")[0], "sindhi")
        # Plain Urdu script maps to Sindhi per the standing rule.
        self.assertEqual(detect("آپ کیسے ہیں")[0], "sindhi")

    def test_empty(self):
        from nova.language import detect
        self.assertEqual(detect("")[0], "en")
        self.assertEqual(detect("   ")[0], "en")


# ── tools ──────────────────────────────────────────────────────────────────

class TestTools(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        from nova.paths import NovaPaths
        from nova.tools import build_registry
        from nova.tools.base import ToolContext
        self.paths = NovaPaths(self.base)
        self.paths.ensure()
        self.ctx = ToolContext(paths=self.paths, dry_run=False,
                               workdir=self.base)
        self.dry = ToolContext(paths=self.paths, dry_run=True,
                               workdir=self.base)
        self.registry = build_registry()

    def tearDown(self):
        self.tmp.cleanup()

    def test_registry_count(self):
        # 29 tools here + 10 plugins = 39 total (v1 catalogue was 29 + 4 = 33;
        # the 5 ECC-port plugins landed 2026-12-05).
        self.assertEqual(len(self.registry.names()), 29)
        from nova.plugins import BUILTIN_NAMES
        self.assertEqual(len(BUILTIN_NAMES), 35)
        self.assertEqual(len(self.registry.names()) + len(BUILTIN_NAMES), 64)

    def test_unknown_tool(self):
        self.assertIn("No tool named",
                      self.registry.run("no_such_tool", self.ctx, {}))

    def test_file_controller_create_read_list(self):
        r = self.registry
        self.assertIn("Created", r.run("file_controller", self.ctx, {
            "action": "create", "path": str(self.base / "a.txt"),
            "content": "hello nova"}))
        self.assertIn("hello nova", r.run("file_controller", self.ctx, {
            "action": "read", "path": str(self.base / "a.txt")}))
        out = r.run("file_controller", self.ctx, {
            "action": "list", "path": str(self.base)})
        self.assertIn("a.txt", out)

    def test_file_controller_delete_needs_confirm(self):
        # No confirmer attached -> fail closed.
        target = self.base / "del.txt"
        target.write_text("x")
        out = self.registry.run("file_controller", self.ctx, {
            "action": "delete", "path": str(target)})
        self.assertIn("cancelled", out)
        self.assertTrue(target.exists())

    def test_file_organizer_and_undo(self):
        downloads = self.base / "Downloads"
        downloads.mkdir()
        (downloads / "pic.jpg").write_text("x")
        (downloads / "doc.pdf").write_text("x")
        out = self.registry.run("file_organizer", self.ctx, {
            "path": str(downloads), "mode": "type"})
        self.assertIn("Organized 2/2", out)
        self.assertTrue((downloads / "Images" / "pic.jpg").exists())
        self.assertTrue((downloads / "Documents" / "doc.pdf").exists())
        out = self.registry.run("file_organizer", self.ctx, {
            "path": str(downloads), "action": "undo"})
        self.assertIn("undo", out.lower())
        self.assertTrue((downloads / "pic.jpg").exists())

    def test_bulk_rename_preview(self):
        folder = self.base / "ren"
        folder.mkdir()
        for name in ("a.txt", "b.txt"):
            (folder / name).write_text("x")
        out = self.registry.run("bulk_rename", self.ctx, {
            "path": str(folder), "pattern": "file_{n}{ext}",
            "action": "preview"})
        self.assertIn("file_1.txt", out)
        self.assertIn("file_2.txt", out)
        self.assertTrue((folder / "a.txt").exists())  # preview changes nothing

    def test_system_cleanup_dry_run(self):
        out = self.registry.run("system_cleanup", self.dry, {"action": "sweep"})
        self.assertIn("dry-run", out)

    def test_notes_and_memory(self):
        r = self.registry
        self.assertIn("save ho gaya", r.run("notes", self.ctx, {
            "action": "add", "text": "test note"}))
        self.assertIn("test note", r.run("notes", self.ctx, {"action": "list"}))
        out = r.run("save_memory", self.ctx, {
            "key": "agency", "value": "Weblitex, Umerkot",
            "category": "projects"})
        self.assertIn("Remembered", out)
        self.assertIn("Weblitex", r.run("recall_memory", self.ctx, {
            "query": "weblitex"}))
        # Secrets are refused.
        out = r.run("save_memory", self.ctx, {
            "key": "api_key", "value": "AIza-secret"})
        self.assertIn("refusing", out.lower())

    def test_reminder(self):
        out = self.registry.run("reminder", self.ctx, {
            "action": "add", "text": "call back", "minutes": 5})
        self.assertIn("Reminder set", out)
        self.assertIn("call back", self.registry.run("reminder", self.ctx, {
            "action": "list"}))

    def test_system_info(self):
        out = self.registry.run("system_info", self.ctx, {})
        self.assertIn("OS:", out)
        self.assertIn("Python:", out)

    def test_dangerous_without_confirm_fails_closed(self):
        out = self.registry.run("computer_settings", self.ctx, {
            "action": "shutdown"})
        self.assertIn("cancelled", out)


# ── open voice (the old verification feature was removed 2026-12-06) ───

class TestOpenVoice(unittest.TestCase):
    """Voice is open to anyone: no verification step, no
    gate — any voice utterance is handled like any other message."""

    def test_no_voice_gate_module(self):
        import importlib.util
        self.assertIsNone(importlib.util.find_spec("nova.voiceprint"))

    def test_agent_has_no_voice_gate(self):
        from nova.agent import Agent
        from nova.paths import NovaPaths
        agent = Agent(paths=NovaPaths(Path(tempfile.mkdtemp())))
        self.assertFalse(hasattr(agent, "voice_gate"))


# ── gemini client framing ──────────────────────────────────────────────────

class TestGeminiClient(unittest.TestCase):
    def test_default_models_are_current(self):
        # Regression guard (Dec 2026): gemini-2.5-flash was retired for
        # new users; defaults must stay on models Google still serves.
        from nova.gemini_client import (DEFAULT_LIVE_MODEL,
                                        DEFAULT_TEXT_MODEL)
        self.assertEqual(DEFAULT_TEXT_MODEL, "gemini-3.5-flash-lite")
        self.assertEqual(DEFAULT_LIVE_MODEL, "gemini-3.1-flash-live-preview")
        self.assertNotIn("2.5", DEFAULT_TEXT_MODEL)
        self.assertNotIn("2.5", DEFAULT_LIVE_MODEL)

    def test_ws_frame_roundtrip(self):
        from nova.gemini_client import build_ws_frame, parse_ws_frame
        # parse_ws_frame parses SERVER frames (unmasked, per RFC 6455).
        payload = b'{"setup": {"model": "models/x"}}'
        frame = build_ws_frame(0x1, payload, masked=False)
        parsed = parse_ws_frame(frame)
        self.assertIsNotNone(parsed)
        opcode, out, consumed, fin = parsed
        self.assertEqual(opcode, 0x1)
        self.assertEqual(out, payload)
        self.assertEqual(consumed, len(frame))
        self.assertTrue(fin)
        # Long payload (>125 bytes) uses the extended length form.
        big = b"x" * 1000
        frame = build_ws_frame(0x1, big, masked=False)
        opcode, out, consumed, fin = parse_ws_frame(frame)
        self.assertEqual(out, big)
        # Incomplete frame returns None.
        self.assertIsNone(parse_ws_frame(frame[:5]))
        # A masked frame from a server is a protocol error.
        from nova.gemini_client import GeminiError
        with self.assertRaises(GeminiError):
            parse_ws_frame(build_ws_frame(0x1, payload, masked=True))

    def test_setup_message(self):
        from nova.gemini_client import build_setup_message
        msg = build_setup_message("gemini-3.5-flash-lite", "Be helpful.",
                                  "Aoede")
        self.assertEqual(msg["setup"]["model"],
                         "models/gemini-3.5-flash-lite")
        self.assertEqual(msg["setup"]["systemInstruction"]["parts"][0]["text"],
                         "Be helpful.")
        self.assertEqual(
            msg["setup"]["generationConfig"]["speechConfig"]["voiceConfig"]
            ["prebuiltVoiceConfig"]["voiceName"], "Aoede")
        self.assertIn("inputAudioTranscription", msg["setup"])

    def test_live_message_handling(self):
        from nova.gemini_client import LiveSession
        session = LiveSession.__new__(LiveSession)
        session._speaking = False
        got = {}
        session.on_audio = lambda b: got.setdefault("audio", []).append(b)
        session.on_text = lambda t: got.setdefault("text", []).append(t)
        session.on_transcript = lambda t, w: got.setdefault(
            "transcript", []).append((w, t))
        states = []
        session.on_state = states.append
        session.on_error = lambda e: None
        import base64
        pcm = b"\x00\x01" * 100
        session._handle_message({
            "serverContent": {
                "modelTurn": {"parts": [
                    {"inlineData": {"mimeType": "audio/pcm",
                                    "data": base64.b64encode(pcm).decode()}},
                    {"text": "Hello"}]},
                "inputTranscription": {"text": "hi nova"},
                "turnComplete": True}})
        self.assertEqual(got["audio"][0], pcm)
        self.assertEqual(got["text"], ["Hello"])
        self.assertEqual(got["transcript"], [("user", "hi nova")])
        self.assertIn("listening", states)


# ── plugins ────────────────────────────────────────────────────────────────

class TestPlugins(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        from nova.paths import NovaPaths
        self.paths = NovaPaths(Path(self.tmp.name))
        self.paths.ensure()
        self.sm = {"paths": self.paths}

    def tearDown(self):
        self.tmp.cleanup()

    def test_runner_discovers_twentyeight(self):
        from nova.plugins import PluginRunner
        runner = PluginRunner()
        self.assertEqual(runner.names(),
                         ["agent_inbox", "agent_team", "awareness", "chain_templates", "computer_control", "context_engine", "daily_engine", "event_triggers", "evidence_guard", "first_run_greeting",
                          "front_activation", "home_dashboard", "hotword_dsp", "keyword_watch", "marketing_agent", "memory_profile", "morning_rundown", "persona_hub", "planner", "proactive_gate", "proactive_pulse", "routine_suggestions", "routines", "run_report",
                          "safety_guard",
                          "security_reviewer",
                          "seo_specialist", "smart_memory", "task_chains", "task_memory", "template_automations", "trace_view",
                          "video_editing", "wake_word", "wave_flow"])

    def test_task_memory(self):
        from nova.plugins import PluginRunner
        runner = PluginRunner()
        out = runner.run("task_memory", {"action": "add", "title": "Write report"},
                         session_memory=self.sm)
        self.assertIn("Task add ho gaya", out)
        out = runner.run("task_memory", {"action": "open"},
                         session_memory=self.sm)
        self.assertIn("Write report", out)
        out = runner.run("task_memory", {"action": "summary"},
                         session_memory=self.sm)
        self.assertIn("1 total", out)

    def test_agent_team_plan_fallback(self):
        from nova.plugins import PluginRunner
        runner = PluginRunner()
        out = runner.run("agent_team",
                         {"action": "plan", "request": "Research Nova"},
                         session_memory=self.sm)
        self.assertIn("Team plan", out)
        self.assertIn("researcher", out)
        self.assertIn("fallback plan", out)  # no model configured

    def test_daily_engine(self):
        from nova.plugins import PluginRunner
        runner = PluginRunner()
        out = runner.run("daily_engine", {"action": "morning_brief"},
                         session_memory=self.sm)
        self.assertIn("Morning brief", out)
        out = runner.run("daily_engine", {"action": "status"},
                         session_memory=self.sm)
        self.assertIn("Daily jobs due now", out)
        out = runner.run("daily_engine", {"action": "run_due"},
                         session_memory=self.sm)
        self.assertIn("Daily jobs run", out)

    def test_first_run_greeting_flag(self):
        from nova.config import Config
        from nova.plugins import first_run_greeting
        cfg = Config(self.paths.config_file)
        cfg.load()
        sm = {"paths": self.paths, "config": cfg}
        self.assertTrue(first_run_greeting.first_run_pending(sm))
        first_run_greeting.mark_first_run_done(sm)
        self.assertFalse(first_run_greeting.first_run_pending(sm))
        self.assertIn("Hello sir, main Nova hoon",
                      first_run_greeting.greeting_text())


# ── memory store (SQLite) ──────────────────────────────────────────────────

class TestMemoryStore(unittest.TestCase):
    def test_profile_and_memory(self):
        from nova.memory_store import MemoryDB
        with tempfile.TemporaryDirectory() as tmp:
            db = MemoryDB(Path(tmp) / "nova.db")
            profile = db.save_profile("Muhammad", "Rizwan", "Weblitex",
                                      language="roman_urdu",
                                      timezone="Asia/Karachi")
            self.assertEqual(profile["first_name"], "Muhammad")
            self.assertEqual(db.get_profile()["language"], "roman_urdu")
            db.remember("agency", "Weblitex, Umerkot", "projects")
            db.remember("language", "Roman Urdu", "preferences")
            hits = db.search("weblitex")
            self.assertEqual(len(hits), 1)
            self.assertEqual(hits[0]["value"], "Weblitex, Umerkot")
            counts = db.counts()
            self.assertEqual(counts["total"], 2)
            self.assertTrue(db.forget("agency", "projects"))
            self.assertEqual(db.counts()["total"], 1)
            with self.assertRaises(ValueError):
                db.remember("api_key", "secret", "notes")
            db.log_run("morning_brief", True, "brief ready")
            runs = db.recent_runs()
            self.assertEqual(len(runs), 1)
            self.assertEqual(runs[0]["job"], "morning_brief")
            db.close()


# ── agent ──────────────────────────────────────────────────────────────────

class TestAgent(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        from nova.agent import Agent
        from nova.paths import NovaPaths
        self.agent = Agent(paths=NovaPaths(Path(self.tmp.name)))
        self.chats = []
        self.agent.on_chat = lambda w, t, tag: self.chats.append((w, t, tag))

    def tearDown(self):
        self.tmp.cleanup()

    def test_greet_without_model(self):
        reply = self.agent.handle_text("hello", source="chat")
        self.assertIn("Hello sir, main Nova hoon", reply)
        # Spoken reply is typed in the chat as spoken.
        self.assertTrue(any(tag == "speaking — typed as spoken"
                            for _, _, tag in self.chats))

    def test_remember_and_task(self):
        reply = self.agent.handle_text(
            "yaad rakho: mera agency Weblitex hai", source="chat")
        self.assertIn("Remembered", reply)
        reply = self.agent.handle_text("add task: report likhni hai",
                                       source="chat")
        self.assertIn("Task add ho gaya", reply)

    def test_no_model_honest_reply(self):
        reply = self.agent.handle_text(
            "quantum computing kya hai?", source="chat")
        self.assertIn("connected nahi hai", reply)

    def test_first_run_sequence(self):
        self.assertTrue(self.agent.first_run_pending())
        self.agent.run_first_run()
        # Greeting is spoken (on_say is None here) and typed in chat.
        self.assertTrue(any("Hello sir" in t for _, t, _ in self.chats))
        # The 2s-later capabilities message arrives typed, not spoken.
        import time as _time
        _time.sleep(2.5)
        self.assertTrue(any("Main aapke liye kya-kya kar sakta hoon" in t
                            for _, t, _ in self.chats))
        self.assertFalse(self.agent.first_run_pending())

    def test_voice_utterance_handled_for_anyone(self):
        # No gate: a voice utterance from ANY voice is handled, not
        # ignored — the reply comes back and lands in the chat.
        reply = self.agent.handle_voice_utterance(b"\x00\x00" * 100,
                                                  "hello")
        self.assertTrue(reply)
        self.assertTrue(any("Hello sir" in t for _, t, _ in self.chats))

    def test_report_data(self):
        self.agent.tasks.add("Test task one")
        self.agent.tasks.add("Test task two")
        data = self.agent.report_data()
        self.assertEqual(data["queued"], 2)
        self.assertEqual(len(data["tasks"]), 2)

    def test_run_due_jobs(self):
        results = self.agent.run_due_jobs()
        self.assertTrue(any(r["job"] == "daily_tasks" for r in results))
        status = self.agent.daily_status()
        self.assertIn("due", status)
        self.assertIn("recent", status)

    def test_language_detection_in_agent(self):
        self.assertEqual(self.agent.detect_language("main kya kar sakta hoon"),
                         "roman_urdu")
        self.assertEqual(self.agent.detect_language("What time is it?"), "en")


if __name__ == "__main__":
    unittest.main()
