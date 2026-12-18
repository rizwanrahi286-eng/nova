"""Wave Flow tests (Day 7) — pure maths + plugin, headless."""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from nova import wave_flow as wf
from nova.agent import Agent
from nova.paths import NovaPaths
from nova.plugins import wave_flow as plugin


class TestWaveField(unittest.TestCase):
    def test_field_in_range_and_varies(self):
        vals = [wf.field_value(x / 20, y / 20, 2.4, "listening")
                for x in range(21) for y in range(21)]
        self.assertTrue(all(0.0 <= v <= 1.0 for v in vals))
        self.assertGreater(max(vals) - min(vals), 0.25)  # real waves

    def test_field_moves_with_time(self):
        a = wf.field_value(0.3, 0.6, 1.0, "listening")
        b = wf.field_value(0.3, 0.6, 3.0, "listening")
        self.assertNotAlmostEqual(a, b, places=3)

    def test_state_speed_order(self):
        s = {k: wf.params_for(k)["speed"] for k in
             ("idle", "listening", "thinking", "speaking")}
        self.assertLess(s["idle"], s["listening"])
        self.assertLess(s["listening"], s["thinking"])
        self.assertLess(s["thinking"], s["speaking"])
        self.assertEqual(wf.params_for("unknown"), wf.params_for("idle"))

    def test_palette_is_navy_cyan(self):
        for v in (0.0, 0.3, 0.55, 0.8, 1.0):
            r, g, b = wf.color_at(v, "speaking")
            self.assertGreaterEqual(b, r)      # blue-dominant
            self.assertGreaterEqual(g, r)
        dark = wf.color_at(0.0, "idle")
        self.assertLess(sum(dark), 90)          # near-black navy
        peak = wf.color_at(0.88, "speaking")
        self.assertGreater(peak[2], 200)        # Stonic cyan peak

    def test_idle_dimmer_than_speaking(self):
        self.assertLess(sum(wf.color_at(0.7, "idle")),
                        sum(wf.color_at(0.7, "speaking")))

    def test_ribbon_points_span_width(self):
        pts = wf.ribbon_points(1920, 500, 2.4, amplitude=50)
        self.assertEqual(pts[0][0], 0)
        self.assertEqual(pts[-1][0], 1920)
        ys = [y for _, y in pts]
        self.assertGreater(max(ys) - min(ys), 20)   # actually wavy
        self.assertTrue(all(350 < y < 650 for y in ys))


class TestWavePlugin(unittest.TestCase):
    def setUp(self):
        self.agent = Agent(paths=NovaPaths(Path(tempfile.mkdtemp())))
        self.sm = self.agent.session_memory()

    def test_default_on_and_toggle_persists(self):
        self.assertTrue(plugin.motion_on(self.sm))
        out = plugin.run({"action": "off"}, session_memory=self.sm)
        self.assertIn("OFF", out)
        self.assertFalse(plugin.motion_on(self.sm))
        out = plugin.run({"action": "on"}, session_memory=self.sm)
        self.assertIn("ON", out)
        self.assertTrue(plugin.motion_on(self.sm))

    def test_chat_commands_route(self):
        self.assertIn("OFF", self.agent.handle_text("wave flow off"))
        self.assertFalse(plugin.motion_on(self.sm))
        self.assertIn("ON", self.agent.handle_text("lehren chalao"))
        self.assertIn("Wave Flow", self.agent.handle_text("wave flow status"))


if __name__ == "__main__":
    unittest.main()
