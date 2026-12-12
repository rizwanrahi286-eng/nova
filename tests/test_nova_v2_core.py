"""Nova v2 core — unit tests (stdlib unittest only).

Run from ~/workspace/nova-v2:
    python3 -m unittest discover -s tests -t . -v

No network, no API key, no model calls. Every test uses a temp directory.
"""

import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from nova.core.brain import Brain
from nova.core.daily import DailyEngine
from nova.core.memory import MemoryStore
from nova.core.tasks import TaskStore
from nova.core.team import PlanStep, Team


class TestMemory(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = MemoryStore(Path(self.tmp.name) / "memory" / "long_term.json")

    def tearDown(self):
        self.tmp.cleanup()

    def test_remember_and_search_round_trip(self):
        out = self.store.remember("agency", "Weblitex, Umerkot", "projects")
        self.assertIn("Remembered", out)
        found = self.store.search("weblitex")
        self.assertIn("Weblitex", found)
        self.assertIn("Nothing stored", self.store.search("zebra-qqq"))

    def test_secret_keys_are_refused(self):
        with self.assertRaises(ValueError):
            self.store.remember("api_key", "sk-123", "notes")

    def test_empty_value_refused(self):
        with self.assertRaises(ValueError):
            self.store.remember("x", "   ", "notes")

    def test_corrupt_file_is_quarantined_not_deleted(self):
        self.store.remember("a", "b", "notes")
        self.store.path.write_text("{not json", encoding="utf-8")
        loaded = self.store.load()
        self.assertEqual(loaded["notes"], {})
        broken = list(self.store.path.parent.glob("long_term.json.broken-*"))
        self.assertEqual(len(broken), 1)

    def test_atomic_write_leaves_valid_json(self):
        for i in range(5):
            self.store.remember(f"k{i}", f"v{i}", "notes")
        data = json.loads(self.store.path.read_text(encoding="utf-8"))
        self.assertIn("notes", data)

    def test_backup_rotation_keeps_at_most_five(self):
        # Force backups by faking old mtimes between saves.
        for i in range(7):
            self.store.remember(f"k{i}", f"v{i}", "notes")
            for backup in (self.store.backup_dir.glob("long_term-*.json")):
                import os
                os.utime(backup, (0, 0))
        kept = list(self.store.backup_dir.glob("long_term-*.json"))
        self.assertLessEqual(len(kept), 5)

    def test_session_summary_capped(self):
        for i in range(5):
            self.store.save_session_summary(f"session {i}")
        memory = self.store.load()
        self.assertLessEqual(len(memory.get("sessions", [])), 3)


class TestTasks(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = TaskStore(Path(self.tmp.name) / "tasks.json")

    def tearDown(self):
        self.tmp.cleanup()

    def test_add_list_and_summary(self):
        t1 = self.store.add("report likhni hai")
        self.store.add("video banana hai", due="2026-12-05")
        self.assertEqual(t1["status"], "given")
        self.assertEqual(len(self.store.list_tasks()), 2)
        summary = self.store.summary()
        self.assertEqual(summary["open"], 2)
        self.assertEqual(summary["total"], 2)

    def test_state_machine_happy_path(self):
        task = self.store.add("x")
        self.store.set_status(task["id"], "planned")
        self.store.set_status(task["id"], "doing")
        done = self.store.set_status(task["id"], "done", "ho gaya")
        self.assertEqual(done["status"], "done")
        self.assertEqual(len(done["history"]), 4)

    def test_invalid_transition_raises(self):
        task = self.store.add("x")
        self.store.set_status(task["id"], "done")
        with self.assertRaises(ValueError):
            self.store.set_status(task["id"], "doing")

    def test_failed_task_can_go_back_to_given(self):
        task = self.store.add("x")
        self.store.set_status(task["id"], "failed", "api down")
        back = self.store.set_status(task["id"], "given", "retry")
        self.assertEqual(back["status"], "given")

    def test_overdue_only_counts_open_tasks(self):
        past = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
        future = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")
        t1 = self.store.add("late", due=past)
        self.store.add("soon", due=future)
        t3 = self.store.add("late but done", due=past)
        self.store.set_status(t3["id"], "done")
        overdue = self.store.overdue()
        self.assertEqual([t["id"] for t in overdue], [t1["id"]])

    def test_unknown_task_raises_key_error(self):
        with self.assertRaises(KeyError):
            self.store.set_status("nope1234", "done")


class TestTeam(unittest.TestCase):
    def test_happy_path_all_steps_pass(self):
        team = Team({
            "researcher": lambda s, c: "2 sources, quotes attached",
            "builder": lambda s, c: "draft written",
            "qa": lambda s, c: "checked",
        })
        steps = [
            PlanStep("researcher", "dhoondho", "2 quotes hon"),
            PlanStep("builder", "likho", "draft ho"),
            PlanStep("qa", "check karo", "quotes hon"),
        ]
        report = team.run(steps)
        self.assertTrue(report.passed)
        self.assertTrue(all(s.passed for s in report.steps))

    def test_qa_failure_retries_once_then_reports_honestly(self):
        calls = {"n": 0}

        def flaky(step, ctx):
            calls["n"] += 1
            return ""  # empty result always fails QA

        team = Team({"builder": flaky})
        report = team.run([PlanStep("builder", "likho", "kuch likha ho")])
        self.assertFalse(report.passed)
        self.assertEqual(calls["n"], 2)  # first try + 1 retry
        self.assertIn("QA failed", report.summary)
        self.assertEqual(len(report.failed_steps()), 1)

    def test_missing_worker_stops_with_honest_report(self):
        team = Team({"researcher": lambda s, c: "ok"})
        report = team.run([PlanStep("researcher", "dhoondho", "quotes hon"),
                           PlanStep("builder", "likho", "draft ho")])
        self.assertFalse(report.passed)
        self.assertIn("no builder worker", report.summary)

    def test_unknown_role_rejected_at_plan_time(self):
        with self.assertRaises(ValueError):
            PlanStep("wizard", "jadoo", "kuch ho")

    def test_worker_exception_does_not_crash_run(self):
        def boom(step, ctx):
            raise RuntimeError("kaboom")

        team = Team({"builder": boom})
        report = team.run([PlanStep("builder", "likho", "kuch likha ho")])
        self.assertFalse(report.passed)
        self.assertIn("worker error", report.steps[0].result)


class TestDaily(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.engine = DailyEngine(base / "state.json", base / "runs.jsonl")

    def tearDown(self):
        self.tmp.cleanup()

    def test_morning_job_due_before_noon_not_after_run(self):
        self.engine.register("brief", "morning", lambda now: "ok")
        morning = datetime(2026, 12, 4, 9, 0)
        self.assertIn("brief", self.engine.due_jobs(morning))
        self.engine.run_due(morning)
        self.assertNotIn("brief", self.engine.due_jobs(morning))
        # Next morning it is due again.
        next_morning = datetime(2026, 12, 5, 9, 0)
        self.assertIn("brief", self.engine.due_jobs(next_morning))

    def test_evening_job_not_due_in_morning(self):
        self.engine.register("summary", "evening", lambda now: "ok")
        self.assertNotIn("summary", self.engine.due_jobs(datetime(2026, 12, 4, 9, 0)))
        self.assertIn("summary", self.engine.due_jobs(datetime(2026, 12, 4, 19, 0)))

    def test_failing_handler_is_logged_not_hidden(self):
        def bad(now):
            raise RuntimeError("no network")

        self.engine.register("brief", "morning", bad)
        results = self.engine.run_due(datetime(2026, 12, 4, 9, 0))
        self.assertEqual(len(results), 1)
        self.assertFalse(results[0]["ok"])
        self.assertIn("no network", results[0]["detail"])
        self.assertEqual(len(self.engine.recent_runs()), 1)

    def test_interval_job_due_after_hours(self):
        self.engine.register("sweep", "interval", lambda now: "ok", hours=6)
        first = datetime(2026, 12, 4, 9, 0)
        self.assertIn("sweep", self.engine.due_jobs(first))
        self.engine.run_due(first)
        self.assertNotIn("sweep", self.engine.due_jobs(first + timedelta(hours=5)))
        self.assertIn("sweep", self.engine.due_jobs(first + timedelta(hours=6)))

    def test_unknown_job_raises(self):
        with self.assertRaises(KeyError):
            self.engine.run_one("nope")


class TestBrain(unittest.TestCase):
    def test_greeting_names_nova_and_lists_capabilities(self):
        text = Brain().greet()
        self.assertIn("Nova", text)
        self.assertIn("Hello sir", text)
        self.assertIn("Research", text)

    def test_intent_routing(self):
        brain = Brain()
        self.assertEqual(brain.decide("hello"), "greet")
        self.assertEqual(brain.decide("yaad rakho: x"), "remember")
        self.assertEqual(brain.decide("mere tasks dikhao"), "task")
        self.assertEqual(brain.decide("research karo AI par"), "research")
        self.assertEqual(brain.decide("tum kaun ho?"), "chat")

    def test_remember_intent_works_locally_without_model(self):
        with tempfile.TemporaryDirectory() as tmp:
            memory = MemoryStore(Path(tmp) / "m.json")
            brain = Brain(memory=memory)
            out = brain.act("yaad rakho: mera sheher Umerkot hai")
            self.assertIn("Remembered", out)
            self.assertIn("Umerkot", memory.search("umerkot"))

    def test_research_without_model_is_honest_not_fake(self):
        brain = Brain()
        out = brain.act("research karo AI par")
        self.assertIn("connected nahi", out)
        self.assertNotIn("Report", out)

    def test_model_provider_is_used_when_configured(self):
        brain = Brain(model=lambda prompt: "model jawab: " + prompt)
        self.assertEqual(brain.act("tum kaun ho?"), "model jawab: tum kaun ho?")

    def test_task_intent_lists_open_tasks(self):
        with tempfile.TemporaryDirectory() as tmp:
            tasks = TaskStore(Path(tmp) / "t.json")
            tasks.add("report likhni hai")
            brain = Brain(tasks=tasks)
            out = brain.act("mere tasks")
            self.assertIn("report likhni hai", out)


if __name__ == "__main__":
    unittest.main()
