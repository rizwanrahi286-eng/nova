"""Voice Guard: auto-on, never auto-stop, Hey/Stop Nova."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nova.voice_guard import VoiceGuard, is_hey_phrase, is_stop_phrase
import unittest



class TestVoiceGuard(unittest.TestCase):
    def test_auto_on_by_default(self):
        self.assertTrue(VoiceGuard().desired_on)


    def test_unexpected_end_reconnects_fast_then_steady(self):
        g = VoiceGuard()
        delays = [g.session_ended_unexpectedly() for _ in range(7)]
        self.assertEqual(delays,[800,1600,3000,5000,8000,8000,8000])


    def test_success_resets_ladder(self):
        g = VoiceGuard()
        g.session_ended_unexpectedly()
        g.session_ended_unexpectedly()
        g.session_started_ok()
        self.assertEqual(g.session_ended_unexpectedly(),800)


    def test_only_user_stop_stays_off(self):
        g = VoiceGuard()
        g.user_stopped()
        self.assertFalse(g.desired_on)
        self.assertIsNone(g.session_ended_unexpectedly())


    def test_stop_nova_phrase(self):
        g = VoiceGuard()
        self.assertEqual(g.heard("Stop Nova"),"stop")
        self.assertFalse(g.desired_on)
        self.assertTrue(is_stop_phrase("nova band karo"))
        self.assertFalse(is_stop_phrase("nova ko stop karna mat bhoolna kal"))


    def test_hey_nova_turns_back_on(self):
        g = VoiceGuard()
        g.user_stopped()
        self.assertEqual(g.heard("Hey Nova, browser kholo"),"hey")
        self.assertTrue(g.desired_on)
        self.assertTrue(is_hey_phrase("Nova suno"))
        self.assertFalse(is_hey_phrase("mera dost nova ke baare mein bola"))

if __name__=='__main__':
    unittest.main()
