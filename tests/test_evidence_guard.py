"""Nova Evidence Guard tests (Day 19, 2026-12-29, v0.25.0) —
evidence log, assessor saboot check, exact-call approval
single-use/expiry/mismatch, secret redaction, plugin count 29/58."""

import tempfile
import unittest
from pathlib import Path

from nova.agent import Agent
from nova.paths import NovaPaths
from nova.plugins import BUILTIN_NAMES
from nova.plugins import evidence_guard as eg


class EvidenceGuardTest(unittest.TestCase):
    def setUp(self):
        self.agent = Agent(paths=NovaPaths(
            Path(tempfile.mkdtemp())))
        self.sm = self.agent.session_memory()

    def test_record_and_assess_with_proof(self):
        eg.record(self.sm, "youtube khola", "browser",
                  "done", "window title YouTube dikha")
        ok, msg = eg.assess(self.sm, "youtube khola tha?")
        self.assertTrue(ok)
        self.assertIn("Saboot mila", msg)

    def test_assess_without_evidence_refuses(self):
        ok, msg = eg.assess(self.sm, "email bheja tha?")
        self.assertFalse(ok)
        self.assertIn("saboot nahi", msg)

    def test_assess_done_without_proof_refuses(self):
        eg.record(self.sm, "file save ki", "notes.txt", "done", "")
        ok, _msg = eg.assess(self.sm, "file save")
        self.assertFalse(ok)

    def test_secret_redacted_in_log(self):
        eg.record(self.sm, "api_key=sk-abcdefgh12345678 set kiya",
                  "", "done", "password: hunter2 proof")
        text = eg._log_file(self.sm).read_text(encoding="utf-8")
        self.assertNotIn("sk-abcdefgh", text)
        self.assertNotIn("hunter2", text)
        self.assertIn("[REDACTED]", text)

    def test_exact_approval_single_use(self):
        token = eg.approve_exact(self.sm, "message bhejo", "Ahmed")
        ok, _ = eg.verify_exact(self.sm, token,
                                "message bhejo", "Ahmed")
        self.assertTrue(ok)
        ok, msg = eg.verify_exact(self.sm, token,
                                  "message bhejo", "Ahmed")
        self.assertFalse(ok)
        self.assertIn("use ho chuki", msg)

    def test_exact_approval_mismatch_blocked(self):
        token = eg.approve_exact(self.sm, "message bhejo", "Ahmed")
        ok, msg = eg.verify_exact(self.sm, token,
                                  "message bhejo", "Bilal")
        self.assertFalse(ok)
        self.assertIn("exact action", msg)

    def test_exact_approval_expiry(self):
        token = eg.approve_exact(self.sm, "file delete", "x.txt",
                                 now=1000.0)
        ok, msg = eg.verify_exact(self.sm, token, "file delete",
                                  "x.txt", now=1000.0 + 301)
        self.assertFalse(ok)
        self.assertIn("expire", msg)

    def test_agent_routing_and_status(self):
        reply = self.agent.handle_text("evidence guard status")
        self.assertIn("Evidence Guard", reply)
        reply = self.agent.handle_text("evidence log dikhao")
        self.assertIn("khaali", reply)

    def test_plugin_registered_count(self):
        self.assertIn("evidence_guard", BUILTIN_NAMES)
        self.assertEqual(len(BUILTIN_NAMES), 34)


if __name__ == "__main__":
    unittest.main()
