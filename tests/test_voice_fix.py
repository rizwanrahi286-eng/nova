"""Nova voice fix tests (2026-12-07) — headless, no Qt.

Covers Muhammad's voice complaint: Nova did not speak, did not
listen, showed an error on reply, and had no emotion.

  * Female model filename bug: the code looked for
    ur_PK-aegis-female-medium.onnx (hyphen) but the real file is
    ur_PK-aegis_female-medium.onnx (underscore) — the female voice
    could NEVER be found.
  * Default voice is now FEMALE (aegis / af_heart / Aoede).
  * TTS failure is never silent: tts_blocker() says what is missing.
  * handle_text never raises: a reply error becomes a plain-language
    reply instead of a dead thread with no answer.
  * Kokoro works through the Python package (no `kokoro-tts` CLI
    exists in the real distribution).
  * Piper gets sentence pauses so speech is not flat/robotic.
"""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from nova import voice as voice_mod
from nova.agent import Agent
from nova.config import DEFAULTS
from nova.voice import (DEFAULT_VOICE_GENDER, PIPER_VOICE_FEMALE,
                        TTSEngine, build_tts_engine, find_piper_model,
                        kokoro_available, piper_model_for_gender,
                        tts_blocker)


class TestFemaleModelFilename(unittest.TestCase):
    def test_female_constant_matches_real_file(self):
        # The downloaded model on disk is ur_PK-aegis_female-medium.
        self.assertEqual(PIPER_VOICE_FEMALE, "ur_PK-aegis_female-medium")
        real = Path.home() / "workspace" / "video-tools" / "piper" \
            / "voices" / "ur_PK-aegis_female-medium.onnx"
        if real.exists():
            self.assertEqual(real.name, f"{PIPER_VOICE_FEMALE}.onnx")

    def test_find_female_model_in_temp_roots(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "voices"
            root.mkdir()
            (root / "ur_PK-aegis_female-medium.onnx").write_bytes(b"fake")
            found = find_piper_model(PIPER_VOICE_FEMALE, roots=[root])
            self.assertEqual(found, root / "ur_PK-aegis_female-medium.onnx")

    def test_find_female_model_hyphen_spelling_too(self):
        # An already-installed hyphen-spelled file is still found.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "voices"
            root.mkdir()
            (root / "ur_PK-aegis-female-medium.onnx").write_bytes(b"fake")
            found = find_piper_model(PIPER_VOICE_FEMALE, roots=[root])
            self.assertEqual(found, root / "ur_PK-aegis-female-medium.onnx")

    def test_find_missing_model_returns_none(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(
                find_piper_model(PIPER_VOICE_FEMALE, roots=[Path(tmp)]))


class TestFemaleDefault(unittest.TestCase):
    def test_default_gender_is_female(self):
        self.assertEqual(DEFAULT_VOICE_GENDER, "female")
        self.assertEqual(DEFAULTS["voice"]["gender"], "female")
        self.assertEqual(DEFAULTS["voice"]["live_voice"], "Aoede")

    def test_build_engine_without_config_is_female(self):
        # No config -> female pick; model is None here (no model
        # installed on the VM) but the pick itself must be female.
        with mock.patch.object(voice_mod, "piper_model_for_gender",
                               wraps=piper_model_for_gender) as spy:
            build_tts_engine(None)
            spy.assert_called_once_with("female")

    def test_engine_default_speed(self):
        engine = TTSEngine()
        self.assertEqual(engine.speed, 1.0)
        self.assertEqual(engine.voice_choice, "auto")


class TestSilentFailureFixed(unittest.TestCase):
    def test_speak_returns_none_without_engines(self):
        engine = TTSEngine()
        self.assertIsNone(engine.speak("Hello", "en"))
        self.assertIsNone(engine.speak("Salam", "roman_urdu"))

    def test_blocker_explains_what_is_missing(self):
        msg = tts_blocker("female")
        self.assertIsNotNone(msg)
        self.assertIn("Piper", msg)
        self.assertIn("ur_PK-aegis_female-medium.onnx", msg)
        self.assertIn("Nova", msg)

    def test_kokoro_available_is_bool(self):
        self.assertIsInstance(kokoro_available(), bool)


class TestPiperCommand(unittest.TestCase):
    def test_sentence_silence_flag_passed(self):
        # Fake piper binary on PATH so speak() takes the Piper path.
        with tempfile.TemporaryDirectory() as tmp:
            bindir = Path(tmp) / "bin"
            bindir.mkdir()
            fake = bindir / "piper"
            fake.write_text("#!/bin/sh\nexit 0\n")
            fake.chmod(0o755)
            model = Path(tmp) / "voice.onnx"
            model.write_bytes(b"fake")
            engine = TTSEngine(piper_model=model)
            captured = {}
            real_run = voice_mod.subprocess.run

            def fake_run(cmd, **kw):
                captured["cmd"] = cmd
                return mock.Mock(returncode=0)

            with mock.patch.dict(os.environ,
                                 {"PATH": str(bindir) + os.pathsep
                                  + os.environ.get("PATH", "")}):
                with mock.patch.object(voice_mod.subprocess, "run",
                                       side_effect=fake_run):
                    engine.speak("Salam. Kaise ho?", "roman_urdu")
            cmd = captured["cmd"]
            self.assertIn("--sentence-silence", cmd)
            self.assertIn("0.4", cmd)
            self.assertIn(str(model), cmd)


class TestKokoroPackagePath(unittest.TestCase):
    @unittest.skipUnless(__import__("importlib").util.find_spec("numpy"),
                         "numpy not installed in this venv")
    def test_kokoro_py_speaks_with_fake_pipeline(self):
        import numpy as np
        calls = {}

        def fake_pipe(text, voice=None):
            calls["text"] = text
            calls["voice"] = voice
            yield ("", "", np.zeros(24000, dtype=np.float32))

        with mock.patch.object(voice_mod, "_get_kokoro_pipeline",
                               return_value=fake_pipe):
            engine = TTSEngine(kokoro_voice="af_heart")
            pcm = engine._speak_kokoro_py("Hello there")
        self.assertIsNotNone(pcm)
        # 24000 samples @ 24 kHz -> 16000 samples @ 16 kHz -> 32000 bytes.
        self.assertEqual(len(pcm), 32000)
        self.assertEqual(calls["voice"], "af_heart")

    def test_kokoro_py_returns_none_without_package(self):
        with mock.patch.object(voice_mod, "_get_kokoro_pipeline",
                               return_value=None):
            engine = TTSEngine()
            self.assertIsNone(engine._speak_kokoro_py("Hello"))


class TestReplyNeverDiesSilently(unittest.TestCase):
    def _agent_no_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            from nova.paths import NovaPaths
            agent = Agent(paths=NovaPaths(base=Path(tmp)))
            return agent, tmp

    def test_no_key_reply_is_plain_message_not_exception(self):
        with tempfile.TemporaryDirectory() as tmp:
            from nova.paths import NovaPaths
            agent = Agent(paths=NovaPaths(base=Path(tmp)))
            self.assertFalse(agent.has_key())
            reply = agent.handle_text("What is artificial intelligence?")
            self.assertIsInstance(reply, str)
            self.assertTrue(reply)
            self.assertIn("Gemini key", reply)

    def test_answer_exception_becomes_plain_reply(self):
        with tempfile.TemporaryDirectory() as tmp:
            from nova.paths import NovaPaths
            agent = Agent(paths=NovaPaths(base=Path(tmp)))
            with mock.patch.object(agent.brain, "act",
                                   side_effect=RuntimeError("boom")):
                reply = agent.handle_text("hello")
            self.assertIn("ghalat", reply)
            self.assertIn("boom", reply)

    def test_plugin_failure_still_replies(self):
        with tempfile.TemporaryDirectory() as tmp:
            from nova.paths import NovaPaths
            agent = Agent(paths=NovaPaths(base=Path(tmp)))
            reply = agent.handle_text("morning brief")
            self.assertIsInstance(reply, str)
            self.assertTrue(reply)


if __name__ == "__main__":
    unittest.main()
