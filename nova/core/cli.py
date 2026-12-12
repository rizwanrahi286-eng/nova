"""Nova v2 — demo CLI.

Usage (from ~/workspace/nova-v2):
    python3 -m nova.core.cli greet   — print the first-run greeting
    python3 -m nova.core.cli demo    — end-to-end demo in a temp directory:
                                     greeting, remember, task, team plan,
                                     daily job, and a summary.

The demo uses only local, fake workers — no network, no API key, no model.
It proves the core pieces work together.
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

from .brain import Brain
from .daily import DailyEngine
from .memory import MemoryStore
from .tasks import TaskStore
from .team import PlanStep, Team


def _demo() -> int:
    with tempfile.TemporaryDirectory(prefix="nova-v2-demo-") as tmp:
        base = Path(tmp)
        memory = MemoryStore(base / "memory" / "long_term.json")
        tasks = TaskStore(base / "memory" / "tasks.json")
        brain = Brain(memory=memory, tasks=tasks)

        print("── 1. Greeting ──────────────────────────────")
        print(brain.greet())
        print()
        print("── 2. Remember ──────────────────────────────")
        print(brain.act("yaad rakho: mera agency Weblitex hai, Umerkot mein"))
        print(memory.search("weblitex"))
        print()
        print("── 3. Task ──────────────────────────────────")
        print(brain.act("add task: kal subah research brief tayyar karni hai"))
        print(brain.act("mere tasks"))
        print()
        print("── 4. Team ──────────────────────────────────")
        team = Team({
            "researcher": lambda step, ctx: (
                "3 sources parhe: OpenClaw MIT hai; Paperclip 119k stars; "
                "Ollama local chalta hai."),
            "builder": lambda step, ctx: (
                "Draft report likh di: team-patterns.md (3 sections)."),
            "qa": lambda step, ctx: "Report mein har claim ka source hai.",
        })
        steps = [
            PlanStep("researcher", "Team patterns dhoondho",
                     "kam se kam 2 sources ke quotes hon"),
            PlanStep("builder", "Draft report likho",
                     "report mein 3 sections hon"),
            PlanStep("qa", "Report check karo",
                     "har claim ka source ho"),
        ]
        report = team.run(steps)
        print(report.summary)
        for step in report.steps:
            print(f"  [{step.role}] {step.task} — "
                  f"{'PASS' if step.passed else 'FAIL'} "
                  f"({step.attempts} attempt)")
        print()
        print("── 5. Daily engine ──────────────────────────")
        engine = DailyEngine(base / "daily" / "state.json",
                             base / "daily" / "runs.jsonl")
        engine.register("morning-brief", "morning",
                        lambda now: "brief tayyar: 3 news, 2 repos")
        engine.register("evening-summary", "evening",
                        lambda now: "summary: 1 task done, 2 open")
        for record in engine.run_due():
            print(f"  {record['job']}: ok={record['ok']} — {record['detail']}")
        print()
        print("── 6. Summary ───────────────────────────────")
        print(f"  Memory facts: {memory.search('')}")
        print(f"  Tasks: {tasks.summary()}")
        print(f"  Team: {'PASS' if report.passed else 'FAIL'}")
        print(f"  Daily runs logged: {len(engine.recent_runs())}")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] == "greet":
        print(Brain().greet())
        return 0
    if args[0] == "demo":
        return _demo()
    print("Usage: python3 -m nova.core.cli [greet|demo]")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
