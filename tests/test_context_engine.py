"""Day 3 (2026-12-14): Context Engine — memory + focus in every reply."""

import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from nova.agent import Agent
from nova.paths import NovaPaths
from nova.plugins import context_engine, smart_memory
from nova.core.tasks import TaskStore


class ContextEngineTest(unittest.TestCase):
    def setUp(self):
        self.agent = Agent(paths=NovaPaths(Path(tempfile.mkdtemp())))
        self.sm = self.agent.session_memory()
        self.now = datetime(2026, 12, 14, 9, 30)  # Monday morning

    def _seed(self):
        smart_memory.learn(self.sm, "Mera naam Muhammad hai")
        smart_memory.learn(self.sm, "Main Umerkot mein rehta hoon")
        tasks = TaskStore(self.agent.paths.tasks_file)
        tasks.add("Client ko invoice bhejna",
                  due=(self.now - timedelta(days=2)).strftime("%Y-%m-%d"))
        tasks.add("Nova voice laptop test",
                  due=self.now.strftime("%Y-%m-%d"))

    def test_context_joins_facts_focus_and_time(self):
        self._seed()
        ctx = context_engine.build_context(self.sm, self.now)
        self.assertEqual(ctx["part_of_day"], "morning")
        self.assertTrue(any("muhammad" in f for f in ctx["facts"]))
        self.assertEqual(ctx["open"], 2)
        self.assertEqual(ctx["overdue"], 1)
        self.assertEqual(ctx["focus"][0]["title"],
                         "Client ko invoice bhejna")

    def test_instruction_is_honest_and_compact(self):
        self._seed()
        text = context_engine.context_instruction(self.sm, self.now)
        self.assertIn("2026-12-14", text)
        self.assertIn("do not recite unasked", text)
        self.assertIn("Never invent", text)
        self.assertLess(len(text), 1600)

    def test_empty_context_never_invents(self):
        text = context_engine.context_instruction(self.sm, self.now)
        self.assertIn("No personal facts learned yet", text)
        self.assertIn("do not invent tasks", text)
        checkin = context_engine.checkin_text(self.sm, self.now)
        self.assertIn("Subah bakhair", checkin)
        self.assertIn("din clear hai", checkin)

    def test_checkin_greets_and_ranks_focus(self):
        self._seed()
        text = context_engine.checkin_text(self.sm, self.now)
        self.assertIn("Subah bakhair", text)
        self.assertIn("1. Client ko invoice bhejna", text)
        self.assertIn("overdue", text)

    def test_evening_greeting(self):
        text = context_engine.checkin_text(
            self.sm, datetime(2026, 12, 14, 19, 0))
        self.assertIn("Shaam bakhair", text)

    def test_agent_intent_and_model_context(self):
        self._seed()
        reply = self.agent.handle_text("Nova check-in")
        self.assertIn("Aaj ka focus", reply)
        instruction = self.agent.context_instruction("invoice")
        self.assertIn("Client ko invoice bhejna", instruction)
        self.assertIn("muhammad", instruction)

    def test_plugin_registered(self):
        self.assertIn("context_engine", self.agent.plugins.names())
        out = self.agent.plugins.run(
            "context_engine", {"action": "status"},
            session_memory=self.sm)
        self.assertIn("Context Engine", out)


if __name__ == "__main__":
    unittest.main()
