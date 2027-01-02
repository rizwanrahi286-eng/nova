"""Day 27 (2027-01-02, v0.33.0) — DSP Hotword Engine tests."""

import tempfile
import unittest
from pathlib import Path

from nova import __version__
from nova.paths import NovaPaths
from nova.plugins import PluginRunner, hotword_dsp as hw


class HotwordDspTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.mem = {"paths": NovaPaths(Path(self.tmp))}

    def run_hw(self, action, value=""):
        return hw.run({"action": action, "value": value},
                      session_memory=self.mem)

    def test_version_and_plugin_count(self):
        self.assertEqual(__version__, "0.33.0")
        self.assertEqual(len(PluginRunner().names()), 35)
        self.assertIn("hotword_dsp", PluginRunner().names())

    def test_status_honest_by_default(self):
        out = self.run_hw("status")
        self.assertIn("DSP mode: OFF", out)
        self.assertIn("abhi active nahi", out)
        self.assertIn("audio kabhi save", out)

    def test_detector_consecutive_and_refractory(self):
        d = hw.HotwordDetector(threshold=0.5)
        # single spike never wakes
        self.assertEqual(d.feed_many([0.2, 0.9, 0.1]), 0)
        # two consecutive high frames wake once
        d2 = hw.HotwordDetector(threshold=0.5)
        self.assertEqual(d2.feed_many([0.2, 0.8, 0.9]), 1)
        # refractory: immediate repeat inside 2s does not re-fire
        d3 = hw.HotwordDetector(threshold=0.5)
        self.assertEqual(
            d3.feed_many([0.9] * 10, frame_seconds=0.08), 1)
        # after refractory a fresh pair fires again
        d4 = hw.HotwordDetector(threshold=0.5)
        scores = [0.9, 0.9] + [0.1] * 30 + [0.9, 0.9]
        self.assertEqual(d4.feed_many(scores), 2)

    def test_detector_disabled_and_bad_score(self):
        d = hw.HotwordDetector(threshold=0.5, enabled=False)
        self.assertEqual(d.feed_many([0.99, 0.99]), 0)
        d2 = hw.HotwordDetector(threshold=0.5)
        self.assertFalse(d2.feed("garbage"))
        self.assertEqual(d2.feed_many([0.9, 0.9]), 1)

    def test_threshold_range_guard(self):
        self.assertIn("0.60 set", self.run_hw("set_threshold", "0.6"))
        out = self.run_hw("set_threshold", "0.95")
        self.assertIn("bahar hai", out)
        self.assertEqual(hw.load_state(self.mem)["threshold"], 0.6)
        self.assertIn("number mein do",
                      self.run_hw("set_threshold", "abc"))

    def test_model_validation(self):
        model = Path(self.tmp) / "hey_nova.onnx"
        model.write_bytes(b"\x00" * 2048)
        out = self.run_hw("set_model", str(model))
        self.assertIn("model set: hey_nova.onnx", out)
        self.assertTrue(hw.model_ready(hw.load_state(self.mem)))
        self.assertIn("qabool nahi",
                      self.run_hw("set_model", str(Path(self.tmp) / "x.exe")))
        self.assertIn("mili nahi", self.run_hw(
            "set_model", str(Path(self.tmp) / "nope.onnx")))
        self.assertIn("secret", self.run_hw(
            "set_model", str(Path(self.tmp) / ".env.onnx")))

    def test_on_off_and_test_score(self):
        out = self.run_hw("on")
        self.assertIn("ON", out)
        # engine/model missing in test env -> honest not-active note
        if not (hw.engine_available()
                and hw.model_ready(hw.load_state(self.mem))):
            self.assertIn("active nahi", out)
        out = self.run_hw("test_score", "0.2 0.8 0.9")
        self.assertIn("1 wake", out)
        self.assertIn("asal mic nahi suna", out)
        self.assertEqual(hw.load_state(self.mem)["detections"], 1)
        self.assertIn("OFF", self.run_hw("off"))

    def test_plan_recipe(self):
        out = self.run_hw("plan")
        for word in ("Piper", "Near-miss", "Augmentation",
                     "Threshold", "bundle nahi"):
            self.assertIn(word, out)

    def test_agent_routing(self):
        from nova.agent import Agent
        agent = Agent(paths=NovaPaths(Path(tempfile.mkdtemp())))
        self.assertIn("DSP Hotword",
                      agent.handle_text("hotword status"))
        self.assertIn("0.60 set",
                      agent.handle_text("hotword threshold 0.6"))
        self.assertIn("1 wake",
                      agent.handle_text("hotword test 0.2 0.8 0.9"))
        self.assertIn("pura plan",
                      agent.handle_text("hotword plan"))


if __name__ == "__main__":
    unittest.main()
